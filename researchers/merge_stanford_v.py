"""
merge_stanford_v.py — Merge Stanford 2% list with OpenAlex spectral v-scores.

Reads:
  WORKING/researchers/stanford_oa_match.parquet
  WORKING/researchers/author_v_2000_2025_baseline.parquet

Writes:
  WORKING/researchers/stanford_oa_match_v.parquet
    (original match data + all v-score columns from author_v)

Usage:
  .venv/bin/python researchers/merge_stanford_v.py \
      --working /home/lc/s/SpectralRankingGlobal_WORKING_Oct26
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from researchers.common import add_path_args, resolve_paths  # noqa: E402


def main(paths):
    print("Loading stanford_oa_match...")
    match = pd.read_parquet(paths.stanford_match)
    print(f"  Shape: {match.shape}")
    print(f"  Matched: {(match['status'] == 'matched').sum()}")

    print("\nLoading author_v...")
    av = pd.read_parquet(paths.author_v)
    print(f"  Shape: {av.shape}")

    # Convert author_idx to int64 for consistent merge
    match['author_idx'] = match['author_idx'].astype('Int64')  # nullable int
    
    print("\nMerging on author_idx...")
    merged = match.merge(av, left_on='author_idx', right_on='author_idx', how='left')
    print(f"  Merged shape: {merged.shape}")
    
    n_with_v = merged['pubv_full'].notna().sum()
    n_missing_v = merged['pubv_full'].isna().sum()
    print(f"  With v-scores: {n_with_v:,}")
    print(f"  Missing v-scores: {n_missing_v:,}")

    out = paths.working / 'researchers' / 'stanford_oa_match_v.parquet'
    print(f"\nWriting to {out.name}...")
    merged.to_parquet(out, index=False)
    print(f"  Done: {merged.shape[0]:,} rows, {merged.shape[1]:,} columns")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    add_path_args(parser)
    parser.add_argument('-y', '--yes', action='store_true', help='Skip confirmation')
    args = parser.parse_args()
    paths = resolve_paths(args)
    
    if not args.yes:
        print(f"Output: {paths.working / 'researchers' / 'stanford_oa_match_v.parquet'}")
        if input("Proceed? [y/N] ").lower() != 'y':
            sys.exit(1)
    
    main(paths)
