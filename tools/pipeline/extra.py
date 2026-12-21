"""Extra discovery + ranking sources (added 21 Dec 2026 after the 14-20 Dec A/B test).

- crossref_watch: online-first articles from a journal watchlist, by ISSN and Crossref deposit date
- openalex_citations: new works citing a seed set of core papers
- openalex_authors: new works by the named researchers, by OpenAlex author id
- embed: local text embeddings for semantic ranking against an interest profile (past featured papers + liked signals)
"""
import json, os, re, time, math
from common import get, post, clean, norm_doi, FetchError, openalex_key

def _oa(params):
    k = openalex_key()
    return {**params, "api_key": k} if k else params

CR = "https://api.crossref.org"
OA = "https://api.openalex.org"

JOURNALS = [
    "NeuroImage", "Imaging Neuroscience", "Human Brain Mapping", "Journal of Psychopharmacology", "Psychopharmacology",
    "Neuropsychopharmacology", "Biological Psychiatry: Cognitive Neuroscience and Neuroimaging", "Addiction Biology",
    "Psychophysiology", "Clinical Neurophysiology", "The Journal of Neuroscience", "Cerebral Cortex", "Brain Topography",
    "Network Neuroscience", "PLOS Computational Biology", "Nature Communications", "Communications Biology",
    "Scientific Reports", "Nature", "Nature Neuroscience", "Neuron", "Nature Human Behaviour", "Nature Mental Health",
    "Molecular Psychiatry", "Translational Psychiatry", "Biological Psychiatry", "JAMA Psychiatry", "Brain",
    "European Neuropsychopharmacology", "ACS Pharmacology & Translational Science", "ACS Chemical Neuroscience",
    "Psychedelic Medicine", "Journal of Psychedelic Studies", "Neuroscience of Consciousness", "Cortex",
    "Brain Stimulation", "Addiction", "Drug and Alcohol Dependence", "Journal of Behavioral Addictions",
    "International Journal of Psychophysiology", "European Journal of Neuroscience", "Journal of Neurophysiology",
    "Proceedings of the National Academy of Sciences", "Science Advances", "Neuropharmacology", "Entropy",
    "Communications Psychology", "Brain Research", "Psychological Medicine", "eNeuro",
]

def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

def resolve_issns(log, cache_path):
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    for j in JOURNALS:
        if j in cache:
            continue
        try:
            r = get(f"{CR}/journals", params={"query": j, "rows": 10})
            best = None
            for it in r["message"]["items"]:
                if _norm(it.get("title")) == _norm(j) or _norm(it.get("title")) == _norm(j.replace("The ", "")):
                    best = it; break
            cache[j] = best.get("ISSN", []) if best else []
        except Exception as e:
            log(f"crossref journal lookup failed: {j}: {e}"); cache[j] = []
        time.sleep(0.1)
    json.dump(cache, open(cache_path, "w"), indent=1)
    return cache

def crossref_watch(start, end, log, cache_path):
    issns = resolve_issns(log, cache_path)
    info = {"journals": len(JOURNALS), "unresolved": [j for j, v in issns.items() if not v], "per_journal": {}, "query_errors": []}
    allissn = [(j, i) for j, v in issns.items() for i in v]
    recs, seen = [], set()
    for k in range(0, len(allissn), 12):
        chunk = allissn[k:k + 12]
        filt = ",".join(f"issn:{i}" for _, i in chunk) + f",from-created-date:{start},until-created-date:{end},type:journal-article"
        cursor = "*"
        try:
            for _ in range(10):
                r = get(f"{CR}/works", params={"filter": filt, "rows": 1000, "cursor": cursor,
                        "select": "DOI,title,author,container-title,created,abstract,type,published,relation"}, timeout=60)
                items = r["message"]["items"]
                for x in items:
                    d = norm_doi(x.get("DOI"))
                    if d in seen: continue
                    seen.add(d)
                    venue = (x.get("container-title") or [""])[0]
                    info["per_journal"][venue] = info["per_journal"].get(venue, 0) + 1
                    authors = [clean(f'{a.get("given","")} {a.get("family","")}') for a in x.get("author", []) if a.get("family")]
                    recs.append({"title": clean((x.get("title") or [""])[0]), "authors": authors, "venue": venue,
                                 "date": "-".join(f"{p:02d}" for p in (x.get("created", {}).get("date-parts") or [[0]])[0]),
                                 "doi": d, "url": f"https://doi.org/{d}", "abstract": clean(x.get("abstract")),
                                 "source": "crossref", "pubtypes": [x.get("type", "")], "groups": set()})
                cursor = r["message"].get("next-cursor")
                if len(items) < 1000 or not cursor: break
        except Exception as e:
            info["query_errors"].append(f"{chunk[0][0]}..: {e}")
        time.sleep(0.2)
    if not recs and info["query_errors"]:
        raise FetchError("; ".join(info["query_errors"][:3]))
    info["records"] = len(recs)
    return recs, info

def _oa_rec(w, source, group):
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    ii = w.get("abstract_inverted_index") or {}
    pos = {p: t for t, ps in ii.items() for p in ps}
    doi = norm_doi(w.get("doi"))
    return {"title": clean(w.get("display_name")), "authors": [a["author"]["display_name"] for a in w.get("authorships", [])],
            "venue": src.get("display_name") or "", "date": w.get("publication_date", ""), "doi": doi,
            "url": f"https://doi.org/{doi}" if doi else (loc.get("landing_page_url") or w["id"]),
            "abstract": " ".join(pos[i] for i in sorted(pos)), "source": source,
            "pubtypes": [w.get("type") or ""], "groups": {group} if group else set()}

SEL = "id,doi,display_name,publication_date,type,primary_location,authorships,abstract_inverted_index,referenced_works"

def _oa_list(filt, log, cap=600):
    out, cursor = [], "*"
    while cursor and len(out) < cap:
        r = get(f"{OA}/works", params=_oa({"filter": filt, "per-page": 200, "cursor": cursor, "select": SEL}), timeout=60)
        out += r.get("results", [])
        cursor = r.get("meta", {}).get("next_cursor")
        if len(r.get("results", [])) < 200: break
    return out

def openalex_seed_ids(seed_dois, log):
    ids = {}
    for k in range(0, len(seed_dois), 50):
        chunk = seed_dois[k:k + 50]
        r = get(f"{OA}/works", params=_oa({"filter": "doi:" + "|".join(chunk), "per-page": 50, "select": "id,doi,display_name"}))
        for w in r.get("results", []):
            ids[w["id"].rsplit("/", 1)[-1]] = w.get("display_name")
    return ids

def openalex_citations(seed_dois, start, end, log):
    seeds = openalex_seed_ids(seed_dois, log)
    info = {"seed_dois": len(seed_dois), "seeds_resolved": len(seeds)}
    recs, sid = {}, list(seeds)
    for k in range(0, len(sid), 50):
        filt = f"cites:{'|'.join(sid[k:k + 50])},from_publication_date:{start},to_publication_date:{end}"
        for w in _oa_list(filt, log):
            if w["id"] in recs: continue
            rec = _oa_rec(w, "openalex-cites", "citation_chase")
            rec["cites_seeds"] = sorted(seeds[s] for s in seeds if f"https://openalex.org/{s}" in (w.get("referenced_works") or []))[:4]
            recs[w["id"]] = rec
    info["records"] = len(recs)
    return list(recs.values()), info

def openalex_author_ids(people, log, cache_path):
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    for p in people:
        if p["name"] in cache: continue
        r = get(f"{OA}/authors", params=_oa({"search": p["name"], "per-page": 5,
                "select": "id,display_name,works_count,cited_by_count,last_known_institutions,topics"}))
        cands = [a for a in r.get("results", []) if _norm(a["display_name"]).split()[-1] == _norm(p["surname"]).split()[-1]
                 and _norm(a["display_name"]).startswith(_norm(p["first"])[:3])]
        cands.sort(key=lambda a: -a.get("works_count", 0))
        cache[p["name"]] = [a["id"].rsplit("/", 1)[-1] for a in cands[:2] if a.get("works_count", 0) >= 5]
        time.sleep(0.1)
    json.dump(cache, open(cache_path, "w"), indent=1)
    return cache

def openalex_authors(people, start, end, log, cache_path):
    ids = openalex_author_ids(people, log, cache_path)
    allids = [i for v in ids.values() for i in v]
    info = {"people": len(people), "resolved": sum(1 for v in ids.values() if v), "unresolved": [k for k, v in ids.items() if not v]}
    recs = []
    if allids:
        filt = f"authorships.author.id:{'|'.join(allids)},from_publication_date:{start},to_publication_date:{end}"
        recs = [_oa_rec(w, "openalex-authors", "named_researchers") for w in _oa_list(filt, log)]
    info["records"] = len(recs)
    return recs, info

# ---------------- local text embeddings (fastembed, small ONNX model from Hugging Face) ----------------
EMB_MODEL = "BAAI/bge-small-en-v1.5"
_model = None

def embed(texts, log, cache_dir):
    """texts: list of (key, text). Returns {key: vector}; {} if the model can't be loaded (ranking then skips the semantic term)."""
    global _model
    try:
        if _model is None:
            os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
            from fastembed import TextEmbedding
            _model = TextEmbedding(EMB_MODEL, cache_dir=cache_dir)
        vecs = list(_model.embed([t for _, t in texts], batch_size=64))
        return {k: [float(x) for x in v] for (k, _), v in zip(texts, vecs)}
    except Exception as e:
        log(f"embeddings unavailable, semantic term skipped: {type(e).__name__}: {e}")
        return {}

def cos(a, b):
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0
