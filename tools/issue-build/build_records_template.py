#!/usr/bin/env python3
"""Per-issue bookkeeping script (template). Generalised from ab/2026-11-29/build_records.py (Issue 006).

One run does four things, in this order:
  1. appends archive rows to archive/items.jsonl (dedupe by DOI, else lower-cased title; append only)
  2. writes ab/<DATE>/provenance.json (weekly items only, with found_by A/B/AB)
  3. appends one line per Catch-up paper to catchup-log.jsonl
  4. appends the issue block to sent-log.md with EMAIL STATUS: SEND PENDING
     (the parent agent changes it to SENT <date> ~<time> UK time after the reader presses Send)

Copy to ab/<DATE>/build_records.py, fill in ISS/DATE/COVERAGE, ROWS and CATCHUP, then run it ONCE:
    python3 ab/<DATE>/build_records.py
Running it twice appends the catch-up-log and sent-log blocks twice (archive rows are deduped). Use --dry-run first.
"""
import json, pathlib, sys
from collections import Counter

ROOT = pathlib.Path("/workspace/newsletter")      # change if your layout differs
ISS, DATE = "007", "2026-12-06"                    # issue number (3 digits) and issue date (the Sunday)
COVERAGE = "2026-11-30 to 2026-12-06"              # Monday to Sunday
WEB = f"https://<GITHUB_USER>.github.io/<REPO_NAME>/issues/{ISS}.html"
THEME = ""                                         # Catch-up theme on a themed week, else ""
DRY = "--dry-run" in sys.argv
C, P = "Clinical", "Pre-clinical"

def R(section, title, authors, venue, pub, doi, itype, modality, drugs, pops, methods, topics,
      summary, caveats, stage, pub_status, found_by, url=None, **kw):
    """One archive row. stage = Clinical / Pre-clinical / "" ; pub_status = Peer reviewed / Preprint /
    Reviewed preprint / Registered / "" ; found_by = A / B / AB (weekly items) or None (Catch-up)."""
    d = dict(issue=ISS, issue_date=DATE, section=section, title=title, authors=authors, venue=venue,
             pub_date=pub, doi=doi, url=url or (f"https://doi.org/{doi}" if doi else ""), item_type=itype,
             modality=modality, drugs=drugs, populations=pops, methods=methods, topics=topics,
             summary=summary, caveats=caveats, verified=True)
    if stage: d["stage"] = stage
    if pub_status: d["pub_status"] = pub_status
    if found_by: d["found_by"] = found_by
    d.update(kw)
    return d

# ---- weekly items: section titles EXACTLY as in content.py SECTIONS (the archive tabs key on them) ----
ROWS = [
    R("The headline act", "<Item headline as printed>", ["Surname A", "Surname B"], "bioRxiv (preprint)", "2026-12-01",
      "10.xxxx/xxxxx", "preprint", "EEG", [], ["healthy volunteers"], ["EEG"], ["topic"],
      "One or two sentence summary.", "Short caveats.", C, "Preprint", "B"),
    R("Datasets and tools", "<Tool name: what it does>", ["Surname A"], "Journal", "2026-12-02",
      "10.xxxx/yyyyy", "tool", "EEG", [], [], ["toolbox"], ["toolbox"],
      "What the tool does.", "", "", "Peer reviewed", "AB"),
]

# ---- Catch-up: (title, authors, venue, year, doi, modality, drugs, methods, interest_area, summary, caveats,
#                 since_then_text, reading_level, code_data_or_empty)
CATCHUP = [
    ("<Paper title>", ["Surname A", "Surname B"], "Journal", "2018", "10.xxxx/zzzzz", "EEG", [], ["EEG"],
     "<Rotation area>", "What it found and why it mattered.", "Caveats.",
     "One verified line on what happened next, with its DOI link.", "Read the methods", ""),
]

cu_rows = []
for t, a, v, y, doi, mod, drugs, meth, area, summ, cav, since, lvl, code in CATCHUP:
    r = R("Catch-up", t, a, v, y, doi, "paper", mod, drugs, [], meth, ["Catch-up", area], summ, cav, "",
          "Peer reviewed", None, catchup=True, interest_area=area, since_then=since, reading_level=lvl)
    if code: r["code_data"] = code
    cu_rows.append(r)

# 1. archive append (dedupe by DOI, else title)
ap = ROOT / "archive/items.jsonl"
ex = [json.loads(l) for l in ap.read_text(encoding="utf-8").splitlines() if l.strip()]
dois = {(e.get("doi") or "").lower() for e in ex if e.get("doi")}
titles = {(e.get("title") or "").lower() for e in ex}
new = []
for r in ROWS + cu_rows:
    if (r["doi"] and r["doi"].lower() in dois) or r["title"].lower() in titles:
        print("skip duplicate:", r["title"][:70]); continue
    new.append(r)
print(f"archive rows to add: {len(new)}")

# 2. provenance (weekly items only)
cnt = Counter(r["found_by"] for r in ROWS)
prov = dict(issue=ISS, issue_date=DATE, coverage=COVERAGE,
            counts={"total_weekly": len(ROWS), "A_only": cnt.get("A", 0), "B_only": cnt.get("B", 0),
                    "both": cnt.get("AB", 0), "catchup": len(cu_rows)},
            note="<What each method supplied; notable single-method finds; items surfaced but excluded and why; chatter summary.>",
            items=[dict(section=r["section"], title=r["title"], doi=r["doi"], url=r["url"], found_by=r["found_by"]) for r in ROWS])

# 4. sent-log block
lines = [f"\n## Issue #{ISS} — <Newsletter name> (built {DATE}; combined A+B issue; coverage {COVERAGE}; published {WEB} ; "
         f"EMAIL STATUS: SEND PENDING — draft card prepared)"]
lines += [f"- [{ISS}|{r['found_by']}] {r['title']} ({r['venue']}, {r['pub_date']}). — {r['url']} — {DATE}" for r in ROWS]
lines += [f"- [{ISS}|CU] {r['title']} — {r['url']} — {DATE}" for r in cu_rows]

if DRY:
    print(json.dumps(prov, indent=1, ensure_ascii=False)); print("\n".join(lines)); sys.exit(0)

with ap.open("a", encoding="utf-8") as f:
    for r in new: f.write(json.dumps(r, ensure_ascii=False) + "\n")
(ROOT / f"ab/{DATE}").mkdir(parents=True, exist_ok=True)
json.dump(prov, open(ROOT / f"ab/{DATE}/provenance.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
with open(ROOT / "catchup-log.jsonl", "a", encoding="utf-8") as f:   # 3.
    for r in cu_rows:
        f.write(json.dumps(dict(date=DATE, doi=r["doi"], title=r["title"], year=int(r["pub_date"][:4]),
                                interest_area=r["interest_area"], issue=ISS, theme=THEME), ensure_ascii=False) + "\n")
open(ROOT / "sent-log.md", "a", encoding="utf-8").write("\n".join(lines) + "\n")
print("done:", dict(cnt), "catch-up", len(cu_rows))
