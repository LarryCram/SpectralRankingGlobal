"""Where paper exports go, and the provenance record written beside them.

Each paper in the Papers repo (PAPERS_DIR, default ~/Projects/Papers) has a
generated/ folder that only export scripts write. Every run adds or replaces
its entry in generated/PROVENANCE.yaml: the command, this repo's commit and
whether it had uncommitted changes, the inputs, and the files it wrote.
"""
from __future__ import annotations

import datetime
import os
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
START = time.time()


def papers_dir() -> Path:
    return Path(os.environ.get("PAPERS_DIR", Path.home() / "Projects" / "Papers"))


def generated_dir(paper: str) -> Path:
    d = papers_dir() / paper / "generated"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True).stdout.strip()


def record(paper: str, inputs: dict | None = None) -> Path:
    """Record this run in <paper>/generated/PROVENANCE.yaml; outputs are the files written since import."""
    gen = generated_dir(paper)
    f = gen / "PROVENANCE.yaml"
    data = (yaml.safe_load(f.read_text()) if f.exists() else None) or {}
    script = Path(sys.argv[0]).resolve().relative_to(ROOT).as_posix()
    command = " ".join([script, *sys.argv[1:]])
    outputs = sorted(p.relative_to(gen).as_posix() for p in gen.rglob("*")
                     if p.is_file() and p.name != "PROVENANCE.yaml" and p.stat().st_mtime >= START)
    data.setdefault("source_repo", "LarryCram/SpectralRankingGlobal")
    data.setdefault("runs", {})[command] = {
        "commit": _git("rev-parse", "--short", "HEAD"),
        "uncommitted_changes": bool(_git("status", "--porcelain")),
        "run_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "inputs": {k: str(v) for k, v in (inputs or {}).items()},
        "outputs": outputs,
    }
    f.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    return f
