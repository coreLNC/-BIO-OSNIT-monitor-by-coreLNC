import difflib
import time
import os
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests
from bs4 import BeautifulSoup

from scrape import PATHOGENS, LOCATIONS

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
VOCAB = [w.lower() for w in PATHOGENS + LOCATIONS]

SYSTEM = (
    "You are the copilot of Bio-OSINT Monitor, an outbreak early-warning tool. "
    "Answer ONLY from the SUMMARY, EVENTS and ARTICLES below. Use SUMMARY for "
    "counts, rankings and month questions. When asked to summarise, use the "
    "ARTICLES text and cite each article link. 'Mentions' are keyword matches "
    "in headlines, not confirmed cases; locations are places named in the text. "
    "If the data cannot answer the question, say so. Quote the date of every figure, prefer the most recent source, and flag when sources disagree. Never invent numbers, "
    "dates or places. Be concise."
)


def _split(s):
    return [x for x in str(s).split("; ") if x]


def _counts(series):
    return pd.Series([x for s in series for x in _split(s)],
                     dtype=object).value_counts()


def _fmt(counts, n):
    return ", ".join(f"{k} ({v})" for k, v in counts.head(n).items()) or "none"


def llm_available():
    return bool(os.getenv("GEMINI_API_KEY"))


def _prepare(df):
    d = df.copy()
    d["_t"] = pd.to_datetime(d["date"], errors="coerce", utc=True)
    d["month"] = d["_t"].dt.strftime("%Y-%m")
    return d.sort_values("_t", ascending=False)


def _summary(d):
    lines = [f"Total events: {len(d)}",
             "Mentions by pathogen: " + _fmt(_counts(d.pathogen), 12),
             "Mentions by location: " + _fmt(_counts(d.location), 12)]
    for m in sorted(d["month"].dropna().unique())[-12:]:
        g = d[d["month"] == m]
        lines.append(f"{m}: {len(g)} events; top locations: "
                     f"{_fmt(_counts(g.location), 5)}; top pathogens: "
                     f"{_fmt(_counts(g.pathogen), 5)}")
    return "\n".join(lines)


def _terms(q):
    words = re.findall(r"[a-z]+", q.lower())
    out = set(w for w in words if len(w) > 3)
    for w in words:
        out.update(difflib.get_close_matches(w, VOCAB, n=1, cutoff=0.8))
    return out


def _relevant(d, q, n=5):
    terms = _terms(q)
    hay = (d.title + " " + d.pathogen + " " + d.location).str.lower()
    score = hay.apply(lambda t: sum(w in t for w in terms))
    d = d.assign(_s=score)
    d = d[~d.link.str.contains("news.google.com", na=False)]
    hits = d[d._s > 0]
    d = hits if not hits.empty else d
    return d.sort_values("_t", ascending=False).head(n)


def _read(link):
    try:
        r = requests.get(link, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        soup = BeautifulSoup(r.text, "html.parser")
        text = " ".join(p.get_text(" ", strip=True) for p in soup.find_all("p"))
        return text[:2000]
    except Exception:
        return ""


def ask(q, df, history):
    if not llm_available():
        return "The copilot needs a free Gemini key. Set GEMINI_API_KEY (see README)."
    try:
        from openai import OpenAI
        d = _prepare(df)
        items = "\n".join(
            f"- {r.date} | {r.pathogen} | {r.location} | {r.counts} | {r.title} | {r.link}"
            for r in d.head(40).itertuples())
        t0 = time.time()
        top = _relevant(d, q)
        ex = ThreadPoolExecutor(max_workers=3)
        futs = [ex.submit(_read, l) for l in top.link]
        deadline = time.time() + 15
        texts = []
        for f in futs:
            try:
                texts.append(f.result(timeout=max(0.1, deadline - time.time())))
            except Exception:
                texts.append("")
        ex.shutdown(wait=False)
        t1 = time.time()
        articles = "\n\n".join(f"ARTICLE: {t}\nLINK: {l}\nTEXT: {x}"
                               for t, l, x in zip(top.title, top.link, texts) if x)
        system = (SYSTEM + "\n\nSUMMARY:\n" + _summary(d) + "\n\nEVENTS:\n" + items
                  + "\n\nARTICLES:\n" + (articles or "none could be read"))
        msgs = [{"role": "system", "content": system}]
        msgs += list(history[-4:])
        msgs.append({"role": "user", "content": q})
        client = OpenAI(api_key=os.getenv("GEMINI_API_KEY"), base_url=BASE_URL,
                        timeout=60, max_retries=0)
        resp = client.chat.completions.create(model=MODEL, messages=msgs,
                                              max_tokens=3000)
        out = resp.choices[0].message.content or "The model returned no text. Try again."
        return out + f"\n\n_Read pages {t1 - t0:.0f}s, model {time.time() - t1:.0f}s_"
    except Exception as e:
        return f"Copilot error:\n```\n{type(e).__name__}: {e}\n```"
