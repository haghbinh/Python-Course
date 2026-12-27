"""Python for Data Science: details of the course website. Change them here only.

The other files in web/ are the same in the four course repositories, except
figure.svg (the picture at the top of the course page).
"""

import json
import re

from kit import ROOT, Part, Session, cells, fa, plain

KEY = "py"
COURSE_TITLE = "پایتون برای علوم داده"
COURSE_EN = "Python for Data Science"
DESCRIPTION = "یادگیری پایتون از پایه تا مهارت‌های لازم برای ورود به یادگیری ماشین و یادگیری عمیق."
FACTS = [
    ("مقطع", "کارشناسی"),
    ("محتوا", "۳۰ جلسه در ۳ بخش"),
    ("پروژه", "۲ پروژه و یک پروژهٔ پایانی"),
    ("ابزار", "Jupyter, VS Code"),
]
COLOR, SPARK = "#2f3d8f", "#ffd84d"
UNIT = "جلسه"
ALL_PDF = "Python-Course-All.pdf"
LOGO = "images/pgu_logo.png"
SITE_URL = "haghbinh.github.io/Python-Course"
CONTENT = ["Notebooks", "images"]
HOME_NOTES = """
## اجرای جزوه‌ها

هر جلسه یک نوت‌بوک Jupyter است. برای اجرا، مخزن را در [گیت‌هاب](https://github.com/haghbinh/Python-Course) با دکمهٔ **Code** و سپس **Download ZIP** دریافت کنید و فایل‌های پوشهٔ `Notebooks` را در VS Code یا Jupyter باز کنید. راهنمای کامل در [جلسهٔ ۱](Notebooks/S01_Setup_Intro.md) است.
"""


def is_draft(path):
    """A generated skeleton still has the placeholder line '- ...'."""
    cells_ = json.loads(path.read_text(encoding="utf-8"))["cells"]
    return any(c["cell_type"] == "markdown" and re.search(r"^- \.\.\.\s*$", "".join(c["source"]), re.M)
               for c in cells_)


def parts():
    """Parts and sessions, from the headings and tables of README.md."""
    out = []
    for line in (ROOT / "README.md").read_text(encoding="utf-8").splitlines():
        if m := re.match(r"###\s+\S+\s+(بخش\s+\S+?):\s*(.+?)\s*\|", line):
            out.append(Part(m[1], m[2]))
        elif out and line.startswith("> 🎯"):
            out[-1].text = plain(line.split("**")[-1])
        elif out and (m := re.search(r"Notebooks/(S(\d+)_\w+)\.html", line)):
            src = f"Notebooks/{m[1]}.ipynb"
            title = plain(cells(line)[1]).replace("ه\u200cی ", "هٔ ")
            out[-1].sessions.append(Session(
                title, src, f"{m[1]}.pdf", number=fa(int(m[2])), notebook=src,
                draft=is_draft(ROOT / src)))
    return out
