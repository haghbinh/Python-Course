"""MkDocs hook, the same file in the four course repositories.

  * the menu is made from course.parts() (web/course.py), so a renamed note
    does not break the build;
  * the page templates (web/overrides) get the course details;
  * Obsidian-flavoured Markdown is adapted for Python-Markdown. Only the copy
    used to build the website is changed:
      - inline ``$$...$$`` inside a sentence becomes ``$...$``;
      - display-math blocks (``$$`` on its own line) get blank lines around them;
      - lists that start right after a text line get the blank line they need;
      - code fences like ```python id="x1" lose the extra attributes;
      - the note's own title is printed in the PDF but hidden on the website,
        where the band at the top of the page already shows it.
Lines inside fenced code blocks are never touched. Lines inside callouts
(``> ...``) are handled with their ``>`` prefix kept.
"""

import html
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import course  # noqa: E402  (web/course.py)
import kit  # noqa: E402  (web/kit.py)

PARTS = course.parts()
SESSIONS = [s for p in PARTS for s in p.sessions]
BY_PAGE = {s.page: s for s in SESSIONS}


def on_config(config):
    config["nav"] = [{"صفحهٔ درس": "index.md"}] + [
        {title: src} for title, src in getattr(course, "PAGES", [])
    ] + [
        {f"{p.label}: {p.title}": [{s.label: s.page} for s in p.sessions]}
        for p in PARTS if p.sessions
    ]
    return config


def on_files(files, config):
    """Only the listed sessions become pages (no drafts, plans or old copies)."""
    listed = {"index.md", *BY_PAGE, *getattr(course, "UNLISTED", []), *(src for _, src in getattr(course, "PAGES", []))}
    for f in [f for f in files if f.is_documentation_page() and f.src_uri not in listed]:
        files.remove(f)
    return files


def on_env(env, config, files):
    figure = Path(__file__).with_name("figure.svg").read_text(encoding="utf-8")
    env.globals.update(course=course, kit=kit, parts=PARTS, sessions=SESSIONS, figure=figure)
    return env


def on_page_context(context, page, config, nav):
    session = BY_PAGE.get(page.file.src_uri)
    if session:
        i = SESSIONS.index(session)
        context.update(
            session=session, position=i,
            part=next(p for p in PARTS if session in p.sessions),
            before=SESSIONS[i - 1] if i else None,
            after=SESSIONS[i + 1] if i + 1 < len(SESSIONS) else None)
    return context


H1 = re.compile(r"^#\s+(.+?)\s*$")
SECTION_NO = re.compile(r"^##\s*(بخش\s*[\d-]+)\s*$")


def _printed_only(markdown):
    """Mark the note's title (and a bare '## بخش 6-3' under it) as print-only."""
    lines = markdown.split("\n")
    for i, line in enumerate(lines[:12]):
        for level, rx in ((1, H1), (2, SECTION_NO)):
            m = rx.match(line)
            if m:
                text = html.escape(re.sub(r"[*`]", "", m.group(1)))
                lines[i] = f'\n<h{level} class="cm-print">{text}</h{level}>\n'
    return "\n".join(lines)


FENCE = re.compile(r"^\s*(```|~~~)")
FENCE_ATTRS = re.compile(r"^((?:\s*>)*\s*(?:```|~~~)\s*[\w+-]+)\s+[^`]*$")
PREFIX = re.compile(r"^((?:\s*>)*\s?)")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
INLINE_DD = re.compile(r"\$\$\s*(.+?)\s*\$\$")


def _split(line):
    """Split off a callout prefix ("> ") or, for indented lines (e.g. callouts
    already converted to tab-indented admonitions), the leading whitespace."""
    m = PREFIX.match(line)
    if ">" in m.group(1):
        prefix = m.group(1)
    else:
        lead = line[: len(line) - len(line.lstrip(" \t"))]
        # only real block indentation (tab or 4+ spaces) is kept as a prefix
        prefix = lead if ("\t" in lead or len(lead) >= 4) else ""
    return prefix, line[len(prefix):]


def _blank(prefix):
    return prefix.rstrip() if prefix else ""


def on_page_markdown(markdown, page, config, files):
    if page.file.src_uri in BY_PAGE:
        markdown = _printed_only(markdown)
    out = []
    in_fence = False
    in_math = False
    after_math = None  # prefix of a just-closed math block

    for raw in markdown.split("\n"):
        if FENCE.match(_split(raw)[1]):
            if not in_fence:
                # ```python id="x1" -> ```python (extra attributes break the fence)
                raw = FENCE_ATTRS.sub(r"\1", raw)
            in_fence = not in_fence
            out.append(raw)
            continue
        if in_fence:
            out.append(raw)
            continue

        prefix, body = _split(raw)
        stripped = body.strip()
        prev_body = _split(out[-1])[1].strip() if out else ""

        if after_math is not None:
            if stripped:
                out.append(_blank(after_math))
            after_math = None

        if in_math:
            if stripped.endswith("$$"):
                in_math = False
                out.append(prefix + stripped)
                after_math = prefix
            else:
                out.append(raw)
            continue

        n_dd = stripped.count("$$")
        if stripped.startswith("$$") and (n_dd == 1 or (n_dd == 2 and stripped.endswith("$$"))):
            if prev_body:
                out.append(_blank(prefix))
            rest = stripped[2:]
            if rest.endswith("$$") and len(rest) >= 2:
                out.append(prefix + stripped)  # $$ ... $$ on one line
                after_math = prefix
            else:
                in_math = True
                out.append(prefix + stripped)
            continue

        # inline $$..$$ inside text -> $..$
        if "$$" in body:
            body = INLINE_DD.sub(r"$\1$", body)
            raw = prefix + body

        if LIST_ITEM.match(body) and prev_body and not LIST_ITEM.match(_split(out[-1])[1]) \
                and not _split(out[-1])[1].startswith((" ", "\t")):
            out.append(_blank(prefix))

        out.append(raw)

    return "\n".join(out)
