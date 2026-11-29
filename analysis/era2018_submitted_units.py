"""
era2018_submitted_units.py — influence of the works Australian institutions actually submitted to ERA 2018.

ERA 2018 units of evaluation were built from the outputs of staff employed on the census date
(31 March 2017) that carry the institution on their byline, as selected and FoR-coded by the
institution. The emulation's institution nodes are instead every work with the institution in its
OpenAlex byline. This script re-scores each Australian unit on its ERA-submitted works, holding
the world network fixed.

In the bipartite ranking (m = 0110, alpha = 1) an institution's score is linear in its works:

    pi_I(y) = sum_s H_SI[s, y] pi_S(s) = sum_j omega_jy g_j,
    g_j     = sum_{i cites j} ew_ij pi_S(s(i)) / R_s(i),      R_s = row sum of C_SI,
    v_y     = A pi_I(y) / a_y,   a_y = sum_j f_j omega_jy,   A = sum a_S + sum a_I,

so given the converged source scores pi_S, any set of works can be scored. Changing one
institution's work set leaves pi_S essentially unchanged (first order). Variants per (HEP, code):

  v_byline_frac  all byline works, author-fractional weights   (reproduces the published v; check)
  v_byline_full  all byline works, each counted once           (counting effect)
  v_sub_full     works the HEP submitted to ERA 2018, each counted once   (ERA's unit)

Works are coded by the primary emulation (journal + conference lists); a submitted work outside
the listed outlets, or in a source not retained in the unit, does not enter.

Output: WORKING/era2018_journal_conf/submitted/era2018_submitted_units.parquet
Usage:  .venv/bin/python analysis/era2018_submitted_units.py [--sub era2018_journal_conf]
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import replace
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))
from util import load_config  # noqa: E402
from run_era2018 import (ERA_WINDOW, ERA_WHITELIST_TAU, get_era_run,  # noqa: E402
                         build_scratch_unit_candidacy)
from build_edge_list_field import build_edge_list  # noqa: E402

SUBMITTED = ROOT / "data" / "era2018_submitted_works.parquet"


def hep_institutions(data_dir: Path) -> pd.DataFrame:
    k = pd.read_excel(data_dir / "HEP_concordances.xlsx", sheet_name="Keys")
    k["institution_idx"] = k.institution_idx.astype(str).str.lstrip("I").astype("int64")
    return k[["HEP", "institution_idx"]].rename(columns={"HEP": "hep"})


def score_division(db, code: str, cand_dir: Path, rank_dir: Path, tmp: Path,
                   cr_path: str, whitelist: str) -> pd.DataFrame:
    fw = str(cand_dir / f"fw_journal_division_{ERA_WINDOW}.parquet")
    sc = str(cand_dir / f"journal_division_source_cands_{ERA_WINDOW}.parquet")
    ic = str(cand_dir / f"journal_division_inst_cands_{ERA_WINDOW}.parquet")
    members = (int(code),)
    run = replace(get_era_run(0, "baseline"), field_idx=int(code))
    sc_u, ic_u = build_scratch_unit_candidacy(db, sc, ic, tmp, code, members)
    el = str(tmp / f"_sub_{code}_el.parquet")
    build_edge_list(db, fw, cr_path, sc_u, ic_u, run, el, member_ids=members,
                    filter_col_override="subfield_idx",
                    whitelist_s_path=whitelist, whitelist_tau_abs=ERA_WHITELIST_TAU)

    rk = pd.read_parquet(rank_dir / f"rankings_div_{code}_{ERA_WINDOW}_baseline.parquet")
    S = rk[rk.unit_type == "S"][["unit_idx", "pi", "a_p"]].rename(columns={"unit_idx": "source_idx"})
    U = rk[rk.unit_type == "U"][["unit_idx", "pi", "v", "a_p"]].rename(columns={"unit_idx": "institution_idx"})
    A = S.a_p.sum() + U.a_p.sum()
    db.register("_S", S)
    db.register("_U", U)

    r_bar = db.execute(f"SELECT AVG(R_i) FROM (SELECT DISTINCT citer_work_idx, R_i FROM '{el}')").fetchone()[0]
    db.execute(f"""
        CREATE OR REPLACE TEMP TABLE _e AS
        SELECT DISTINCT citer_work_idx, citer_source_idx, cited_work_idx, cited_inst_idx,
               cited_inst_weight,
               edge_field_weight * (CASE WHEN R_i = 0 THEN 0.0 ELSE {r_bar} / R_i END) AS ew
        FROM '{el}'
        WHERE citer_source_idx IN (SELECT source_idx FROM _S)
          AND cited_inst_idx IN (SELECT institution_idx FROM _U)
    """)
    # row sums of C_SI and the per-work received influence g_j
    db.execute("""
        CREATE OR REPLACE TEMP TABLE _r AS
        SELECT citer_source_idx AS source_idx, SUM(ew * cited_inst_weight) AS R FROM _e GROUP BY 1
    """)
    db.execute("""
        CREATE OR REPLACE TEMP TABLE _g AS
        SELECT p.cited_work_idx AS work_idx, SUM(p.ew * s.pi / r.R) AS g
        FROM (SELECT DISTINCT citer_work_idx, citer_source_idx, cited_work_idx, ew FROM _e) p
        JOIN _S s ON s.source_idx = p.citer_source_idx
        JOIN _r r ON r.source_idx = p.citer_source_idx
        GROUP BY 1
    """)
    # works of the division: field weight f_j and byline institutions with weights
    db.execute(f"""
        CREATE OR REPLACE TEMP TABLE _w AS
        SELECT DISTINCT work_idx, institution_idx, field_weight AS f, inst_weight AS omega
        FROM '{fw}' WHERE subfield_idx = {int(code)}
    """)
    db.execute("CREATE OR REPLACE TEMP TABLE _f AS SELECT work_idx, any_value(f) AS f FROM _w GROUP BY 1")

    au = db.execute(f"""
        WITH byl AS (
            SELECT h.hep, w.work_idx, w.f, w.omega, COALESCE(g.g, 0) AS g
            FROM _w w JOIN _hep h USING (institution_idx) LEFT JOIN _g g USING (work_idx)
        ), sub AS (
            SELECT DISTINCT s.hep, s.work_idx, f.f, COALESCE(g.g, 0) AS g
            FROM _sub s JOIN _f f USING (work_idx) LEFT JOIN _g g USING (work_idx)
        ), b AS (
            SELECT hep, SUM(omega * g) AS num_frac, SUM(f * omega) AS a_frac,
                   SUM(g) AS num_full, SUM(f) AS a_full, COUNT(*) AS n_byline FROM byl GROUP BY 1
        ), s AS (
            SELECT hep, SUM(g) AS num_sub, SUM(f) AS a_sub, COUNT(*) AS n_sub FROM sub GROUP BY 1
        ), o AS (
            SELECT b.hep, COUNT(*) AS n_overlap FROM byl b JOIN sub s USING (hep, work_idx) GROUP BY 1
        )
        SELECT '{code}' AS code, COALESCE(b.hep, s.hep) AS hep,
               b.num_frac, b.a_frac, b.num_full, b.a_full, b.n_byline,
               s.num_sub, s.a_sub, s.n_sub, o.n_overlap
        FROM b FULL JOIN s USING (hep) LEFT JOIN o ON o.hep = COALESCE(b.hep, s.hep)
    """).fetchdf()
    au["A"] = A
    au["v_byline_frac"] = A * au.num_frac / au.a_frac
    au["v_byline_full"] = A * au.num_full / au.a_full
    au["v_sub_full"] = A * au.num_sub / au.a_sub
    # check: reconstructed byline v against the published v of retained Australian units
    pub = U.merge(db.execute("SELECT * FROM _hep").fetchdf(), on="institution_idx")[["hep", "v", "a_p"]]
    au = au.merge(pub.rename(columns={"v": "v_published", "a_p": "a_published"}), on="hep", how="left")
    for p in (sc_u, ic_u, el):
        Path(p).unlink(missing_ok=True)
    return au


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sub", default="era2018_journal_conf", help="emulation folder under WORKING")
    ap.add_argument("--divisions", default=",".join(f"{i:02d}" for i in range(1, 23)))
    args = ap.parse_args()
    paths = load_config()
    W = paths.working
    era = W / args.sub
    out_dir = era / "submitted"
    tmp = out_dir / ".tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    cr_path = str(W / "corpus_references_2000_2025.parquet")
    whitelist = str(paths.data / "md_journal_whitelist.parquet")

    db = duckdb.connect()
    db.execute(f"SET temp_directory = '{tmp}'")
    db.execute("SET memory_limit = '20GB'")
    db.execute("SET preserve_insertion_order = false")
    db.register("_hep", hep_institutions(paths.data))
    db.execute(f"""CREATE TEMP TABLE _sub AS SELECT DISTINCT hep, work_idx FROM '{SUBMITTED}'
                   WHERE work_idx IS NOT NULL""")

    parts = []
    for code in args.divisions.split(","):
        t0 = time.time()
        if not (era / "division" / f"rankings_div_{code}_{ERA_WINDOW}_baseline.parquet").exists():
            continue
        d = score_division(db, code, era / "candidacy", era / "division", tmp, cr_path, whitelist)
        chk = d.dropna(subset=["v_published"])
        err = (np.abs(chk.v_byline_frac / chk.v_published - 1)).max() if len(chk) else np.nan
        print(f"  {code}: {len(d)} HEPs, max |recon/published - 1| = {err:.2e}  [{time.time()-t0:.0f}s]",
              flush=True)
        parts.append(d)
    out = pd.concat(parts, ignore_index=True)
    out.to_parquet(out_dir / "era2018_submitted_units.parquet", index=False)
    print(f"→ {out_dir / 'era2018_submitted_units.parquet'}  ({len(out):,} rows)")


if __name__ == "__main__":
    main()
