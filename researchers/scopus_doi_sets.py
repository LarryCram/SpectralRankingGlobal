"""
scopus_doi_sets.py — compare a Stanford person's full Scopus DOI set with the DOI set of their
linked OpenAlex author cluster, to measure how often each database splits one person across
several identifiers or merges several people under one.

For a stratified sample of linked persons (person_links.parquet):

  S  DOIs of the person's Scopus profile, complete (pybliometrics ScopusSearch, AU-ID query,
     STANDARD view, cursor paging)
  O  DOIs of all works of the linked OpenAlex cluster (main author_idx plus member_ids)

  S∩O        agreed works
  S\\O        Scopus-only: looked up in OpenAlex
               not_in_oa        the DOI is not in OpenAlex
               oa_other_id      an authorship with the person's name under an author_idx outside the
                                cluster (X)
               oa_no_id         an authorship with the person's name and no author_idx
               oa_no_name       in OpenAlex, but no authorship with the person's name
  O\\S        OpenAlex-only: looked up in Scopus (DOI OR-queries, COMPLETE view for author IDs)
               not_in_scopus    the DOI is not in Scopus
               other_au         an author with the person's name under another Scopus AU-ID (Y)
               no_name          in Scopus, but no author with the person's name
               same_au          the person's own AU-ID (an indexing inconsistency)

Which database is at fault is decided by co-authors, a third source independent of both
identifiers: S∩O is the person's agreed core. The disputed papers (those of X inside S, those of Y
inside O) belong to the person when they share OpenAlex co-authors with the core at least half as
often as core papers share co-authors with each other.
  X (OpenAlex author outside the cluster, ≥ 3 papers of S)
       linked     → OpenAlex has split the person (X holds some of their papers)
       not linked → Scopus has merged someone else's papers into the profile
  Y (another Scopus AU-ID with the person's name, ≥ 3 papers of O)
       linked     → Scopus has split the person (Y is a second profile)
       not linked → OpenAlex has merged someone else's papers into the cluster
share_in_S / share_in_O (how much of X's / Y's own output lies in S / O) are kept for context.

Outputs in WORKING/researchers/scopus/doi_sets/: persons.parquet (one row per person),
dois.parquet (one row per DOI and side), s_only.parquet / o_only.parquet (the disputed DOIs with
their class), s_only_authorships.parquet (name-agreeing OpenAlex authorships on S\\O papers),
others.parquet (X and Y identifiers with their overlap).
Usage: .venv/bin/python researchers/scopus_doi_sets.py [--per-stratum 100] [--max-reverse 240]
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from researchers.common import add_path_args, resolve_paths  # noqa: E402
from researchers import scopus_pyb  # noqa: E402
from researchers.scopus_link import pn, names_agree_any_order, norm_doi  # noqa: E402

DOIS_PER_QUERY = 60          # DOI("…") OR … clauses per GET (the API rejects much longer URLs)
MIN_OTHER = 3                # DOIs an outside identifier must hold before its own set is fetched
SPLIT_SHARE = 0.5            # overlap share separating "same person" from "someone else"


def sample(pl: pd.DataFrame, per: int, seed: int) -> pd.DataFrame:
    l = pl[pl.status == "linked"].copy()
    l["n_members"] = l.member_ids.map(len)
    l["oa_ratio"] = l.oa_works_count / l.np
    strata = {
        "single": l[(l.n_members <= 1) & l.oa_ratio.between(0.5, 2)],
        "split": l[l.n_members >= 2],
        "oa_large": l[l.oa_ratio > 4],
        "oa_small": l[l.oa_ratio < 0.5],
        "random": l,
    }
    parts = []
    for k, d in strata.items():
        s = d.sample(min(per, len(d)), random_state=seed).assign(stratum=k)
        parts.append(s)
    return pd.concat(parts, ignore_index=True).drop_duplicates("pid")


def scopus_dois(au: str) -> pd.DataFrame:
    from pybliometrics.scopus import ScopusSearch
    s = ScopusSearch(f"AU-ID({au})", view="STANDARD", subscriber=True)
    rows = [(r.eid, norm_doi(r.doi), r.coverDate) for r in (s.results or [])]
    return pd.DataFrame(rows, columns=["eid", "doi", "cover_date"])


def _doi_chunk(chunk: list[str]) -> pd.DataFrame:
    from pybliometrics.scopus import ScopusSearch
    q = " OR ".join(f'DOI("{d}")' for d in chunk)
    try:
        s = ScopusSearch(q, view="COMPLETE", subscriber=True)
    except Exception:                   # a malformed DOI breaks the whole OR-query: retry one by one
        return scopus_by_doi_single(chunk) if len(chunk) > 1 else pd.DataFrame(columns=["doi", "au_ids", "au_names"])
    return pd.DataFrame([dict(doi=norm_doi(r.doi), au_ids=r.author_ids, au_names=r.author_names)
                         for r in (s.results or [])], columns=["doi", "au_ids", "au_names"])


def scopus_by_doi(dois: list[str], workers: int = 1) -> pd.DataFrame:
    """Scopus records for a list of DOIs, with author IDs and names (COMPLETE view). The API is the
    bottleneck (one page is a network round trip), so chunks run in parallel threads; pybliometrics'
    per-process throttle (capped at 6/s in scopus_pyb.init) is shared by the threads."""
    chunks = [c for i in range(0, len(dois), DOIS_PER_QUERY)
              if (c := [d for d in dois[i:i + DOIS_PER_QUERY] if '"' not in d])]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        out = list(ex.map(_doi_chunk, chunks))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["doi", "au_ids", "au_names"])


def scopus_by_doi_single(dois: list[str]) -> pd.DataFrame:
    from pybliometrics.scopus import ScopusSearch
    rows = []
    for d in dois:
        try:
            s = ScopusSearch(f'DOI("{d}")', view="COMPLETE", subscriber=True)
        except Exception:
            continue
        for r in (s.results or []):
            rows.append(dict(doi=norm_doi(r.doi), au_ids=r.author_ids, au_names=r.author_names))
    return pd.DataFrame(rows, columns=["doi", "au_ids", "au_names"])


def main():
    ap = argparse.ArgumentParser()
    add_path_args(ap)
    ap.add_argument("--per-stratum", type=int, default=100)
    ap.add_argument("--max-reverse", type=int, default=240, help="O\\S DOIs looked up in Scopus per person")
    ap.add_argument("--seed", type=int, default=20261129)
    ap.add_argument("--workers", type=int, default=4, help="parallel Scopus requests (shared 6/s throttle)")
    args = ap.parse_args()
    p = resolve_paths(args)
    out = p.out / "scopus" / "doi_sets"
    out.mkdir(parents=True, exist_ok=True)
    scopus_pyb.init()
    t0 = time.time()

    pl = pd.read_parquet(p.out / "scopus" / "person_links.parquet")
    smp = sample(pl, args.per_stratum, args.seed)
    print(f"sample: {len(smp)} persons  {smp.stratum.value_counts().to_dict()}", flush=True)

    # ── S: full Scopus DOI sets ──────────────────────────────────────────────
    def _one(r):
        return scopus_dois(str(r.au_id)).assign(pid=r.pid)
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        S = list(ex.map(_one, smp.itertuples()))
    print(f"  S: {len(S)} profiles  [{time.time()-t0:.0f}s]", flush=True)
    S = pd.concat(S, ignore_index=True)
    S = S[S.doi.notna()].drop_duplicates(["pid", "doi"])

    # ── O: DOIs of the OpenAlex clusters, and OpenAlex records of S ──────────
    cl = smp[["pid", "author_idx", "member_ids"]].copy()
    cl["ids"] = [sorted({int(a)} | {int(m.lstrip("A")) for m in ms}) for a, ms in zip(cl.author_idx, cl.member_ids)]
    cl = cl[["pid", "ids"]].explode("ids").rename(columns={"ids": "author_idx"})
    con = duckdb.connect()
    con.execute("SET threads = 12")
    con.execute("SET memory_limit = '16GB'")
    con.register("_cl", cl)
    con.register("_sd", S[["pid", "doi"]])
    con.execute(f"""CREATE TEMP TABLE _ow AS
        SELECT DISTINCT c.pid, a.work_idx FROM read_parquet('{p.authorships_glob}') a
        JOIN _cl c ON c.author_idx = a.author_idx""")
    con.execute(f"""CREATE TEMP TABLE _wd AS
        SELECT w.work_idx, lower(w.doi) AS doi FROM read_parquet('{p.works_glob}') w
        WHERE w.doi IS NOT NULL AND (w.work_idx IN (SELECT work_idx FROM _ow)
                                     OR lower(w.doi) IN (SELECT doi FROM _sd))""")
    O = con.execute("SELECT DISTINCT o.pid, d.doi FROM _ow o JOIN _wd d USING (work_idx)").fetchdf()
    O["doi"] = O.doi.map(norm_doi)
    O = O[O.doi.notna()].drop_duplicates(["pid", "doi"])           # DOIs that do not normalise are dropped
    # authorships on the OpenAlex works of S\O
    so = S.merge(O, on=["pid", "doi"], how="left", indicator=True)
    so = so[so._merge == "left_only"][["pid", "doi"]]
    con.register("_so", so)
    sa = con.execute(f"""
        SELECT s.pid, s.doi, a.author_idx, a.author_name
        FROM _so s JOIN _wd d ON d.doi = s.doi
        JOIN read_parquet('{p.authorships_glob}') a ON a.work_idx = d.work_idx""").fetchdf()
    in_oa = set(con.execute("SELECT DISTINCT s.pid || '|' || s.doi FROM _so s JOIN _wd d ON d.doi = s.doi")
                .fetchdf().iloc[:, 0])
    names = {r.pid: pn(r.authfull) for r in smp.itertuples()}
    sa = sa[[isinstance(n, str) and names_agree_any_order(pn(n), names[pid]) for pid, n in zip(sa.pid, sa.author_name)]]

    def s_class(pid, doi):
        if f"{pid}|{doi}" not in in_oa:
            return "not_in_oa"
        h = sa[(sa.pid == pid) & (sa.doi == doi)]
        if h.author_idx.notna().any():
            return "oa_other_id"
        return "oa_no_id" if len(h) else "oa_no_name"
    so["cls"] = [s_class(a, b) for a, b in zip(so.pid, so.doi)]

    # ── O\S looked up in Scopus ──────────────────────────────────────────────
    os_ = O.merge(S[["pid", "doi"]], on=["pid", "doi"], how="left", indicator=True)
    os_ = os_[os_._merge == "left_only"][["pid", "doi"]]
    os_ = os_.sample(frac=1, random_state=args.seed).groupby("pid").head(args.max_reverse)
    print(f"  O\\S DOIs to look up in Scopus: {len(os_):,}  [{time.time()-t0:.0f}s]", flush=True)
    rec = scopus_by_doi(sorted(os_.doi.unique()), workers=args.workers)
    rec = rec.drop_duplicates("doi")
    au_of = dict(zip(smp.pid, smp.au_id.astype(str)))
    recd = rec.set_index("doi")

    def o_class(pid, doi):
        if doi not in recd.index:
            return "not_in_scopus", None
        ids = str(recd.at[doi, "au_ids"] or "").split(";")
        nms = str(recd.at[doi, "au_names"] or "").split(";")
        if au_of[pid] in ids:
            return "same_au", au_of[pid]
        for a, n in zip(ids, nms):
            if n and names_agree_any_order(pn(n.strip()), names[pid]):
                return "other_au", a
        return "no_name", None
    cls = [o_class(a, b) for a, b in zip(os_.pid, os_.doi)]
    os_["cls"] = [c[0] for c in cls]
    os_["other"] = [c[1] for c in cls]

    # ── X (OpenAlex) and Y (Scopus) identifiers outside the person's own ─────
    X = (sa[sa.author_idx.notna()].groupby(["pid", "author_idx"]).doi.nunique()
         .rename("n_in_S").reset_index())
    X = X[X.n_in_S >= MIN_OTHER]
    con.register("_x", X[["author_idx"]].drop_duplicates())
    xd = con.execute(f"""
        SELECT DISTINCT a.author_idx, lower(w.doi) AS doi FROM read_parquet('{p.authorships_glob}') a
        SEMI JOIN _x USING (author_idx)
        JOIN read_parquet('{p.works_glob}') w ON w.work_idx = a.work_idx WHERE w.doi IS NOT NULL""").fetchdf()
    xd["doi"] = xd.doi.map(norm_doi)
    x_n = xd.groupby("author_idx").doi.nunique().rename("n_total")
    X = X.merge(x_n, on="author_idx", how="left")
    X["share_in_S"] = [len(set(xd[xd.author_idx == a].doi) & set(S[S.pid == pid].doi)) / max(n, 1)
                       for pid, a, n in zip(X.pid, X.author_idx, X.n_total)]

    Y = (os_[os_.cls == "other_au"].groupby(["pid", "other"]).doi.nunique().rename("n_in_O").reset_index())
    Y = Y[Y.n_in_O >= MIN_OTHER]
    yrows = []
    for r in Y.itertuples():
        yd = scopus_dois(str(r.other))
        yset = set(yd.doi.dropna())
        oset = set(O[O.pid == r.pid].doi)
        yrows.append(dict(n_total=len(yset), share_in_O=len(yset & oset) / max(len(yset), 1)))
    Y = pd.concat([Y.reset_index(drop=True), pd.DataFrame(yrows)], axis=1) if len(Y) else \
        Y.assign(n_total=[], share_in_O=[])

    # ── which database is right: co-authors of the disputed papers ───────────
    # The agreed core (S∩O) is the person by both databases. A disputed paper set belongs to the
    # person when its papers share co-authors (OpenAlex author_idx, excluding the person's own IDs)
    # with the core about as often as core papers share co-authors with each other.
    core = S.merge(O, on=["pid", "doi"])[["pid", "doi"]]
    disp_x = sa[sa.author_idx.isin(X.author_idx)][["pid", "doi", "author_idx"]].drop_duplicates()
    y_dois = os_[os_.cls == "other_au"][["pid", "doi", "other"]]
    y_dois = y_dois[y_dois.set_index(["pid", "other"]).index.isin(Y.set_index(["pid", "other"]).index)]
    alld = pd.concat([core.doi, disp_x.doi, y_dois.doi]).drop_duplicates()
    con.register("_ad", pd.DataFrame({"doi": alld}))
    co = con.execute(f"""
        SELECT d.doi, a.author_idx FROM _wd d SEMI JOIN _ad USING (doi)
        JOIN read_parquet('{p.authorships_glob}') a ON a.work_idx = d.work_idx
        WHERE a.author_idx IS NOT NULL""").fetchdf()
    co["doi"] = co.doi.map(norm_doi)
    co_of = co.groupby("doi").author_idx.apply(set).to_dict()
    own = cl.groupby("pid").author_idx.apply(lambda s: set(int(x) for x in s)).to_dict()
    xids = set(X.author_idx.astype("int64")) if len(X) else set()

    def coauthors(pid, doi):
        return co_of.get(doi, set()) - own.get(pid, set()) - xids

    def link_share(pid, dois, core_dois):
        """share of `dois` with >= 1 co-author on another core paper"""
        pool = {}
        for d in core_dois:
            for a in coauthors(pid, d):
                pool[a] = pool.get(a, 0) + 1
        hits = 0
        for d in dois:
            c = coauthors(pid, d)
            own_core = d in core_dois
            if any(pool.get(a, 0) > (1 if own_core else 0) for a in c):
                hits += 1
        return hits / max(len(dois), 1)

    core_by = core.groupby("pid").doi.apply(set).to_dict()
    base = {pid: link_share(pid, ds, ds) for pid, ds in core_by.items()}
    X["link_share"] = [link_share(pid, set(disp_x[(disp_x.pid == pid) & (disp_x.author_idx == a)].doi),
                                  core_by.get(pid, set())) for pid, a in zip(X.pid, X.author_idx)]
    X["core_link_share"] = X.pid.map(base)
    Y["link_share"] = [link_share(pid, set(y_dois[(y_dois.pid == pid) & (y_dois.other == o)].doi),
                                  core_by.get(pid, set())) for pid, o in zip(Y.pid, Y.other)]
    Y["core_link_share"] = Y.pid.map(base)
    # papers linked to the core by co-authors (at least half as often as core papers are) belong to
    # the person: then the database that left them out has split the person; otherwise the
    # database that included them has merged someone else in
    X["kind"] = np.where(X.link_share >= 0.5 * X.core_link_share, "oa_split", "scopus_merge")
    Y["kind"] = np.where(Y.link_share >= 0.5 * Y.core_link_share, "scopus_split", "oa_merge")

    # ── per person ────────────────────────────────────────────────────────────
    per = smp[["pid", "authfull", "np", "au_id", "author_idx", "stratum", "oa_works_count"]].copy()
    nS = S.groupby("pid").doi.nunique().rename("n_S")
    nO = O.groupby("pid").doi.nunique().rename("n_O")
    nI = S.merge(O, on=["pid", "doi"]).groupby("pid").doi.nunique().rename("n_SO")
    per = per.join(nS, on="pid").join(nO, on="pid").join(nI, on="pid").fillna({"n_S": 0, "n_O": 0, "n_SO": 0})
    for c in ("not_in_oa", "oa_other_id", "oa_no_id", "oa_no_name"):
        per = per.join(so[so.cls == c].groupby("pid").size().rename(f"S_{c}"), on="pid")
    n_looked = os_.groupby("pid").size().rename("O_looked_up")
    per = per.join(n_looked, on="pid")
    for c in ("not_in_scopus", "other_au", "no_name", "same_au"):
        per = per.join(os_[os_.cls == c].groupby("pid").size().rename(f"O_{c}"), on="pid")
    for k, d in (("oa_split", X), ("scopus_merge", X), ("scopus_split", Y), ("oa_merge", Y)):
        per = per.join(d[d.kind == k].groupby("pid").size().rename(f"n_{k}"), on="pid")
    per = per.fillna(0)
    per["jaccard"] = per.n_SO / (per.n_S + per.n_O - per.n_SO).clip(lower=1)
    per.to_parquet(out / "persons.parquet", index=False)
    pd.concat([S.assign(side="S"), O.assign(side="O")]).to_parquet(out / "dois.parquet", index=False)
    so.to_parquet(out / "s_only.parquet", index=False)              # S\O with OpenAlex class
    sa[["pid", "doi", "author_idx", "author_name"]].to_parquet(out / "s_only_authorships.parquet", index=False)
    os_.to_parquet(out / "o_only.parquet", index=False)             # O\S looked up, with Scopus class
    pd.concat([X.assign(id_type="openalex"), Y.rename(columns={"other": "au_id"}).assign(id_type="scopus")]
              ).to_parquet(out / "others.parquet", index=False)

    # ── report ───────────────────────────────────────────────────────────────
    print(f"\npersons: {len(per)}   [{time.time()-t0:.0f}s]")
    g = per.groupby("stratum")
    rep = pd.DataFrame({
        "persons": g.size(),
        "median |S|": g.n_S.median(), "median |O|": g.n_O.median(),
        "median S in O": g.apply(lambda d: (d.n_SO / d.n_S.clip(lower=1)).median()),
        "median O in S": g.apply(lambda d: (d.n_SO / d.n_O.clip(lower=1)).median()),
        "median Jaccard": g.jaccard.median(),
        "OA split (X)": g.apply(lambda d: (d.n_oa_split > 0).mean()),
        "Scopus merge (X)": g.apply(lambda d: (d.n_scopus_merge > 0).mean()),
        "Scopus split (Y)": g.apply(lambda d: (d.n_scopus_split > 0).mean()),
        "OA merge (Y)": g.apply(lambda d: (d.n_oa_merge > 0).mean()),
    })
    print(rep.round(2).to_string())
    tot = lambda pre: per[[c for c in per if c.startswith(pre)]].sum()
    print("\nS\\O DOIs by class:", tot("S_").astype(int).to_dict())
    print("O\\S DOIs looked up, by class:", tot("O_").astype(int).to_dict())


if __name__ == "__main__":
    main()
