"""Make PDFs of the lecture notes from the built site.

Run after `mkdocs build` (see web/build.sh and .github/workflows/pages.yml):

    python web/make_pdfs.py site

For every session of course.parts() (web/course.py) it writes site/pdf/<name>.pdf,
and one combined file with a cover page and all sessions, with bookmarks and
continuous page numbers. Pages are printed by
Chromium, so formulas (MathJax), callouts, images and diagrams look the same
as on the website. Every page has a header with the course and instructor,
the chapter and the session.

The same file in the four course repositories; course details live in web/course.py.

--offline DIR is only for testing without internet: it serves MathJax,
mermaid and the Vazirmatn font from local copies in DIR.
"""

import argparse
import base64
import functools
import html
import http.server
import re
import tempfile
import threading
from pathlib import Path
from urllib.parse import quote

import pikepdf
from playwright.sync_api import sync_playwright

import course
from course import COURSE_TITLE
from kit import INSTRUCTOR, ROOT, UNIVERSITY

ALL_PDF = course.ALL_PDF
COURSE_SUBTITLE = "جزوه‌های درس"
BOOK = getattr(course, "BOOK", "")  # optional line on the cover
SITE_URL = course.SITE_URL
COVER_HTML = "_cover.html"
FONT_FILE = Path(__file__).parent / "fonts" / "Vazirmatn-Regular.woff2"
LOGO_FILE = ROOT / course.LOGO
MARGIN = {"top": "22mm", "bottom": "16mm", "left": "12mm", "right": "12mm"}
COVER_MARGIN = {"top": "14mm", "bottom": "12mm", "left": "12mm", "right": "12mm"}  # no header

READY_JS = """() => {
  const math = [...document.querySelectorAll('.arithmatex')]
      .every(e => e.querySelector('mjx-container'));
  // Material renders each diagram into a closed shadow root; a drawn one has a height
  const mermaid = [...document.querySelectorAll('.mermaid')]
      .every(e => e.tagName === 'DIV' && e.getBoundingClientRect().height > 10);
  const imgs = [...document.images].every(i => i.complete);
  return math && mermaid && imgs;
}"""

HEADINGS_JS = r"""() => [...document.querySelectorAll('.md-content h1, .md-content h2, .md-content h3, .md-content h4, .md-content h5, .md-content h6')]
  .filter(h => h.offsetParent !== null || getComputedStyle(h).display !== 'none')
  .map(h => h.textContent.replace(/¶/g, '').replace(/\s+/g, ' ').trim())"""


# ---------------------------------------------------------------- header/footer

def _font_face():
    """Header/footer templates can't use the page's web fonts, so the
    Vazirmatn font (web/fonts, SIL OFL) is embedded in the template."""
    if not FONT_FILE.exists():
        return "", "sans-serif"
    data = base64.b64encode(FONT_FILE.read_bytes()).decode()
    face = ("<style>@font-face{font-family:'VazirHdr';"
            f"src:url(data:font/woff2;base64,{data}) format('woff2');}}</style>")
    return face, "'VazirHdr', sans-serif"


FONT_FACE, HEADER_FONT = _font_face()


def _logo_uri():
    """University logo as a data URI (header templates can't load files)."""
    if not LOGO_FILE.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(LOGO_FILE.read_bytes()).decode()


LOGO = _logo_uri()

FOOTER_NUMBERS = (
    '<div style="width:100%;font-size:8px;color:#888;text-align:center;'
    'font-family:sans-serif;"><span class="pageNumber"></span> / '
    '<span class="totalPages"></span></div>'
)
FOOTER_EMPTY = "<div></div>"  # combined PDF: numbers are stamped after merging


def header(chapter, session):
    """Right: logo, course — instructor | middle: part | left: session."""
    e = html.escape
    cell = "flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"
    logo = (f'<img src="{LOGO}" style="height:30px;width:auto;margin-left:6px;vertical-align:middle">'
            if LOGO else "")
    return (
        f"{FONT_FACE}"
        f'<div dir="rtl" style="width:100%;margin:0 12mm;padding-bottom:2px;'
        f"border-bottom:0.5px solid #bbb;display:flex;align-items:center;gap:10px;"
        f'font-family:{HEADER_FONT};font-size:8px;color:#555;">'
        f'<span style="{cell}text-align:right">{logo}{e(COURSE_TITLE)} — {e(INSTRUCTOR)}</span>'
        f'<span style="{cell}text-align:center">{e(chapter)}</span>'
        f'<span style="{cell}text-align:left">{e(session)}</span></div>'
    )


# ---------------------------------------------------------------- site helpers

def session_pages():
    """[(part label, session), ...] in course order, without drafts."""
    return [(f"{p.label}: {p.title}", s)
            for p in course.parts() for s in p.sessions if not s.draft]


def html_name(session):
    return session.page[:-3] + ".html"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(site_dir):
    handler = functools.partial(QuietHandler, directory=str(site_dir))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/"


def offline_router(assets):
    assets = Path(assets)
    font_css = (
        "@font-face{font-family:'Vazirmatn';font-weight:100 900;"
        "src:url(https://fonts.gstatic.com/vazirmatn.woff2) format('woff2');}"
    )

    def route(r):
        url = r.request.url
        if "cdn.jsdelivr.net/npm/mathjax" in url:
            r.fulfill(path=assets / "mathjax/es5" / url.split("/es5/")[1])
        elif "unpkg.com/mermaid" in url:
            r.fulfill(path=assets / "mermaid.min.js")
        elif "fonts.googleapis.com" in url:
            r.fulfill(body=font_css, content_type="text/css")
        elif "fonts.gstatic.com/vazirmatn" in url:
            r.fulfill(path=assets / "Vazirmatn.woff2")
        elif url.startswith("http://127.0.0.1"):
            r.continue_()
        else:
            r.abort()

    return route


def prepare(page, url):
    page.goto(url, wait_until="networkidle")
    page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
    page.wait_for_function(READY_JS, timeout=120_000)
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(300)


def article(html_text):
    """Inner HTML of the page's <article> (the note itself)."""
    start = html_text.index("<article")
    start = html_text.index(">", start) + 1
    end = html_text.rindex("</article>")
    return html_text[start:end]


# ---------------------------------------------------------------- PDF helpers

def fix_outline(path, titles):
    """Chromium writes right-to-left bookmark titles in visual (reversed) order.
    Replace them, in document order, with the real heading texts; if the
    numbers don't match, drop the bookmarks rather than show garbled ones."""
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        with pdf.open_outline() as outline:
            items = []

            def walk(nodes):
                for node in nodes:
                    items.append(node)
                    walk(node.children)

            walk(outline.root)
            ok = len(items) == len(titles)
            if ok:
                for item, title in zip(items, titles):
                    item.title = title
            else:
                outline.root.clear()
        pdf.save(path)
    return ok


def print_pdf(page, path, header_html, footer_html):
    page.pdf(
        path=str(path),
        format="A4",
        print_background=True,
        display_header_footer=True,
        header_template=header_html,
        footer_template=footer_html,
        margin=MARGIN,
        outline=True,
        tagged=True,
    )
    if not fix_outline(path, page.evaluate(HEADINGS_JS)):
        print(f"  note: bookmarks removed from {path.name} (heading count mismatch)")


def drop_blank_tail(path):
    """Remove empty trailing pages (no text, no images) that Chromium sometimes
    adds after a one-page cover; return the number of pages left."""
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        while len(pdf.pages) > 1:
            res = pdf.pages[-1].obj.get("/Resources", pikepdf.Dictionary())
            if "/Font" in res or "/XObject" in res:
                break
            del pdf.pages[-1]
        n = len(pdf.pages)
        pdf.save(path)
    return n


def _digits_width(text, size):
    """Width of a Helvetica string made of digits, spaces and '/'."""
    widths = {" ": 278, "/": 278}
    return sum(widths.get(ch, 556) for ch in text) * size / 1000


def stamp_page_numbers(pdf, first):
    """Write 'n / N' at the bottom centre of every page from index `first` on."""
    total = len(pdf.pages)
    font = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1,
        BaseFont=pikepdf.Name.Helvetica))
    for i in range(first, total):
        page = pdf.pages[i]
        text = f"{i + 1} / {total}"
        x0, _, x1, _ = [float(v) for v in page.mediabox]
        x = (x0 + x1) / 2 - _digits_width(text, 8) / 2
        if "/Resources" not in page.obj:
            page.obj.Resources = pikepdf.Dictionary()
        resources = page.obj.Resources
        if "/Font" not in resources:
            resources.Font = pikepdf.Dictionary()
        resources.Font.NumF = font
        # wrap Chromium's drawing in q/Q so its coordinate changes don't move the number
        page.contents_add(pdf.make_stream(b"q\n"), prepend=True)
        stream = f"\nQ q BT 0.53 0.53 0.53 rg /NumF 8 Tf {x:.2f} 22 Td ({text}) Tj ET Q".encode()
        page.contents_add(pdf.make_stream(stream), prepend=False)


# ---------------------------------------------------------------- combined PDF

def write_cover(site_dir, entries):
    """entries: [(label, topic, first page number)]. Uses the shell of the first
    session page, and is saved beside it so that relative links keep working."""
    first = site_dir / html_name(session_pages()[0][1])
    shell = first.read_text(encoding="utf-8")
    start = shell.index("<article")
    start = shell.index(">", start) + 1
    end = shell.rindex("</article>")
    e = html.escape
    rows = "".join(
        "<tr>"
        f'<td style="padding:1px 0;white-space:nowrap;border:none"><strong>{e(label)}</strong></td>'
        f'<td style="padding:1px 14px;border:none">{e(topic)}</td>'
        f'<td style="padding:1px 0;text-align:left;border:none">{num}</td>'
        "</tr>"
        for label, topic, num in entries
    )
    book = f'<p style="margin:0 0 2.4em">{e(BOOK)}</p>' if BOOK else '<div style="height:1.2em"></div>'
    cover = (
        '<div style="text-align:center;padding-top:0">'
        + (f'<img src="{LOGO}" alt="{e(UNIVERSITY)}" style="height:80px;width:auto;margin:0 auto .3em;'
           'display:block;box-shadow:none">' if LOGO else "") +
        f'<h1 style="font-size:2.2em;margin:0;color:inherit;font-weight:700">{e(COURSE_TITLE)}</h1>'
        f'<p style="font-size:1.5em;margin:.3em 0 1em">{e(COURSE_SUBTITLE)}</p>'
        f'<p style="font-size:1.25em;margin:0">مدرس: <strong>{e(INSTRUCTOR)}</strong></p>'
        f'<p style="font-size:1.1em;margin:.2em 0 1em">{e(UNIVERSITY)}</p>'
        f'{book}'
        '<table style="margin:0 auto;border-collapse:collapse;font-size:.78em;line-height:1.5;'
        f'display:table;width:auto;border:none;box-shadow:none">{rows}</table>'
        f'<p style="margin-top:1em;color:#888;font-size:.85em">{e(SITE_URL)}</p>'
        "</div>"
        # the cover is a single page: no site footer or empty space after it
        "<style>.md-footer,.md-content__button{display:none!important}"
        ".md-main__inner,.md-content,.md-container{min-height:0!important;margin:0!important;"
        "padding-bottom:0!important}</style>"
    )
    out = first.with_name(COVER_HTML)
    out.write_text(shell[:start] + cover + shell[end:], encoding="utf-8")
    return out


def merge(cover_pdf, parts, out_path):
    """parts: [(bookmark title, part pdf path)] -> one PDF with bookmarks and
    page numbers (the cover is page 1 and carries no number)."""
    merged = pikepdf.new()
    opened = []
    with pikepdf.open(cover_pdf) as cover:
        merged.pages.extend(cover.pages)
    n_cover = len(merged.pages)
    toc = []  # (title, start index, [(title, page index, top, level), ...])
    for title, path in parts:
        part = pikepdf.open(path)
        opened.append(part)
        start = len(merged.pages)
        kids = []
        with part.open_outline() as outline:
            def walk(nodes, level):
                for node in nodes:
                    dest = node.destination
                    if isinstance(dest, pikepdf.Array) and len(dest) >= 4:
                        idx = part.pages.index(pikepdf.Page(dest[0]))
                        try:
                            top = float(dest[3])
                        except (TypeError, ValueError):
                            top = None
                        kids.append((node.title, start + idx, top, level))
                    walk(node.children, level + 1)
            walk(outline.root, 0)
        merged.pages.extend(part.pages)
        toc.append((title, start, kids))

    with merged.open_outline() as outline:
        outline.root.append(pikepdf.OutlineItem(COURSE_TITLE, 0))
        for title, start, kids in toc:
            top_item = pikepdf.OutlineItem(title, start)
            stack = [(-1, top_item)]
            for kid_title, idx, top, level in kids:
                if top is None:
                    item = pikepdf.OutlineItem(kid_title, idx)
                else:
                    item = pikepdf.OutlineItem(kid_title, idx, "XYZ", top=top)
                while stack[-1][0] >= level:
                    stack.pop()
                stack[-1][1].children.append(item)
                stack.append((level, item))
            outline.root.append(top_item)

    stamp_page_numbers(merged, n_cover)
    merged.save(out_path)
    for part in opened:
        part.close()


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site_dir", nargs="?", default="site")
    ap.add_argument("--offline", help="folder with local MathJax/mermaid/font (testing only)")
    args = ap.parse_args()

    site_dir = Path(args.site_dir)
    pdf_dir = site_dir / "pdf"
    pdf_dir.mkdir(exist_ok=True)
    pages = session_pages()
    tmp = Path(tempfile.mkdtemp(prefix="pdfparts-"))

    httpd, base = serve(site_dir)
    cover_html = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1100, "height": 1400})
            page.emulate_media(media="print")
            if args.offline:
                page.route("**/*", offline_router(args.offline))

            parts = []
            for i, (chapter, s) in enumerate(pages):
                hdr = header(chapter, s.label)
                topic = s.title if s.number else s.title.partition(":")[2].strip()
                prepare(page, base + quote(html_name(s)))
                print_pdf(page, pdf_dir / s.pdf, hdr, FOOTER_NUMBERS)
                part = tmp / f"part-{i:02d}.pdf"
                print_pdf(page, part, hdr, FOOTER_EMPTY)
                parts.append((s.label, topic, s.short, part))
                print(f"{s.label}: pdf/{s.pdf}")

            # the cover lists the page where each session starts
            sizes = []
            for _, _, _, part in parts:
                with pikepdf.open(part) as pdf:
                    sizes.append(len(pdf.pages))
            cover_pdf = tmp / "cover.pdf"
            n_cover = 1
            for _ in range(3):  # redo if the cover itself runs past one page
                entries, start = [], n_cover + 1
                for (_, topic, label, _), size in zip(parts, sizes):
                    entries.append((label, topic, start))
                    start += size
                cover_html = write_cover(site_dir, entries)
                prepare(page, base + quote(cover_html.relative_to(site_dir).as_posix()))
                page.pdf(path=str(cover_pdf), format="A4", print_background=True,
                         margin=COVER_MARGIN, tagged=True)
                n_pages = drop_blank_tail(cover_pdf)
                if n_pages == n_cover:
                    break
                n_cover = n_pages
            browser.close()

        merge(cover_pdf, [(session, part) for session, _, _, part in parts],
              pdf_dir / ALL_PDF)
        print(f"all sessions: pdf/{ALL_PDF}")
    finally:
        if cover_html:
            cover_html.unlink(missing_ok=True)
        httpd.shutdown()


if __name__ == "__main__":
    main()
