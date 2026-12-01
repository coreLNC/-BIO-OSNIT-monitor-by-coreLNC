import re
import socket
from concurrent.futures import ThreadPoolExecutor

import feedparser
import pandas as pd

PATHOGENS = ["lassa", "cholera", "ebola", "marburg", "mpox", "monkeypox",
             "meningitis", "yellow fever", "diphtheria", "measles",
             "anthrax", "nipah", "avian influenza", "h5n1", "covid", "dengue"]

COUNTRY_STATES = {
    "Nigeria": ["Abia", "Adamawa", "Akwa Ibom", "Anambra", "Bauchi", "Bayelsa",
                "Benue", "Borno", "Cross River", "Delta", "Ebonyi", "Edo",
                "Ekiti", "Enugu", "Gombe", "Imo", "Jigawa", "Kaduna", "Kano",
                "Katsina", "Kebbi", "Kogi", "Kwara", "Lagos", "Nasarawa",
                "Ogun", "Ondo", "Osun", "Oyo", "Plateau", "Rivers", "Sokoto",
                "Taraba", "Yobe", "Zamfara", "FCT"],
    "Ghana": [], "Benin": [], "Togo": [], "Niger": [], "Cameroon": [],
    "Sierra Leone": [], "Liberia": [], "Guinea": [], "Senegal": [], "Mali": [],
    "DR Congo": [], "Republic of the Congo": [], "Tanzania": [], "Uganda": [],
    "Kenya": [], "Ethiopia": [], "Rwanda": [],
    "South Africa": [], "Sudan": [], "South Sudan": [], "Zimbabwe": [],
    "Zambia": [], "Malawi": [], "Mozambique": [], "Angola": [], "Namibia": [],
    "Botswana": [], "Madagascar": [], "Somalia": [], "Burundi": [],
    "Burkina Faso": [], "Ivory Coast": [], "Gambia": [], "Guinea-Bissau": [],
    "Mauritania": [], "Equatorial Guinea": [], "Central African Republic": [],
    "Gabon": [], "Egypt": [], "Libya": [], "Tunisia": [], "Algeria": [],
    "Morocco": [],
}
STATE_COUNTRY = {s: c for c, ss in COUNTRY_STATES.items() for s in ss}
COUNTRIES = list(COUNTRY_STATES)
STATES = list(STATE_COUNTRY)
LOCATIONS = COUNTRIES + STATES

NEEDS_STATE_WORD = {"Delta", "Rivers", "Plateau"}
OVERRIDE = {
    "Nigeria": r"Nigeria(?:n)?",
    "FCT": r"(?:Abuja|FCT)",
    "DR Congo": r"(?:DRC|DR Congo|D\.R\. Congo|Democratic Republic of (?:the )?Congo)",
    "Republic of the Congo": r"(?<!Democratic )(?:Republic of (?:the )?Congo|Congo-Brazzaville)",
    "Sudan": r"(?<!South )(?<!Southern )Sudan(?:ese)?(?!\s+(?:virus|ebolavirus))",
    "South Sudan": r"(?:South|Southern) Sudan(?:ese)?",
    "Niger": r"Niger(?!\s+(?:State|Delta|River))",
    "Guinea": r"(?<!Equatorial )Guinea(?!-Bissau|\s+(?:worm|pig|fowl))",
    "South Africa": r"South Africa(?:n)?",
    "Ivory Coast": r"(?:C.te d.Ivoire|Ivory Coast)",
}
EXCLUDE = re.compile(r"Benin City|Papua New Guinea|New Guinea")
CASES = re.compile(r"(\d[\d,]*)\s+(?:confirmed\s+|suspected\s+|new\s+)?(cases?|deaths?)", re.I)


def _pat(name):
    body = OVERRIDE.get(name, re.escape(name))
    if name in NEEDS_STATE_WORD:
        body += r" State"
    return re.compile(r"\b" + body + r"\b")


PLACE_RE = {n: _pat(n) for n in LOCATIONS}


def read_feeds(path="feeds.txt"):
    with open(path) as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def _entries(url):
    try:
        return feedparser.parse(
            url, request_headers={"User-Agent": "Mozilla/5.0"}).entries
    except Exception:
        return []


COLUMNS = ["date", "pathogen", "location", "country", "state",
           "counts", "title", "link"]


def fetch_items(path="feeds.txt"):
    socket.setdefaulttimeout(10)
    with ThreadPoolExecutor(max_workers=8) as pool:
        feeds = list(pool.map(_entries, read_feeds(path)))
    rows = []
    for entries in feeds:
        for e in entries:
            text = f"{e.get('title', '')} {e.get('summary', '')}"
            p = [x for x in PATHOGENS if x in text.lower()]
            if not p:
                continue
            clean = EXCLUDE.sub(" ", text)
            states = [s for s in STATES if PLACE_RE[s].search(clean)]
            countries = [c for c in COUNTRIES if PLACE_RE[c].search(clean)]
            for s in states:
                if STATE_COUNTRY[s] not in countries:
                    countries.append(STATE_COUNTRY[s])
            c = ["%s %s" % m for m in CASES.findall(text)]
            rows.append({"date": e.get("published", ""),
                         "pathogen": "; ".join(p),
                         "location": "; ".join(countries + states),
                         "country": "; ".join(countries),
                         "state": "; ".join(states),
                         "counts": "; ".join(c),
                         "title": e.get("title", ""),
                         "link": e.get("link", "")})
    return pd.DataFrame(rows, columns=COLUMNS)


def dedupe(df):
    """Drop repeated events: same link, then same headline."""
    df = df.drop_duplicates(subset="link")
    key = df["title"].str.lower().str.strip()
    return df[~key.duplicated()].reset_index(drop=True)


if __name__ == "__main__":
    df = dedupe(fetch_items())
    df.to_csv("outbreaks.csv", index=False)
    print(len(df), "events written to outbreaks.csv")
