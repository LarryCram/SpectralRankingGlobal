"""
scopus_profiles.py — every document of every linked Stanford person's Scopus profile.

A profile already in the shared cache as arc_grants' full-record query AU-ID(<id>) (STANDARD view)
is read from there at no cost. Every other profile is fetched with the fields restricted to
FIELDS: full STANDARD pages take ~5.7 s per 200 records and Scopus answers 429 when more than ~8
requests are in flight, so full records would take ~4 days; restricted pages take ~0.5 s. pybliometrics
caches a search by its query text alone and treats the file as the full result, so the restricted
fetch uses its own query text, AU-ID(<id>) AND PUBYEAR > 1000 (the same documents), and never
overwrites the full-record AU-ID(<id>) entries arc_grants reads. Its results are taken from the raw
entries (pybliometrics' .results needs fields these pages leave out).
Rate: pybliometrics' own limit (ScopusSearch 9 requests/s), spaced evenly across threads
(scopus_pyb._thread_safe_throttle); keep workers <= 8.

Errors, as in arc_grants 00f: a 429 pauses every worker and the same profile is retried after
BACKOFF waits; if the last wait still fails the run stops cleanly. Any other error (in practice read
timeouts on profiles of very-many-author papers) is retried once with SMALL_PAGE-document pages, then
logged and skipped (fetched on the next run). A rerun skips nothing explicitly: cached profiles are
read from the cache.

Output (WORKING/researchers/scopus/profiles/): part_NNNNN.parquet, one row per (au_id, document):
au_id, eid, doi (lower case), year, subtype; written every PART_SIZE profiles so memory stays small
and a stopped run keeps its parts; failed.parquet, run.log.
Usage: .venv/bin/python researchers/scopus_profiles.py [--workers 16] [--limit N]
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from researchers.common import add_path_args, resolve_paths  # noqa: E402
from researchers import scopus_pyb  # noqa: E402

BACKOFF = [15, 60, 120, 240, 480, 960, 1800]   # a lone 429 needs only a short pause
FIELDS = "dc:identifier,prism:doi,prism:coverDate,subtype"
RESTRICTED = "AU-ID({}) AND PUBYEAR > 1000"          # first run (2026-11-29): no titles
FIELDS_T = FIELDS + ",dc:title"
RESTRICTED_T = "AU-ID({}) AND PUBYEAR > 1001"          # with titles (2026-11-30): own cache entry (PUBYEAR needs 4 digits)
SMALL_PAGE = 25
PART_SIZE = 5000
COLS = ["au_id", "eid", "doi", "year", "subtype", "title"]


class Fetcher:
    def __init__(self, out: Path, log):
        from pybliometrics.scopus import ScopusSearch
        from pybliometrics.exception import Scopus429Error
        self.search, self.e429 = ScopusSearch, Scopus429Error
        self.out, self.log = out, log
        self.go = threading.Event()
        self.go.set()
        self.lock = threading.Lock()
        self.stop = None
        self.rows, self.part, self.done, self.docs, self.failed, self.waits = [], 0, 0, 0, [], 0
        self.t0 = time.time()
        self.full_cached = self.titled_cached = self.untitled_cached = set()

    def flush(self) -> None:
        with self.lock:
            rows, self.rows = self.rows, []
            part = self.part
            self.part += 1
        if rows:
            pd.DataFrame(rows, columns=COLS).to_parquet(self.out / f"part_{part:05d}.parquet", index=False)

    def one(self, au: str) -> None:
        small = False
        for attempt in range(len(BACKOFF) + 2):
            if self.stop:
                return
            self.go.wait()
            try:
                kw = {"count": SMALL_PAGE} if small else {}
                # cache first: arc_grants' full records (titles), then our titled, then our untitled pages
                if au in self.full_cached:
                    q = self.search(f"AU-ID({au})", view="STANDARD", subscriber=True, refresh=False, **kw)
                elif au in self.titled_cached or au not in self.untitled_cached:
                    q = self.search(RESTRICTED_T.format(au), view="STANDARD", subscriber=True, refresh=False,
                                    field=FIELDS_T, **kw)
                else:
                    q = self.search(RESTRICTED.format(au), view="STANDARD", subscriber=True, refresh=False,
                                    field=FIELDS, **kw)
                ents = q._json or []
                rows = [(au, str(e.get("dc:identifier", "")).replace("SCOPUS_ID:", "2-s2.0-") or None,
                         (e.get("prism:doi") or "").lower() or None, (e.get("prism:coverDate") or "")[:4] or None,
                         e.get("subtype"), e.get("dc:title")) for e in ents if "error" not in e]
                flush = False
                with self.lock:
                    self.rows += rows
                    self.done += 1
                    self.docs += len(rows)
                    if self.done % 1000 == 0:
                        el = time.time() - self.t0
                        self.log(f"profiles {self.done:,}; documents {self.docs:,}; {self.docs / el:.0f} docs/s; "
                                 f"429 waits {self.waits}; failed {len(self.failed)}")
                    flush = self.done % PART_SIZE == 0
                if flush:
                    self.flush()
                return
            except self.e429 as e:
                if attempt >= len(BACKOFF):
                    with self.lock:
                        self.stop = f"429 after {len(BACKOFF)} waits: {e}"
                    self.log(f"STOP {self.stop}")
                    return
                with self.lock:
                    if self.go.is_set():          # the first worker to see the 429 pauses everyone
                        self.go.clear()
                        self.waits += 1
                        wait = BACKOFF[attempt]
                        self.log(f"429 on {au} ({e}); all workers pause {wait} s (wait {attempt + 1}/{len(BACKOFF)})")
                        threading.Timer(wait, self.go.set).start()
            except Exception as e:                # once more with small pages, then skip
                if not small:
                    small = True
                    self.log(f"error on {au}: {repr(e)[:120]}; retrying with {SMALL_PAGE}-document pages")
                    continue
                with self.lock:
                    self.failed.append((au, repr(e)[:200]))
                self.log(f"error on {au}: {repr(e)[:200]}")
                return


def main():
    ap = argparse.ArgumentParser()
    add_path_args(ap)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--skip-high-reliability", action="store_true",
                    help="leave out links whose OpenAlex author is already a reliable stand-in for the profile")
    ap.add_argument("--rate", type=float, default=None,
                    help="requests per second (default: pybliometrics' own limit, 9 for Scopus Search)")
    args = ap.parse_args()
    p = resolve_paths(args)
    out = p.out / "scopus" / "profiles"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("part_*.parquet"):          # parts are rebuilt from the cache on every run
        f.unlink()
    logf = open(out / "run.log", "a")

    def log(msg):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    scopus_pyb.init(max_rate=args.rate)           # None: pybliometrics' own rate limits
    pl = pd.read_parquet(p.out / "scopus" / "person_links.parquet")
    pl = pl[pl.status == "linked"]
    if args.skip_high_reliability:
        # confidence 1, >= 8 of the sampled DOIs shared, agrees with name matching, one OpenAlex profile,
        # OpenAlex works 0.5-2x Stanford's np, not conflated: here the full Scopus list adds ~4% of papers
        # (5,000-person check, 2026-11-30), so the OpenAlex author is used as it stands
        hr = ((pl.confidence >= 1) & (pl.shared >= 8) & (pl.agrees == True) & (pl.member_ids.map(len) <= 1)
              & (pl.oa_works_count / pl.np).between(0.5, 2) & ~pl.oa_conflated.fillna(False).astype(bool))
        keep = set(pl[~hr].au_id.astype(str))
        log(f"skipping high-reliability links: {int(hr.sum()):,} persons; profiles kept {len(keep):,}")
        pl = pl[pl.au_id.astype(str).isin(keep)]
    ids = sorted(pl.au_id.astype(str).unique())
    if args.limit:
        ids = ids[:args.limit]
    log(f"start: {len(ids):,} Scopus profiles, {args.workers} workers, rate {args.rate or 'pybliometrics default'}")
    f = Fetcher(out, log)
    import hashlib
    from pybliometrics.utils import get_config
    std = Path(get_config().get("Directories", "ScopusSearch")) / "STANDARD"
    have = {x.name for x in std.iterdir()}
    md5 = lambda q: hashlib.md5(q.encode()).hexdigest()
    f.full_cached = {a for a in ids if md5(f"AU-ID({a})") in have}
    f.titled_cached = {a for a in ids if md5(RESTRICTED_T.format(a)) in have}
    f.untitled_cached = {a for a in ids if md5(RESTRICTED.format(a)) in have}
    log(f"in the shared cache: full records {len(f.full_cached):,}; with titles {len(f.titled_cached):,}; "
        f"without titles {len(f.untitled_cached):,} (kept as they are, without titles)")
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(f.one, ids))
    f.flush()
    pd.DataFrame(f.failed, columns=["au_id", "error"]).to_parquet(out / "failed.parquet", index=False)
    log(f"done: profiles {f.done:,}; documents {f.docs:,}; failed {len(f.failed)}; 429 waits {f.waits}; "
        f"stop={f.stop}; {time.time() - f.t0:.0f}s")


if __name__ == "__main__":
    main()
