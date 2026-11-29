"""
scopus_pyb.py — pybliometrics set-up for this project, and conversion of the earlier raw-response
cache into pybliometrics' own cache.

init()            pybliometrics with the API key and InstToken from .env and the cache shared with
                  arc_grants and SmallProjects (SCOPUS_CACHE_DIR/Scopus/<api>/..., the layout of
                  arc_grants' init_scopus()); ~/.config/pybliometrics.cfg is not touched, and the
                  config written to SCOPUS_CACHE_DIR/pybliometrics.cfg holds no credentials.
convert_author()  copies complete Author Search results from SCOPUS_CACHE_DIR/raw_api/author/
                  (one JSON response page per file, written by scopus_link.Elsevier) into
                  pybliometrics' AuthorSearch cache: {dir}/STANDARD/md5(query), one JSON entry per
                  line. pybliometrics treats a cached file as the complete result set of its query,
                  so only queries whose cached pages hold every match are copied; queries with more
                  than one page of matches are left for pybliometrics to fetch in full.

The Scopus Search pages in raw_api/scopus/ are NOT converted: they hold only the 10 newest (and the
oldest) DOIs of each author, so as pybliometrics cache entries they would silently stand in for the
author's full list.

Usage:  .venv/bin/python researchers/scopus_pyb.py --convert-author [--verify 200]
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import random
from collections import defaultdict
from configparser import ConfigParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MAX_RATE = 6   # requests per second, all Scopus APIs


def _env() -> dict:
    env = {}
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def cache_root() -> Path:
    return Path(_env()["SCOPUS_CACHE_DIR"])


def init(max_rate: float | None = MAX_RATE):
    """Initialise pybliometrics with project credentials and the shared cache. max_rate caps every Scopus
    API at that many requests per second; None keeps pybliometrics' own limits (ScopusSearch 9/s,
    AuthorSearch 2/s, AuthorRetrieval 3/s)."""
    import pybliometrics
    env = _env()
    root = cache_root()
    cfg_path = root / "pybliometrics.cfg"
    c = ConfigParser()
    c.optionxform = str
    c["Directories"] = {}
    from pybliometrics.utils.constants import CACHE_PATH, DEFAULT_PATHS
    for api, p in DEFAULT_PATHS.items():
        # the SHARED cache: same layout as arc_grants' src/utils/scopus.py init_scopus()
        # (SCOPUS_CACHE_DIR/Scopus/<api>/...), so queries cached by arc_grants and SmallProjects
        # are reused here and ours are reused there
        c["Directories"][api] = str(root / Path(p).relative_to(CACHE_PATH))
    c["Authentication"] = {}            # credentials are passed in from .env, never written here
    c["Requests"] = {"Timeout": "60", "Retries": "5"}
    with open(cfg_path, "w") as f:
        c.write(f)
    pybliometrics.scopus.init(config_path=cfg_path, keys=[env["sco_apikey"]],
                              inst_tokens=[env["sco_insttoken"]] if env.get("sco_insttoken") else None)
    _thread_safe_throttle(max_rate)
    if max_rate is None:
        return cfg_path
    # cap every Scopus API at max_rate requests per second (pybliometrics' default for search is 9)
    from collections import deque
    from pybliometrics.utils import startup
    for api, d in startup._throttling_params.items():
        if d.maxlen and d.maxlen > max_rate:
            startup._throttling_params[api] = deque(maxlen=max(1, int(-(-max_rate // 1))))
    return cfg_path


_THROTTLE_PATCHED = False


def _thread_safe_throttle(max_rate: int | None) -> None:
    """pybliometrics' throttle (utils/get_content.py) is not thread-safe: every thread checks the
    request log before any of them has appended to it, so 16 threads start 16 requests at once and
    Scopus answers 429 (2026-11-29). This spaces the START of requests evenly at the API's rate —
    pybliometrics' own RATELIMITS value, or max_rate when given — across all threads of the process."""
    global _THROTTLE_PATCHED
    if _THROTTLE_PATCHED:
        return
    import threading
    import time as _t
    import pybliometrics.superclasses.base as base
    from pybliometrics.utils.constants import RATELIMITS
    real = base.get_content
    lock, nxt = threading.Lock(), {}

    def get_content(url, api, params, **kw):
        rate = RATELIMITS.get(api) or 0
        if max_rate:
            rate = min(rate, max_rate) if rate else max_rate
        if rate:
            with lock:
                now = _t.monotonic()
                t = max(now, nxt.get(api, 0.0))
                nxt[api] = t + 1.0 / rate
            if t > now:
                _t.sleep(t - now)
        return real(url, api, params, **kw)

    base.get_content = get_content
    _THROTTLE_PATCHED = True


def author_search_dir() -> Path:
    from pybliometrics.utils import get_config
    return Path(get_config().get("Directories", "AuthorSearch")) / "STANDARD"


def convert_author() -> dict:
    """raw_api/author pages → pybliometrics AuthorSearch cache (complete result sets only)."""
    pages = defaultdict(list)
    n_files = n_err = 0
    for f in glob.glob(str(cache_root() / "raw_api" / "author" / "*.json")):
        n_files += 1
        try:
            sr = json.loads(Path(f).read_text())["search-results"]
        except (KeyError, TypeError, json.JSONDecodeError):
            n_err += 1                      # cached error responses (bad query) carry no results
            continue
        q = sr["opensearch:Query"]["@searchTerms"]
        pages[q].append((int(sr.get("opensearch:startIndex") or 0), int(sr.get("opensearch:totalResults") or 0),
                         [e for e in sr.get("entry", []) if "error" not in e], os.path.getmtime(f)))
    out = author_search_dir()
    out.mkdir(parents=True, exist_ok=True)
    n_written = n_partial = n_empty = 0
    for q, ps in pages.items():
        ps.sort()
        total = ps[0][1]
        entries, seen = [], set()
        for _, _, es, _ in ps:
            for e in es:
                if e.get("dc:identifier") not in seen:
                    seen.add(e.get("dc:identifier"))
                    entries.append(e)
        if total == 0:
            n_empty += 1
        if len(entries) < total:
            n_partial += 1
            continue
        fn = out / hashlib.md5(q.encode("utf8")).hexdigest()
        # pybliometrics writes "" for an empty result set and one compact JSON entry per line otherwise
        fn.write_text("\n".join(json.dumps(e, separators=(",", ":")) for e in entries) if entries else "")
        mt = max(p[3] for p in ps)
        os.utime(fn, (mt, mt))
        n_written += 1
    return dict(files=n_files, error_responses=n_err, queries=len(pages), written=n_written,
                partial_skipped=n_partial, empty_written=n_empty, cache_dir=str(out))


def verify_author(n: int = 200, seed: int = 1) -> dict:
    """Read n converted queries back through pybliometrics with downloads forbidden; compare with raw."""
    import pybliometrics.superclasses.base as base
    from pybliometrics.scopus import AuthorSearch

    def _no_network(*a, **k):
        raise RuntimeError("network call attempted")
    real = base.get_content
    base.get_content = _no_network
    try:
        raw = {}
        for f in glob.glob(str(cache_root() / "raw_api" / "author" / "*.json")):
            try:
                sr = json.loads(Path(f).read_text())["search-results"]
            except (KeyError, TypeError, json.JSONDecodeError):
                continue
            q = sr["opensearch:Query"]["@searchTerms"]
            if (author_search_dir() / hashlib.md5(q.encode()).hexdigest()).exists():
                raw.setdefault(q, set()).update(e.get("dc:identifier") for e in sr.get("entry", [])
                                                if "error" not in e)
        random.seed(seed)
        qs = random.sample(sorted(raw), min(n, len(raw)))
        ok = 0
        for q in qs:
            s = AuthorSearch(q, refresh=False)
            got = {a.eid for a in (s.authors or [])}
            ok += got == {i.replace("AUTHOR_ID:", "9-s2.0-") for i in raw[q]}
        return dict(checked=len(qs), identical=ok)
    finally:
        base.get_content = real


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--convert-author", action="store_true")
    ap.add_argument("--verify", type=int, default=0)
    args = ap.parse_args()
    print("config:", init())
    if args.convert_author:
        print(json.dumps(convert_author(), indent=1))
    if args.verify:
        print(json.dumps(verify_author(args.verify), indent=1))


if __name__ == "__main__":
    main()
