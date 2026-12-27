"""Copy the course files into docs/ for the MkDocs website.

The same file in the four course repositories. The notes stay where they are;
only the copies in docs/ are changed: Obsidian wikilinks and embedded images
become standard Markdown, and Jupyter notebooks become Markdown pages.
What to copy is listed in web/course.py (CONTENT).
"""
import base64
import json
import os
import re
import shutil
from html import escape
from pathlib import Path
from urllib.parse import quote, unquote

import course
from kit import EN, ROOT

DOCS = ROOT / "docs"

if DOCS.exists():
    shutil.rmtree(DOCS)
(DOCS / "assets").mkdir(parents=True)

for pattern in course.CONTENT:
    for item in ROOT.glob(pattern):
        if item.is_dir():
            shutil.copytree(item, DOCS / item.name, ignore=shutil.ignore_patterns(
                "__pycache__", ".ipynb_checkpoints", "*conflicted copy*"))
        else:
            shutil.copy2(item, DOCS / item.name)
for name in ("extra.css", "map.css", "mathjax.js", "fonts/Vazirmatn.woff2"):
    shutil.copy2(ROOT / "web" / name, DOCS / "assets" / Path(name).name)
(DOCS / "index.md").write_text(
    "---\ntemplate: home.html\n---\n" + course.HOME_NOTES, encoding="utf-8")


# ------------------------------------------------------------------ notebooks

ANSI = re.compile(r"\x1b\[[0-9;]*m")
RTL_DIV = re.compile(r"^[ \t]*(?:(?:<div dir=\"?(?:rtl|ltr)\"?>|</div>)[ \t]*)+$", re.M)


def fence(text, lang=""):
    ticks = "`" * max(3, 1 + max((len(m) for m in re.findall(r"`+", text)), default=0))
    return f"{ticks}{lang}\n{text.rstrip()}\n{ticks}\n"


def details(text):
    """Markdown inside <details> needs markdown="1" and blank lines."""
    text = re.sub(r"<details( open)?>", r'<details markdown="1"\1>\n', text)
    return text.replace("</summary>", "</summary>\n").replace("</details>", "\n</details>\n")


def output(out):
    if out["output_type"] == "stream":
        return '<div class="cm-out" markdown="1">\n\n' + fence("".join(out["text"]), "text") + "\n</div>\n"
    if out["output_type"] == "error":
        text = ANSI.sub("", "\n".join(out["traceback"]))
        return '<div class="cm-out cm-err" markdown="1">\n\n' + fence(text, "text") + "\n</div>\n"
    data = out.get("data", {})
    if "image/png" in data:
        png = "".join(data["image/png"]).replace("\n", "")
        base64.b64decode(png, validate=True)
        return f'<img alt="خروجی کد" src="data:image/png;base64,{png}">\n'
    if "text/html" in data:
        return f'<div class="cm-table">{"".join(data["text/html"])}</div>\n'
    text = "".join(data.get("text/plain", ""))
    return ('<div class="cm-out" markdown="1">\n\n' + fence(text, "text") + "\n</div>\n") if text else ""


def notebook(path):
    """A notebook as Markdown. The first cell (title, part, instructor) is
    print-only: on the website the band at the top of the page shows it."""
    cells = json.loads(path.read_text(encoding="utf-8"))["cells"]
    out = []
    for i, cell in enumerate(cells):
        text = "".join(cell["source"])
        if cell["cell_type"] == "markdown":
            text = details(RTL_DIV.sub("", text))
            if i == 0:
                text = "\n".join(
                    f'<h{len(m[1])} class="cm-print">{escape(m[2])}</h{len(m[1])}>\n'
                    if (m := re.match(r"(#+)\s+(.+)", line)) else
                    f'<p class="cm-print">{escape(line.replace("*", ""))}</p>\n' if line.strip() else ""
                    for line in text.split("\n"))
            out.append(text)
        elif cell["cell_type"] == "code" and text.strip():
            out.append(fence(text, "python"))
            out += [output(o) for o in cell.get("outputs", [])]
    return "\n\n".join(out)


for part in course.parts():
    for s in part.sessions:
        if s.src.endswith(".ipynb"):
            (DOCS / s.page).write_text(notebook(ROOT / s.src), encoding="utf-8")


# ------------------------------------------------------------------ wikilinks

# Every file by name (and by name without .md) for wikilink lookup
index = {}
for p in sorted(DOCS.rglob("*")):
    if p.is_file():
        index.setdefault(p.name, p)
        if p.suffix == ".md":
            index.setdefault(p.stem, p)


def link_to(target: Path, src: Path) -> str:
    return quote(os.path.relpath(target, src.parent).replace(os.sep, "/"))


def slug(heading: str) -> str:
    # Close to Python-Markdown's default toc slugify for Persian text
    s = re.sub(r"[^\w\s-]", "", heading).strip().lower()
    return re.sub(r"[\s-]+", "-", s)


SPACES = {re.sub(r"\s+", " ", name): p for name, p in index.items()}


def find(name):
    """A file by its name, also when a folder is given or the spaces differ."""
    name = re.sub(r"\s+", " ", name.rsplit("/", 1)[-1])
    return SPACES.get(name) or SPACES.get(name + ".md")


WIKI = re.compile(r"(!?)\[\[([^\[\]\n]+?)\]\]")


MD_LINK = re.compile(r"\]\(([^)\s#]+\.md)(#[^)\s]*)?\)")


def relink(m, src):
    """Point a link at the right note when only the spaces in its name changed."""
    if "://" in m[1] or (src.parent / unquote(m[1])).exists():
        return m[0]
    found = find(unquote(m[1]))
    return f"]({link_to(found, src)}{m[2] or ''})" if found else m[0]


def convert(text: str, src: Path) -> str:
    def repl(m):
        embed, inner = m.group(1), m.group(2)
        target, _, alias = inner.partition("|")
        name, _, heading = target.partition("#")
        name = name.strip().rstrip("\\")
        found = find(name) if name else src
        if found is None:
            return m.group(0)  # unknown target: leave as is
        url = link_to(found, src) if name else ""
        if heading:
            url += "#" + slug(heading)
        if embed:
            attrs = ""
            if alias.strip().isdigit():
                attrs = '{ width="%s" }' % alias.strip()
            return f"![{name.rsplit('/', 1)[-1]}]({url}){attrs}"
        label = alias.strip() or (heading.strip() if not name else
                                  re.sub(r"^\d+\s*-\s*", "", name) if name[0].translate(EN).isdigit() else name)
        return f"[{label}]({url})"

    out, in_fence, mark = [], False, ""
    for line in text.split("\n"):
        stripped = line.lstrip("> ").lstrip()
        fm = re.match(r"(`{3,}|~{3,})", stripped)
        if fm:
            if not in_fence:
                in_fence, mark = True, fm.group(1)
            elif stripped.startswith(mark):
                in_fence = False
            out.append(line)
            continue
        if in_fence:
            out.append(line)
            continue
        pieces = re.split(r"(`+[^`]*`+)", line)  # protect inline code spans
        out.append("".join(p if p.startswith("`") else MD_LINK.sub(lambda m: relink(m, src), WIKI.sub(repl, p))
                           for p in pieces))
    return "\n".join(out)


for md in DOCS.rglob("*.md"):
    md.write_text(convert(md.read_text(encoding="utf-8"), md), encoding="utf-8")

print("docs/ prepared:", sum(1 for _ in DOCS.rglob("*.md")), "markdown files")
