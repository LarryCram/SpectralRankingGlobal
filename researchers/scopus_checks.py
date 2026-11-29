"""
scopus_checks.py — checks on the Stanford → Scopus → OpenAlex links that use the person's full
Scopus profile (fetched by scopus_doi_sets.py through pybliometrics; cached).

anchor   The Stanford record is built from Scopus about a year before our fetch, so the person's
         profile should hold about Stanford's paper count (np: every document type) and start in
         Stanford's first year. Links that do not are "bizarre": in the 2026-11-29 sample, 1% of
         random persons, almost all common Chinese names where linking chose another person.
ORCID    norm_orcid / scopus_orcids: the ORCID iD on Scopus profiles (from the cached Author Search
         results), for checks against OpenAlex authors and ORCID works lists.

(The arc_grants work graph was tried here for papers the two databases dispute and dropped on
2026-11-29: against the persons' own ORCID works lists it joined namesakes' papers to the person,
24-37% accuracy on OpenAlex-only papers against 91% for trusting the Scopus profile. See CHANGELOG.)

Output: WORKING/researchers/scopus/doi_sets/anchor_check.parquet
Usage:  .venv/bin/python researchers/scopus_checks.py
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from researchers.common import add_path_args, resolve_paths  # noqa: E402
from researchers import scopus_pyb  # noqa: E402


_ORCID = __import__("re").compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dXx]")


def norm_orcid(o) -> str | None:
    """The bare ORCID iD: OpenAlex gives https://orcid.org/…, Scopus Author Search '[0000-…]'."""
    if not isinstance(o, str):
        return None
    m = _ORCID.search(o)
    return m.group(0).upper() if m else None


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


def anchor_check(per: pd.DataFrame, p) -> pd.DataFrame:
    """The fetched Scopus profile against the Stanford record of the same person: Stanford's np counts
    every Scopus document of the profile (all types; checked on humanities profiles, where articles are a
    minority), and firstyr is the profile's first publication year. Stanford v9 is ~a year older than our
    fetch, so the profile should hold about as many documents and start in the same year."""
    from pybliometrics.scopus import ScopusSearch
    from researchers.match_stanford import stanford_persons
    sp = stanford_persons(p.stanford_dir)[["pid", "firstyr", "sid_career", "sid_singleyr"]]
    rows = []
    for r in per.itertuples():
        res = ScopusSearch(f"AU-ID({r.au_id})", view="STANDARD", subscriber=True).results or []
        yrs = [int(x.coverDate[:4]) for x in res if x.coverDate and x.coverDate[:4].isdigit()]
        rows.append(dict(pid=r.pid, scopus_docs=len(res),
                         scopus_docs_to2026=sum(y <= 2026 for y in yrs),
                         scopus_first=min(yrs) if yrs else None, scopus_last=max(yrs) if yrs else None))
    an = per[["pid", "authfull", "np", "stratum", "au_id"]].merge(pd.DataFrame(rows), on="pid").merge(sp, on="pid", how="left")
    an["ratio"] = an.scopus_docs_to2026 / an.np
    an["first_diff"] = an.scopus_first - an.firstyr
    an["bizarre"] = (an.ratio < 0.67) | (an.ratio > 1.5) | (an.first_diff.abs() > 3)
    return an


def report_anchor(an: pd.DataFrame) -> None:
    print("\nStanford anchor (Scopus documents to 2026 / Stanford np):",
          an.ratio.describe(percentiles=[.05, .25, .5, .75, .95]).round(2).to_dict())
    print("  first year: Scopus - Stanford:", an.first_diff.describe(percentiles=[.05, .5, .95]).round(1).to_dict())
    print(f"  bizarre (ratio outside 0.67-1.5 or first year off by > 3): {int(an.bizarre.sum())} of {len(an)}")
    print(an[an.bizarre].sort_values("ratio")[["authfull", "stratum", "np", "scopus_docs_to2026", "firstyr",
                                                "scopus_first", "ratio"]].to_string(index=False))


def main():
    ap = argparse.ArgumentParser()
    add_path_args(ap)
    args = ap.parse_args()
    p = resolve_paths(args)
    d = p.out / "scopus" / "doi_sets"
    scopus_pyb.init()
    per = pd.read_parquet(d / "persons.parquet")
    an = anchor_check(per, p)
    an.to_parquet(d / "anchor_check.parquet", index=False)
    report_anchor(an)


if __name__ == "__main__":
    main()
