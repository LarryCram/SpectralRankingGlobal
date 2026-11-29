"""
scopus_work_graph.py — decide, paper by paper, whether the papers that Scopus and OpenAlex disagree
about belong to the Stanford person, with the work graph of arc_grants (src/oeuvre/work_graph.py and
the component rules of src/oeuvre/classify.py), adapted.

Input: researchers/scopus_doi_sets.py's outputs for a sample of persons (S: the person's full Scopus
profile; O: their OpenAlex author cluster; S\\O, O\\S with classes; X / Y outside identifiers).

The graph (per person, over the OpenAlex works of S ∪ O; as in arc_grants):
  features   coauthor     an author_idx on the work other than the person's own (cluster IDs and
                          any OpenAlex author holding the person's name on an S paper); only works
                          with fewer than HYPER_AUTHORS authors
             institution  an institution on the person's own authorship of the work
             venue        the work's source, unless a repository / ebook platform or a source with
                          more than VENUE_MAX_WORKS works
  a feature held by one work only links nothing; two works sharing a feature are joined;
  components are the connected parts (union-find).
Anchors: the papers both databases give the person (S∩O). The Stanford person's anchor is their
Scopus profile, which we take to be close to Stanford's own (a year or so older), so S is trusted
as the person except where the graph says a part of it is someone else.
Core: the component with the most anchors (then the most works).

Each disputed paper (S\\O and O\\S) is classed, as in arc_grants' classify.py:
  person    in the core, or in another component that holds an anchor
  namesake  in an unanchored component of BIG_COMPONENT+ works, most of them (>= SAME_YEARS) in the
            core's active years (p10-p90), whose field mix differs (cosine < SIMILAR_FIELD)
  fits      a smaller component or an isolated work whose top field is a core field
            (>= FIELD_MIN_SHARE of core works) and whose year is within FIT_PAD of the core's years
  unsure    the rest (in arc_grants: sent to Gemini)
Consequences:
  S\\O paper  person/fits → OpenAlex at fault (split across X, no author ID, or name missing)
             namesake    → Scopus has merged another person in
  O\\S paper  person/fits → Scopus at fault (a second profile Y, or the paper missing from Scopus)
             namesake    → OpenAlex has merged another person in

Validation by ORCID: where the Scopus profile carries an ORCID (from the Author Search results in
the shared cache, else Author Retrieval) and an OpenAlex author carries one, equal ORCIDs mean the
same person and different ORCIDs different people. The verdicts for X, Y and cluster members are
checked against that, beside the simpler co-author-share rule of scopus_doi_sets.py.

Stanford anchor: the fetched Scopus profile (papers up to 2025, articles, reviews and conference
papers) against Stanford's paper count and first/last years; large departures are listed.

Outputs (WORKING/researchers/scopus/doi_sets/): work_graph.parquet (one row per person and paper),
verdicts_ids.parquet (X / Y / members with verdict and ORCID truth), anchor_check.parquet.
Usage: .venv/bin/python researchers/scopus_work_graph.py
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from researchers.common import add_path_args, resolve_paths  # noqa: E402
from researchers import scopus_pyb  # noqa: E402
from researchers.scopus_link import pn, names_agree_any_order, norm_doi  # noqa: E402

# arc_grants src/oeuvre/work_graph.py and classify.py
HYPER_AUTHORS = 50
VENUE_MAX_WORKS = 100_000
VENUE_SKIP_TYPES = ("repository", "ebook platform")
BIG_COMPONENT = 5
SAME_YEARS = 0.5
SIMILAR_FIELD = 0.5
FIELD_MIN_SHARE = 0.05
FIT_PAD = 5
STANFORD_TYPES = ("ar", "re", "cp")      # Scopus subtypes Stanford counts: article, review, conference paper


# ── graph (pure, testable) ───────────────────────────────────────────────────

def components(works: list[int], features: list[tuple[int, tuple]]) -> dict[int, int]:
    """Connected components of works joined by shared features (a feature on one work links nothing).
    Returns work → component label (the smallest work in the component)."""
    parent = {w: w for w in works}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    by_feat = defaultdict(set)
    for w, f in features:
        if w in parent:
            by_feat[f].add(w)
    for ws in by_feat.values():
        if len(ws) > 1:
            ws = sorted(ws)
            r = find(ws[0])
            for w in ws[1:]:
                r2 = find(w)
                if r2 != r:
                    lo, hi = min(r, r2), max(r, r2)
                    parent[hi] = lo
                    r = lo
    return {w: find(w) for w in works}


def core_of(comp: dict[int, int], anchors: set[int]) -> int | None:
    """Component with the most anchored works, then the most works, then the smallest label."""
    n_anch, n = Counter(), Counter()
    for w, c in comp.items():
        n[c] += 1
        n_anch[c] += w in anchors
    if not n:
        return None
    return max(n, key=lambda c: (n_anch[c], n[c], -c))


def cosine(a: Counter, b: Counter) -> float:
    keys = set(a) | set(b)
    va = np.array([a.get(k, 0) for k in keys], float)
    vb = np.array([b.get(k, 0) for k in keys], float)
    d = np.linalg.norm(va) * np.linalg.norm(vb)
    return float(va @ vb / d) if d else 0.0


def classify(work: int, comp: dict[int, int], core: int, anchors: set[int],
             year: dict[int, int], field: dict[int, int]) -> str:
    """arc_grants classify.py's component rules for one work (no Gemini step)."""
    c = comp[work]
    members = [w for w, cc in comp.items() if cc == c]
    if c == core or any(w in anchors for w in members):
        return "person"
    core_w = [w for w, cc in comp.items() if cc == core]
    cy = [year[w] for w in core_w if year.get(w)]
    lo, hi = (np.percentile(cy, 10), np.percentile(cy, 90)) if cy else (None, None)
    core_f = Counter(field[w] for w in core_w if field.get(w) is not None)
    if len(members) >= BIG_COMPONENT:
        ys = [year[w] for w in members if year.get(w)]
        same = np.mean([lo <= y <= hi for y in ys]) if (ys and lo is not None) else 0
        mf = Counter(field[w] for w in members if field.get(w) is not None)
        if same >= SAME_YEARS and cosine(mf, core_f) < SIMILAR_FIELD:
            return "namesake"
        return "unsure"
    tot = sum(core_f.values())
    core_fields = {f for f, n in core_f.items() if tot and n / tot >= FIELD_MIN_SHARE}
    f, y = field.get(work), year.get(work)
    fits_f = f is None or f in core_fields
    fits_y = y is None or lo is None or (min(cy) - FIT_PAD <= y <= max(cy) + FIT_PAD)
    return "fits" if fits_f and fits_y else "unsure"


# ── data ─────────────────────────────────────────────────────────────────────

def norm_orcid(o) -> str | None:
    if not isinstance(o, str) or not o.strip():
        return None
    return o.strip().rsplit("/", 1)[-1].upper()


def scopus_orcids(cache_root: Path) -> dict[str, str]:
    """Scopus author id → ORCID, from every cached Author Search (raw pages and pybliometrics)."""
    out = {}
    for f in glob.glob(str(cache_root / "raw_api" / "author" / "*.json")):
        try:
            es = json.loads(Path(f).read_text())["search-results"].get("entry", [])
        except Exception:
            continue
        for e in es:
            if e.get("orcid"):
                out[str(e.get("dc:identifier", "")).split(":")[-1]] = norm_orcid(e["orcid"])
    for f in glob.glob(str(cache_root / "Scopus" / "author_search" / "STANDARD" / "*")):
        for line in Path(f).read_text().splitlines():
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("orcid"):
                out[str(e.get("dc:identifier", "")).split(":")[-1]] = norm_orcid(e["orcid"])
    return out


def person_graph(pid, S, O, own_all, name, w_of, au_by_work, wauth, wsrc, venue_ok, year, field):
    """Components, core and per-paper verdicts for one person (dicts in, list of rows out)."""
    works = sorted({w_of[x] for x in S | O if x in w_of})
    feats = []
    for wi in works:
        g = au_by_work.get(wi)
        if g is None:
            continue
        # the person's own authorship: one of their OpenAlex ids, or their name with no id
        is_own = (g.author_idx.isin(own_all) | (g.author_idx.isna() & np.array(
            [isinstance(n, str) and names_agree_any_order(pn(n), name) for n in g.author_name], bool))).to_numpy()
        for i in g[is_own].institution_idx.dropna().unique():
            feats.append((wi, ("i", int(i))))
        if (wauth.get(wi) or 0) < HYPER_AUTHORS:
            for a in g[~is_own & g.author_idx.notna().to_numpy()].author_idx.unique():
                feats.append((wi, ("a", int(a))))
        if wsrc.get(wi) in venue_ok:
            feats.append((wi, ("v", int(wsrc[wi]))))
    comp = components(works, feats)
    anchors = {w_of[x] for x in S & O if x in w_of}
    core = core_of(comp, anchors)
    rows = []
    for side, ds in (("S_only", S - O), ("O_only", O - S), ("both", S & O)):
        for x in ds:
            wi = w_of.get(x)
            if wi is None or core is None:
                v = "not_in_oa" if wi is None else "no_core"
            else:
                v = classify(wi, comp, core, anchors, year, field)
            rows.append(dict(pid=pid, doi=x, side=side, work_idx=wi, component=comp.get(wi),
                             in_core=(core is not None and comp.get(wi) == core), verdict=v))
    return rows


def main():
    ap = argparse.ArgumentParser()
    add_path_args(ap)
    ap.add_argument("--retrieve-missing-orcids", action="store_true",
                    help="Author Retrieval for outside Scopus ids with no cached ORCID (3 requests/s)")
    args = ap.parse_args()
    p = resolve_paths(args)
    d = p.out / "scopus" / "doi_sets"
    scopus_pyb.init()

    per = pd.read_parquet(d / "persons.parquet")
    dois = pd.read_parquet(d / "dois.parquet")
    sa = pd.read_parquet(d / "s_only_authorships.parquet")
    so = pd.read_parquet(d / "s_only.parquet")
    oo = pd.read_parquet(d / "o_only.parquet")
    oth = pd.read_parquet(d / "others.parquet")
    pl = pd.read_parquet(p.out / "scopus" / "person_links.parquet")
    per = per.merge(pl[["pid", "member_ids"]], on="pid", how="left")
    names = {r.pid: pn(r.authfull) for r in per.itertuples()}

    con = duckdb.connect()
    con.execute("SET threads = 12")
    con.execute("SET memory_limit = '16GB'")
    con.register("_d", pd.DataFrame({"doi": dois.doi.dropna().unique()}))
    w = con.execute(f"""SELECT w.work_idx, lower(w.doi) AS doi, w.publication_year AS year, w.authors_count,
                               w.source_id
        FROM read_parquet('{p.works_glob}') w WHERE lower(w.doi) IN (SELECT doi FROM _d)""").fetchdf()
    w["doi"] = w.doi.map(norm_doi)
    w = w.sort_values("work_idx").drop_duplicates("doi")            # one OpenAlex work per DOI
    con.register("_wk", w[["work_idx"]])
    au = con.execute(f"""SELECT a.work_idx, a.author_idx, a.author_name, a.institution_idx
        FROM read_parquet('{p.authorships_glob}') a SEMI JOIN _wk USING (work_idx)""").fetchdf()
    topics = str(Path(p.authorships_glob).parent.parent / "work_topics" / "*.parquet")
    fld = con.execute(f"""SELECT work_idx, arg_max(field_idx, score) AS field
        FROM read_parquet('{topics}') SEMI JOIN _wk USING (work_idx) GROUP BY 1""").fetchdf()
    src = con.execute(f"SELECT source_idx AS source_id, type, works_count FROM read_parquet('{p.openalex}/sources.parquet')").fetchdf()
    venue_ok = set(src[(~src.type.isin(VENUE_SKIP_TYPES)) & (src.works_count.fillna(0) <= VENUE_MAX_WORKS)].source_id)
    year, field = dict(zip(w.work_idx, w.year)), dict(zip(fld.work_idx, fld.field))
    wauth, wsrc, w_of = dict(zip(w.work_idx, w.authors_count)), dict(zip(w.work_idx, w.source_id)), dict(zip(w.doi, w.work_idx))
    au_by_work = {k: g for k, g in au.groupby("work_idx")}

    rows = []
    for r in per.itertuples():
        S = set(dois[(dois.pid == r.pid) & (dois.side == "S")].doi)
        O = set(dois[(dois.pid == r.pid) & (dois.side == "O")].doi)
        own = {int(r.author_idx)} | {int(m.lstrip("A")) for m in (r.member_ids if r.member_ids is not None else [])}
        own_all = own | set(sa[(sa.pid == r.pid) & sa.author_idx.notna()].author_idx.astype("int64"))
        rows += person_graph(r.pid, S, O, own_all, names[r.pid], w_of, au_by_work, wauth, wsrc, venue_ok, year, field)
    g = pd.DataFrame(rows)
    # the database each disputed paper's identifier came from
    g = g.merge(so.rename(columns={"cls": "s_cls"}), on=["pid", "doi"], how="left")
    g = g.merge(oo.rename(columns={"cls": "o_cls", "other": "scopus_other"}), on=["pid", "doi"], how="left")
    xs = sa[sa.author_idx.notna()].drop_duplicates(["pid", "doi"])[["pid", "doi", "author_idx"]]
    g = g.merge(xs.rename(columns={"author_idx": "oa_other"}), on=["pid", "doi"], how="left")
    g.to_parquet(d / "work_graph.parquet", index=False)

    # ── identifier-level verdicts and ORCID truth ─────────────────────────────
    sco = scopus_orcids(scopus_pyb.cache_root())
    pers_orcid = {r.pid: sco.get(str(r.au_id)) for r in per.itertuples()}
    member_rows = []
    for r in per.itertuples():
        for m in {int(r.author_idx)} | {int(x.lstrip("A")) for x in (r.member_ids if r.member_ids is not None else [])}:
            member_rows.append(dict(pid=r.pid, oa_id=m))
    mem = pd.DataFrame(member_rows)
    oa_ids = pd.concat([mem.oa_id, g.oa_other.dropna().astype("int64")]).drop_duplicates()
    con.register("_ids", pd.DataFrame({"author_idx": oa_ids}))
    oa_orc = con.execute(f"""SELECT author_idx, orcid FROM read_parquet('{p.authors_glob}')
        SEMI JOIN _ids USING (author_idx)""").fetchdf()
    oa_orcid = {int(a): norm_orcid(o) for a, o in zip(oa_orc.author_idx, oa_orc.orcid)}

    if args.retrieve_missing_orcids:
        from pybliometrics.scopus import AuthorRetrieval
        for y in g.scopus_other.dropna().unique():
            if str(y) not in sco:
                try:
                    sco[str(y)] = norm_orcid(AuthorRetrieval(str(y), view="STANDARD").orcid)
                except Exception:
                    sco[str(y)] = None

    def truth(a, b):
        if not a or not b:
            return None
        return "same" if a == b else "different"

    ids = []
    # X: OpenAlex authors outside the cluster holding S papers  (person → OpenAlex split)
    for (pid, x), gg in g[g.side == "S_only"].dropna(subset=["oa_other"]).groupby(["pid", "oa_other"]):
        v = Counter(gg.verdict)
        ids.append(dict(pid=pid, kind="X_openalex", ident=str(int(x)), n=len(gg), verdicts=dict(v),
                        graph="same" if v["person"] + v["fits"] >= v["namesake"] + v["unsure"] else "different",
                        truth=truth(pers_orcid.get(pid), oa_orcid.get(int(x)))))
    # Y: other Scopus profiles holding O papers  (person → Scopus split)
    for (pid, y), gg in g[g.side == "O_only"].dropna(subset=["scopus_other"]).groupby(["pid", "scopus_other"]):
        if gg.o_cls.iloc[0] != "other_au":
            continue
        v = Counter(gg.verdict)
        ids.append(dict(pid=pid, kind="Y_scopus", ident=str(y), n=len(gg), verdicts=dict(v),
                        graph="same" if v["person"] + v["fits"] >= v["namesake"] + v["unsure"] else "different",
                        truth=truth(pers_orcid.get(pid), sco.get(str(y)))))
    # cluster members: their O\S papers (person → OpenAlex merge when different)
    o_only = g[g.side == "O_only"]
    for r in mem.itertuples():
        mo = oa_orcid.get(r.oa_id)
        ids.append(dict(pid=r.pid, kind="member", ident=str(r.oa_id), n=None, verdicts=None, graph=None,
                        truth=truth(pers_orcid.get(r.pid), mo)))
    ids = pd.DataFrame(ids)
    # the co-author-share rule of scopus_doi_sets.py, for comparison
    cs = oth.assign(ident=np.where(oth.id_type == "openalex", oth.author_idx.astype("Int64").astype(str), oth.au_id.astype(str)))
    cs["coauthor_rule"] = cs.kind.map({"oa_split": "same", "scopus_split": "same", "scopus_merge": "different",
                                       "oa_merge": "different"})
    ids = ids.merge(cs[["pid", "ident", "coauthor_rule"]], on=["pid", "ident"], how="left")
    ids.to_parquet(d / "verdicts_ids.parquet", index=False)

    # ── Stanford anchor: fetched profile against the Stanford record ──────────
    from pybliometrics.scopus import ScopusSearch
    stan = pd.read_parquet(p.stanford_dir / "stanford_career.parquet", columns=["authfull", "np", "firstyr", "lastyr"])
    an = []
    for r in per.itertuples():
        res = ScopusSearch(f"AU-ID({r.au_id})", view="STANDARD", subscriber=True).results or []
        yrs = [int(x.coverDate[:4]) for x in res if x.coverDate and x.coverDate[:4].isdigit()]
        typed = [x for x in res if x.subtype in STANFORD_TYPES and x.coverDate and x.coverDate[:4] <= "2025"]
        an.append(dict(pid=r.pid, scopus_docs=len(res), scopus_typed_to2025=len(typed),
                       scopus_first=min(yrs) if yrs else None, scopus_last=max(yrs) if yrs else None))
    an = per[["pid", "authfull", "np", "stratum"]].merge(pd.DataFrame(an), on="pid")
    an = an.merge(stan.drop_duplicates(["authfull", "np"]), on=["authfull", "np"], how="left")
    an["ratio"] = an.scopus_typed_to2025 / an.np
    an.to_parquet(d / "anchor_check.parquet", index=False)

    # ── report ───────────────────────────────────────────────────────────────
    print("disputed papers by side and verdict:")
    print(pd.crosstab(g.side, g.verdict).to_string())
    print("\nidentifier verdicts against ORCID truth:")
    for k, gg in ids[ids.truth.notna()].groupby("kind"):
        print(f"  {k}: n with ORCID truth = {len(gg)}")
        if k != "member":
            print("    work graph:", pd.crosstab(gg.truth, gg.graph).to_dict())
            print("    co-author rule:", pd.crosstab(gg.truth, gg.coauthor_rule.fillna("n/a")).to_dict())
        else:
            print("    truth:", gg.truth.value_counts().to_dict())
    print("\nStanford anchor (Scopus papers to 2025 / Stanford papers):",
          an.ratio.describe(percentiles=[.05, .25, .5, .75, .95]).round(2).to_dict())
    print("  outside 0.67-1.5:", int(((an.ratio < 0.67) | (an.ratio > 1.5)).sum()), "of", len(an))


if __name__ == "__main__":
    main()
