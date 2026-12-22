#!/usr/bin/env python3
"""Build the swipe feed's data for one week: the search's runners-up that did not make the issue.
Run AFTER the issue's rows are in archive/items.jsonl, so featured papers are left out.
Usage: build_feed.py <pipeline out>/<Sunday>/candidates.json      (NEWSLETTER_ROOT = newsletter root)
Writes site/feed/weeks/<Sunday>.json and site/feed/weeks.json. Safe to rerun.
The site is public: only bibliographic fields and the paper's own abstract are written. Scores, matched
queries, named researchers and anything else that reveals the private brief must never be added here."""
import html, json, os, pathlib, re, sys
ROOT = pathlib.Path(os.environ.get("NEWSLETTER_ROOT") or pathlib.Path(__file__).resolve().parents[3])
FEED = ROOT / "site/feed"
TEX = {r"\times": "×", r"\pm": "±", r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\theta": "θ", r"\delta": "δ", r"\le": "≤", r"\ge": "≥", r"\approx": "≈", r"\sim": "~"}
MAX_POSTS, MAX_ABSTRACT = 40, 2500

def ndoi(s):
    m = re.search(r"10\.\d{4,9}/\S+", s or "")
    return re.sub(r"v\d+$", "", m.group(0).lower().rstrip(".")) if m else ""
def ntitle(s): return re.sub(r"[^a-z0-9]+", " ", html.unescape(s or "").lower()).strip()
def clean(s):
    s = html.unescape(html.unescape(s or ""))
    s = re.sub(r"</?[a-zA-Z][^<>]*>", " ", s)
    if "$" in s:   # light LaTeX tidy-up: common symbols only
        for k, v in TEX.items(): s = re.sub(re.escape(k) + r"(?![a-zA-Z])", v, s)
        s = re.sub(r"\$+\s*([^$]{1,60}?)\s*\$+", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()
def abstract(s):
    s = re.sub(r"^(abstract|summary)\b[:.\s]*", "", clean(s), flags=re.I)
    return s if len(s) <= MAX_ABSTRACT else s[:MAX_ABSTRACT].rsplit(" ", 1)[0] + "…"

def main(path):
    d = json.load(open(path, encoding="utf-8"))
    start, end = d["window"]
    dois, titles = set(), set()
    def seen(doi, title): dois.add(ndoi(doi)); titles.add(ntitle(title))
    for f in ("archive/items.jsonl", "archive/shortlist.jsonl"):
        p = ROOT / f
        for l in p.read_text(encoding="utf-8").splitlines() if p.exists() else []:
            if l.strip():
                r = json.loads(l); seen(r.get("doi") or r.get("url"), r.get("title"))
    for p in (FEED / "weeks").glob("*.json"):          # never repeat a paper from another week
        if p.stem != end:
            for r in json.loads(p.read_text(encoding="utf-8"))["posts"]: seen(r["id"], r["title"])
    dois.discard(""); titles.discard("")
    out, left_out = [], {"already featured or posted": 0, "no abstract": 0}
    for c in sorted(d["candidates"] + d["reviews"], key=lambda x: -x["score"]):
        doi, title, ab = ndoi(c.get("doi") or c.get("url")), clean(c["title"]).rstrip("."), abstract(c.get("abstract"))
        if doi in dois or ntitle(title) in titles: left_out["already featured or posted"] += 1; continue
        if len(ab) < 100: left_out["no abstract"] += 1; continue
        seen(doi, title); dois.discard("")
        out.append({"id": doi or c["url"], "title": title, "authors": [clean(a) for a in c["authors"]][:12],
                    "venue": re.sub(r"\s*\(Cold Spring Harbor Laboratory\)", "", clean(c.get("venue"))),
                    "date": (c.get("date") or "")[:10], "url": f"https://doi.org/{doi}" if doi else c["url"],
                    "abstract": ab, "preprint": bool(c.get("is_preprint")), "review": bool(c.get("is_review")),
                    "modality": c.get("modality") if c.get("modality") in ("EEG/MEG", "fMRI") else ""})
    out = out[:MAX_POSTS]
    (FEED / "weeks").mkdir(parents=True, exist_ok=True)
    (FEED / "weeks" / f"{end}.json").write_text(json.dumps({"start": start, "end": end, "posts": out}, ensure_ascii=False, indent=0), encoding="utf-8")
    names = sorted((p.stem for p in (FEED / "weeks").glob("*.json")), reverse=True)
    (FEED / "weeks.json").write_text(json.dumps({"weeks": names}), encoding="utf-8")
    print(f"{end}: {len(out)} posts; left out {left_out}")
if __name__ == "__main__": main(sys.argv[1])
