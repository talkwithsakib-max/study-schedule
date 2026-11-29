#!/usr/bin/env python3
"""Collect upcoming Primary / NTRCA entries from the PUBLIC Live MCQ routine list
(https://web.livemcq.com/resources/routines) into schedule.json.
- No login, no paywall bypass. Checks robots.txt first and exits if disallowed.
- One request per run. On any failure the existing schedule.json is left untouched."""
import hashlib, json, re, sys, urllib.request, urllib.robotparser
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin

PAGE = "https://web.livemcq.com/resources/routines"
UA = "StudyPlannerBot/1.0 (personal use; low frequency)"
OUT = "schedule.json"

class Blocks(HTMLParser):
    """Splits the page into blocks, one per <h3> heading (= one exam card)."""
    def __init__(s):
        super().__init__(); s.b = []; s.cur = None; s.in_h3 = False; s.href = None
    def handle_starttag(s, t, a):
        if t == "h3":
            s.cur = {"title": "", "text": [], "link": None}; s.b.append(s.cur); s.in_h3 = True
        elif t == "a" and s.cur is not None:
            s.href = dict(a).get("href")
        elif t in ("br", "li", "p", "div") and s.cur is not None:
            s.cur["text"].append("\n")
    def handle_endtag(s, t):
        if t == "h3": s.in_h3 = False
        if t == "a": s.href = None
    def handle_data(s, d):
        if s.cur is None: return
        if s.in_h3: s.cur["title"] += d
        else:
            s.cur["text"].append(d)
            if s.href and "বিস্তারিত" in d and not s.cur["link"]: s.cur["link"] = s.href

def exam_of(title):
    if re.search(r"NTRCA|শিক্ষক নিবন্ধন", title): return "ntrca"
    if re.search(r"প্রাইমারি|প্রাথমিক", title): return "primary"
    return None

def parse(html, base=PAGE):
    p = Blocks(); p.feed(html); out = []
    for b in p.b:
        title = " ".join(b["title"].split()); ex = exam_of(title)
        if not ex: continue
        txt = "".join(b["text"])
        m = re.search(r"(\d{4}-\d{2}-\d{2})", txt)
        if not m: continue
        head, tail = txt[:m.start()], txt[m.end():]
        h = re.search(r"(\d+)\s*hr", tail); mi = re.search(r"(\d+)\s*min", tail); mk = re.search(r"(\d+)\s*নম্বর", tail)
        dur = (int(h.group(1)) * 60 if h else 0) + (int(mi.group(1)) if mi else 0)
        topic = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", head)).strip(" \n•")
        no = re.search(r"(?:পরীক্ষা|Exam)\s*[-–]?\s*([০-৯0-9]+)", topic)
        key = ex + "|" + title + "|" + (no.group(1) if no else m.group(1))
        out.append({"id": hashlib.sha1(key.encode()).hexdigest()[:12], "exam": ex, "title": title,
                    "date": m.group(1), "duration_min": dur or None, "marks": int(mk.group(1)) if mk else None,
                    "topic": topic or None, "url": urljoin(base, b["link"]) if b["link"] else base})
    return out

def merge(old, new, today):
    by = {e["id"]: e for e in old}; added = changed = 0
    for e in new:
        if e["id"] not in by: added += 1
        elif by[e["id"]] != e: changed += 1
        by[e["id"]] = e
    keep = (today - timedelta(days=7)).isoformat()
    return sorted((e for e in by.values() if e["date"] >= keep), key=lambda e: (e["date"], e["exam"])), added, changed

def main():
    rp = urllib.robotparser.RobotFileParser(urljoin(PAGE, "/robots.txt"))
    try: rp.read()
    except Exception as x: print("robots.txt unreadable, aborting:", x); return 1
    if not rp.can_fetch(UA, PAGE): print("robots.txt disallows this page, aborting"); return 1
    try:
        html = urllib.request.urlopen(urllib.request.Request(PAGE, headers={"User-Agent": UA}), timeout=30).read().decode("utf-8")
    except Exception as x: print("fetch failed, keeping old file:", x); return 1
    new = parse(html)
    try: old = json.load(open(OUT, encoding="utf-8")).get("entries", [])
    except Exception: old = []
    today = datetime.now(timezone(timedelta(hours=6))).date()
    entries, a, c = merge(old, new, today)
    json.dump({"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": PAGE, "entries": entries},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"ok: {len(new)} relevant on page, +{a} new, {c} changed, {len(entries)} stored"); return 0

if __name__ == "__main__": sys.exit(main())
