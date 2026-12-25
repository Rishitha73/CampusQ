"""Read public RK Valley pages. Student input never becomes a URL or query string."""

from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from threading import Lock
from time import monotonic
import re

import requests

ROOT = "https://www.rguktrkv.ac.in/"
# More specific offices precede broad topics such as contact information.
PAGES = [
    ("director", "Director", "Institute.php?view=Director"),
    ("vice chancellor|vc", "Vice Chancellor", "Institute.php?view=VC"),
    ("chancellor", "Chancellor", "Institute.php?view=Chancellor"),
    ("administrative officer|ao", "Administrative Officer", "Institute.php?view=AO"),
    ("finance officer", "Finance Officer", "Institute.php?view=FO"),
    ("student welfare|dsw", "Student Welfare", "Institute.php?view=DSW"),
    ("dean of academics|dean academics|academic dean", "Dean of Academics", "Institute.php?view=DA"),
    ("controller of examinations|coe", "Controller of Examinations", "Institute.php?view=COE"),
    ("governing council", "Governing Council", "Institute.php?view=GoverningCouncil"),
    ("ombudsperson", "Ombudsperson", "Institute.php?view=Ombudsperson"),
    ("anti ragging|ragging", "Anti-ragging", "Students.php?view=AntiRagging"),
    ("academic calendar", "Academic calendar", "Academics.php?view=AcademicCalendar"),
    ("curriculum|syllabus", "Curriculum", "Academics.php?view=Curriculum"),
    ("regulations", "Academic regulations", "Academics.php?view=Regulations"),
    ("academic programmes?|courses offered|branches offered", "Academic programmes", "Academics.php?view=AcademicProgrammes"),
    ("sports board", "Sports Board", "Institute.php?view=SportsBoard"),
    ("administration|registrar", "Administration", "Institute.php?view=Administration"),
    ("heads? of departments?|hods", "Departments", "Departments.php?view=index"),
    ("examination branch|exam branch", "Examinations", "Examinations.php?view=index"),
    ("alumni", "Alumni Association", "Institute.php?view=AlumniAssoc"),
    ("internship|internships", "Internship desk", "Students.php?view=InternDesk"),
    ("convocation", "Convocation", "Institute.php?view=Convocation"),
    ("patents", "Patents", "Institute.php?view=Patents"),
    ("tenders", "Tenders", "Institute.php?view=Tenders"),
    ("history|founded|established|founder", "About RGUKT", "Institute.php?view=AboutRGUKT"),
]
for subject, code in [
    ("computer science|cse", "CS"), ("civil engineering|civil", "CE"),
    ("electronics|ece", "EC"), ("electrical|eee", "EE"),
    ("mechanical|mech", "ME"), ("chemical engineering", "CH"),
    ("metallurgy|mme", "MM"), ("mathematics|maths", "Math"),
    ("biology", "Bio"), ("chemistry", "Chy"),
]:
    PAGES.append((subject, subject.split("|")[0].title(), "Departments.php?view=" + code))

PAGES.append(("contact|address|phone number|pin code|location|email|where is rgukt",
              "Contact details", "Institute.php?view=ContactUs"))

URLS = {ROOT + path for _, _, path in PAGES}
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="official")
_cache = {}
_lock = Lock()


class PageText(HTMLParser):
    """Read the institute template's content area, excluding menus and scripts."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.skip = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            if self.depth or "rowcontent" in (dict(attrs).get("class") or "").split():
                self.depth += 1
        if tag in ("script", "style", "noscript"):
            self.skip = True

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1
        if tag in ("script", "style", "noscript"):
            self.skip = False

    def handle_data(self, data):
        if self.depth and not self.skip and data.strip():
            self.parts.append(" ".join(data.split()))


def _read(url):
    try:
        with requests.get(
            url, headers={"User-Agent": "CampusMithra/1.0 (RK Valley student help desk)",
                          "Accept": "text/html"},
            timeout=(3, 5), allow_redirects=False, stream=True,
        ) as response:
            if response.status_code != 200 or "text/html" not in response.headers.get("Content-Type", ""):
                return ""
            parser = PageText()
            parser.feed(response.raw.read(512_000, decode_content=True).decode("utf-8", "replace"))
            return " ".join(parser.parts)[:24000]
    except (requests.RequestException, OSError, ValueError):
        return ""


def lookup(question):
    text = " ".join(re.findall(r"\w+", question.lower()))
    for keywords, title, path in PAGES:
        if not re.search(r"\b(?:" + keywords + r")\b", text):
            continue
        url = ROOT + path
        with _lock:
            expires, task = _cache.get(url, (0, None))
            if task is None or (task.done() and monotonic() >= expires):
                task = _pool.submit(_read, url)
                _cache[url] = (monotonic() + 900, task)
        return title, url, task
    return None


def passage(pending, question):
    if not pending:
        return None
    title, url, task = pending
    try:
        body = task.result(timeout=5)
    except TimeoutError:
        return None
    except Exception:
        # A failed public lookup must not break a local notice search.
        body = ""
    if not body:
        with _lock:
            if _cache.get(url, (0, None))[1] is task:
                _cache[url] = (min(_cache[url][0], monotonic() + 30), task)
        return None
    quote = body[:1600]
    if len(body) > 1600:
        words = set(re.findall(r"\w{4,}", question.lower())) - {"what", "when", "which", "give", "campus", "rgukt"}
        windows = [body[i:i+800] for i in range(1400, len(body), 650)]
        best = max(windows, key=lambda w: len(words.intersection(re.findall(r"\w+", w.lower()))))
        if words.intersection(re.findall(r"\w+", best.lower())):
            quote += " … " + best
    return dict(url=url, title="RK Valley · " + title, quote=quote, dept="Administration")
