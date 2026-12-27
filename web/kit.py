"""Shared by the four course websites (the same file in each repository).

Course details live in web/course.py. The list of sessions is read from the
tables or file names of the course, so adding a session there is enough.
"""

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

INSTRUCTOR = "دکتر حسین حق‌بین"
UNIVERSITY = "دانشگاه خلیج فارس"
EMAIL = "haghbin@pgu.ac.ir"
HOME_URL = "https://haghbinh.github.io/"

# The course links at the top of every page: key, name, short name on phones, folder
COURSES = [
    ("dl", "یادگیری عمیق", "یادگیری عمیق", "deep-learning-course"),
    ("dm", "داده‌کاوی", "داده‌کاوی", "DM_Course"),
    ("py", "پایتون", "پایتون", "Python-Course"),
    ("cp", "مبانی برنامه‌نویسی", "برنامه‌نویسی", "Computer-Programming"),
]

FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
EN = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def fa(value):
    return str(value).translate(FA)


@dataclass
class Session:
    title: str
    src: str                 # note, relative to the repository
    pdf: str                 # file name in the site's pdf/ folder
    number: str = ""         # "۶" or "۶-۳"; empty for a project
    unit: str = "جلسهٔ"
    notebook: str = ""       # notebook, relative to the repository
    draft: bool = False      # no PDF yet

    @property
    def page(self):
        """The page MkDocs builds: a notebook becomes a Markdown page."""
        return re.sub(r"\.ipynb$", ".md", self.src)

    @property
    def short(self):
        # "۶-۳" is kept left to right inside Persian text (Unicode isolates)
        number = f"\u2066{self.number}\u2069" if "-" in self.number else self.number
        return f"{self.unit} {number}" if number else self.title.partition(":")[0]

    @property
    def label(self):
        return f"{self.short}: {self.title}" if self.number else self.title


@dataclass
class Part:
    label: str               # "بخش ۱" or "فصل ۶"
    title: str
    text: str = ""
    sessions: list = field(default_factory=list)


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def plain(text):
    """Table cell without links, tags and code marks."""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return text.replace("`", "").strip()


def first_number(name):
    m = re.match(r"\D*?(\d+)", name.translate(EN))
    return int(m.group(1)) if m else None


def closest(paths, title):
    """The path whose file name is most like the title."""
    return max(paths, default=None, key=lambda p: difflib.SequenceMatcher(
        None, re.sub(r"^\D*\d+\s*-\s*(کارگاه)?", "", p.stem.translate(EN)), title).ratio())
