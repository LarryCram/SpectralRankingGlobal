"""
era2018_analysis.py — ERA 2018 testbed statistics, tables and figure for the NewERA paper.

Joins the ERA 2018 emulation (pipeline/run_era2018.py, HEP report) to the official ERA 2018
ratings and the ERA 2018 Discipline Matrix, then writes every number quoted in the
Results section to the paper's generated/ folder in the Papers repo (Papers/new-era/generated/:
tables/ (LaTeX), figures/ (PDF) and era2018_numbers.json), recorded in its PROVENANCE.yaml.

Evaluation mode per FoR code comes from the ERA 2018 Discipline Matrix
(data/era2018_discipline_matrix.csv, parsed from the ARC PDF): citation analysis ("CA"),
peer review ("PR"), or mixed at the two-digit level ("MIX": 01 and 10, where the
four-digit groups use different modes).

The primary emulation uses the outlets ERA 2018 used (era2018_journal_conf: works in listed, non-MD
journals and in the conferences to which Australian institutions submitted papers); the journal list
alone (era2018_journal_only), the crosswalk (era2018) and list-plus-crosswalk (era2018_journal) runs, and
the primary's sentinel run, are summarised for comparison.

Usage:
    .venv/bin/python exports/new_era/era2018_analysis.py [--working DIR] [--outcomes DIR] [--era-subdir SUB]
"""

import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm, spearmanr

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from util import load_config  # noqa: E402
from exports.provenance import generated_dir, record  # noqa: E402

DEFAULT_OUTCOMES = Path("/home/lc/Dropbox/RESEARCH/ERA/data/ERA_OUTCOMES")
N_BOOT = 2000
RNG = np.random.default_rng(20181)

MODE_NAME = {"CA": "Citation", "PR": "Peer review", "MIX": "Mixed"}

# Evaluating committee (REC) per two-digit division, from the Discipline Matrix
# (division 10 is assessed jointly by BB, EE and MHS; EE is used here).
FOR_TO_REC = {
    "01": "MIC", "02": "PCE", "03": "PCE", "04": "PCE", "05": "EE", "06": "BB",
    "07": "BB", "08": "MIC", "09": "EE", "10": "EE", "11": "MHS", "12": "HCA",
    "13": "EHS", "14": "EC", "15": "EC", "16": "EHS", "17": "MHS", "18": "HCA",
    "19": "HCA", "20": "HCA", "21": "HCA", "22": "HCA",
}


# ─────────────────────────────────────────────────────────────────────────────
# Loading
# ─────────────────────────────────────────────────────────────────────────────
def load_matrix() -> pd.DataFrame:
    mx = pd.read_csv(ROOT / "data/era2018_discipline_matrix.csv", dtype=str)
    mx["mode"] = np.select([mx.citation == "-", mx.citation == "Yes"], ["PR", "CA"], "MIX")
    return mx


WINDOW = "2011_2016"   # output reference period of the round being analysed (set from --round)
ROUND_WINDOWS = {2012: "2005_2010", 2015: "2008_2013", 2018: "2011_2016"}


def load_outcomes(outcomes_dir: Path, round_: int = 2018) -> pd.DataFrame:
    frames = [pd.read_pickle(f) for f in sorted(glob.glob(str(outcomes_dir / "*.pkl")))]
    o = pd.concat(frames, ignore_index=True)
    code = o["FOR_code"].astype(str)
    o["code"] = np.where(code.str.len() <= 2, code.str.zfill(2), code.str.zfill(4))
    o = o[o[round_].astype(str).isin(list("12345"))].copy()
    o["era"] = o[round_].astype(int)
    return o.rename(columns={"short_name": "hep"})[["hep", "code", "era"]]


def load_emulation(working: Path, era_subdir: str = "era2018") -> pd.DataFrame:
    f = sorted((working / era_subdir / "hep_reports").glob("era20[0-9][0-9]*_au_hep_spectral_rankings.parquet"))[0]
    h = pd.read_parquet(f)
    return h.rename(columns={"hep_short_name": "hep", "for_code": "code"})[
        ["hep", "code", "for_level", "v", "a_p", "rank_v_global"]]


def load_diags(working: Path, era_subdir: str = "era2018", label: str = "baseline") -> dict:
    out = {}
    for lvl, prefix in (("division", "div"), ("group", "grp")):
        for f in (working / era_subdir / lvl).glob(f"rankings_{prefix}_*_{WINDOW}_{label}_diag.json"):
            d = json.loads(f.read_text())
            out[d["for_code"]] = d
    return out


def load_committee(data_dir: Path) -> dict:
    """Count REC members (chair included) per (REC, HEP) using HEP_concordances names."""
    rec = json.loads((data_dir / "era2018_rec_rosters.json").read_text())
    keys = pd.read_excel(data_dir / "HEP_concordances.xlsx", sheet_name="Keys")
    variants = pd.read_excel(data_dir / "HEP_concordances.xlsx", sheet_name="Variants")
    return rec, keys, variants


# ─────────────────────────────────────────────────────────────────────────────
# Statistics
# ─────────────────────────────────────────────────────────────────────────────
def spearman_ci(x, y, n_boot=N_BOOT):
    x, y = np.asarray(x), np.asarray(y)
    rho = spearmanr(x, y)[0]
    boots = []
    n = len(x)
    for _ in range(n_boot):
        i = RNG.integers(0, n, n)
        if np.unique(y[i]).size > 1:
            boots.append(spearmanr(x[i], y[i])[0])
    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
    return rho, lo, hi


def ols_cluster(df: pd.DataFrame, cols: list[str], fe: str, cluster: str) -> dict:
    """OLS of era on cols + fixed effects, cluster-robust (CR1) standard errors."""
    X = pd.concat([df[cols].astype(float),
                   pd.get_dummies(df[fe], dtype=float)], axis=1).to_numpy()
    y = df["era"].to_numpy(float)
    XtX_inv = np.linalg.pinv(X.T @ X)
    b = XtX_inv @ X.T @ y
    e = y - X @ b
    meat = np.zeros((X.shape[1], X.shape[1]))
    for idx in df.reset_index(drop=True).groupby(cluster).indices.values():
        s = X[idx].T @ e[idx]
        meat += np.outer(s, s)
    g, (n, k) = df[cluster].nunique(), X.shape
    V = (g / (g - 1)) * ((n - 1) / (n - k)) * XtX_inv @ meat @ XtX_inv
    se = np.sqrt(np.diag(V))
    return {c: {"b": float(b[i]), "se": float(se[i]),
                "p": float(2 * norm.sf(abs(b[i] / se[i])))} for i, c in enumerate(cols)} | {
        "n": int(n), "clusters": int(g)}


# ─────────────────────────────────────────────────────────────────────────────
# LaTeX helpers
# ─────────────────────────────────────────────────────────────────────────────
def f2(x):
    return "--" if pd.isna(x) else f"{x:.2f}"


def pct(g) -> str:
    return "--" if len(g) == 0 else f"{100 * (g.v >= 1).mean():.0f}"


def title_case(s: str) -> str:
    return s.replace("&", r"\&")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--working", type=Path, default=None,
                    help="WORKING dir holding era2018/ (default: config.yaml WORKING)")
    ap.add_argument("--outcomes", type=Path, default=DEFAULT_OUTCOMES)
    ap.add_argument("--compare-working", type=Path, default=None,
                    help="second WORKING dir (another OpenAlex snapshot) for a stability check")
    ap.add_argument("--round", type=int, choices=sorted(ROUND_WINDOWS), default=2018,
                    help="ERA round: ratings and output window (2012: 2005-10, 2015: 2008-13, 2018: 2011-16)")
    ap.add_argument("--era-subdir", default=None,
                    help="primary emulation folder under WORKING: era2018_journal_conf (ERA 2018 Journal "
                         "List plus the conference list emulated from ERA-submitted papers; default), "
                         "era2018_journal_only (journal list alone), era2018_journal (list + crosswalk "
                         "fallback) or era2018 (crosswalk). Its sentinel run is <subdir>_sentinel.")
    ap.add_argument("--out-dir", type=Path, default=None,
                    help="write tables/, figures/ and era2018_numbers.json here (default: Papers/new-era/generated)")
    ap.add_argument("--variants", default=None,
                    help="other emulation folders under WORKING summarised for comparison (if present); "
                         "default: the primary's sentinel run and the other assignment methods")
    ap.add_argument("--example-division", default="08", help="division shown with its groups")
    ap.add_argument("--grid-divisions", default="06,07,11,14,20,19", help="divisions in the panel grid")
    ap.add_argument("--no-figures", action="store_true")
    args = ap.parse_args()

    global WINDOW
    WINDOW = ROUND_WINDOWS[args.round]
    era = f"era{args.round}"
    args.era_subdir = args.era_subdir or f"{era}_journal_conf"
    paths = load_config()
    working = args.working or paths.working
    # each round writes to its own folder; 2018 is the paper's own
    gen = generated_dir("new-era")
    out_root = args.out_dir or (gen if args.round == 2018 else gen / "rounds" / era)
    tables, figures = out_root / "tables", out_root / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    tables.mkdir(exist_ok=True)
    figures.mkdir(exist_ok=True)

    mx = load_matrix()
    mode = dict(zip(mx.code, mx["mode"]))
    titles = dict(zip(mx.code, mx.title))
    o = load_outcomes(args.outcomes, args.round)
    h = load_emulation(working, args.era_subdir)
    diags = load_diags(working, args.era_subdir)

    m = o.merge(h, on=["hep", "code"], how="left")
    m["mode"] = m.code.map(mode)
    m["level"] = np.where(m.code.str.len() == 2, "division", "group")
    m["log_v"] = np.log10(m.v)
    ev = m.dropna(subset=["v"]).copy()

    keys = pd.read_excel(paths.data / "HEP_concordances.xlsx", sheet_name="Keys")
    go8 = set(keys.loc[keys["Group"].astype(str).str.upper().eq("GO8"), "HEP"])
    ev["is_go8"] = ev.hep.isin(go8).astype(int)

    num = {"working": str(working), "n_rated": {}, "n_matched": {}}
    for lvl in ("division", "group"):
        num["n_rated"][lvl] = int((m.level == lvl).sum())
        num["n_matched"][lvl] = int(((m.level == lvl) & m.v.notna()).sum())
    num["n_hep_rated"] = int(o.hep.nunique())
    d2 = m[m.level == "division"]
    num["division_rating_dist"] = {
        "matched": {int(k): int(v) for k, v in d2[d2.v.notna()].era.value_counts().sort_index().items()},
        "unmatched": {int(k): int(v) for k, v in d2[d2.v.isna()].era.value_counts().sort_index().items()},
        "mean_matched": float(d2[d2.v.notna()].era.mean()),
        "mean_unmatched": float(d2[d2.v.isna()].era.mean()),
    }
    num["coverage_by_level_mode"] = {
        f"{lvl}|{md}": [int(((m.level == lvl) & (m["mode"] == md) & m.v.notna()).sum()),
                        int(((m.level == lvl) & (m["mode"] == md)).sum())]
        for lvl in ("division", "group") for md in ("CA", "PR", "MIX")}
    num["n_go8"] = len(go8)

    # ── Table: division-level agreement ─────────────────────────────────────
    div = ev[ev.level == "division"]
    rows, recs = [], []
    for code in sorted(m.loc[m.level == "division", "code"].unique()):
        g = div[div.code == code]
        n_rated = int(((m.code == code)).sum())
        d = diags.get(code, {})
        rho = lo = hi = np.nan
        if len(g) >= 5 and g.era.nunique() > 1:
            rho, lo, hi = spearman_ci(g.v, g.era)
        recs.append(dict(code=code, title=titles[code], mode=mode[code], n_rated=n_rated,
                         n_matched=len(g), n_s=d.get("n_s_ranked"), n_i=d.get("n_u_ranked"),
                         gap=d.get("spectral_gap"), rho=rho, lo=lo, hi=hi,
                         share_ge1=float((g.v >= 1).mean()) if len(g) else np.nan))
        ci = "" if pd.isna(rho) else f"[{lo:.2f}, {hi:.2f}]"
        rows.append(f"{code} & {title_case(titles[code])} & {MODE_NAME[mode[code]]} & "
                    f"{n_rated} & {len(g)} & {d.get('n_s_ranked', 0):,} & {d.get('n_u_ranked', 0):,} & "
                    f"{f2(d.get('spectral_gap'))} & {pct(g)} & {f2(rho)} & {ci} \\\\")
    pd.DataFrame(recs).to_csv(tables / "era2018_division_agreement.csv", index=False)
    num["division"] = recs

    (tables / "tab_era2018_divisions.tex").write_text(r"""\begin{table*}[!t]
\centering
\scriptsize
\caption{ERA 2018 testbed by two-digit FoR 2008 division. Mode is the ERA 2018 evaluation method
from the Discipline Matrix (mixed: four-digit groups within the division use different methods).
Rated: units of evaluation (UoEs) rated 1--5 in ERA 2018. Matched: rated UoEs whose institution
is retained in the emulated division. $N_S$, $N_I$: sources and institutions (worldwide) in the
retained network. Gap: spectral gap $1-|\lambda_2|$. $v \ge 1$: percentage of matched UoEs at or
above the world mean. $r_s$: Spearman correlation between $v$ and the ERA rating over matched
UoEs, with bootstrap 95\% interval.}
\label{tab:era_divisions}
\resizebox{\textwidth}{!}{%
\begin{tabular}{llllrrrrrrl}
\toprule
FoR & Division & Mode & Rated & Matched & $N_S$ & $N_I$ & Gap & $v \ge 1$ (\%) & $r_s$ & 95\% CI \\
\midrule
""" + "\n".join(rows) + r"""
\bottomrule
\end{tabular}}
\end{table*}
""")

    # ── Pooled agreement by level x mode ────────────────────────────────────
    pooled = []
    for lvl in ("division", "group"):
        for md in ("CA", "PR", "MIX"):
            g = ev[(ev.level == lvl) & (ev["mode"] == md)]
            if len(g) < 5:
                continue
            # within-code ranks remove between-discipline differences in rating level
            rv = g.groupby("code").v.rank(pct=True)
            re_ = g.groupby("code").era.rank(pct=True)
            rho_w = spearmanr(rv, re_)[0]
            pooled.append(dict(level=lvl, mode=md, n=len(g), codes=int(g.code.nunique()),
                               rho_within=float(rho_w),
                               rated=int(((m.level == lvl) & (m["mode"] == md)).sum())))
    num["pooled"] = pooled

    # ── World mean under three normalisations (divisions) ───────────────────
    # v is scaled so its output-weighted mean over sources and institutions together (J+I) is 1.
    # Rescaling so the mean over sources alone (J) or institutions alone (I) is 1 changes the level,
    # not the order, of institutions within a division.
    norm = {}
    for f in sorted((working / args.era_subdir / "division").glob(f"rankings_div_*_{WINDOW}_baseline.parquet")):
        r = pd.read_parquet(f, columns=["unit_type", "v", "a_p"])
        mean_of = lambda t: float((r[r.unit_type == t].v * r[r.unit_type == t].a_p).sum()
                                  / r[r.unit_type == t].a_p.sum())
        norm[f.stem.split("_")[2]] = {"J": mean_of("S"), "I": mean_of("U")}
    num["world_mean_by_normalisation"] = norm
    num["share_ge1_by_normalisation"] = {
        md: {"J+I": float((g.v >= 1).mean()),
             "J": float((g.v / g.code.map(lambda c: norm[c]["J"]) >= 1).mean()),
             "I": float((g.v / g.code.map(lambda c: norm[c]["I"]) >= 1).mean()), "n": len(g)}
        for md, g in div.groupby("mode")}

    # ── Rating distribution by v band (divisions) ───────────────────────────
    div_bands = div.assign(band=np.where(div.v >= 1, "v>=1", "v<1"))
    xt = pd.crosstab([div_bands["mode"], div_bands.band], div_bands.era)
    num["rating_by_band"] = {f"{k[0]}|{k[1]}": {int(c): int(xt.loc[k, c]) for c in xt.columns}
                             for k in xt.index}
    num["share_rated_ge4"] = {f"{k[0]}|{k[1]}": float((xt.loc[k, [c for c in xt.columns if c >= 4]].sum())
                                                       / xt.loc[k].sum()) for k in xt.index}

    # ── Institutional prestige premium (divisions) ──────────────────────────
    reg = {}
    rec, _, _ = load_committee(paths.data)
    has_rec = committee_flags(rec, keys)
    div = div.assign(is_go8=div.hep.isin(go8).astype(int), log_a=np.log10(div.a_p),
                     has_rec=[int((FOR_TO_REC[c], hp) in has_rec) for c, hp in zip(div.code, div.hep)])
    for md, g in (("ALL", div), ("CA", div[div["mode"] == "CA"]), ("PR", div[div["mode"] == "PR"])):
        g = g.reset_index(drop=True)
        reg[md] = {
            "v_only": ols_cluster(g, ["log_v"], "code", "hep"),
            "go8": ols_cluster(g, ["log_v", "is_go8"], "code", "hep"),
            "rec": ols_cluster(g, ["log_v", "has_rec"], "code", "hep"),
            "go8_rec": ols_cluster(g, ["log_v", "is_go8", "has_rec"], "code", "hep"),
            # size: log10 of the UoE's emulated output (a_p)
            "size": ols_cluster(g, ["log_v", "log_a"], "code", "hep"),
            "go8_size": ols_cluster(g, ["log_v", "log_a", "is_go8"], "code", "hep"),
        }
    num["regression"] = reg
    num["share_has_rec"] = float(div.has_rec.mean())

    # Sensitivity: drop divisions whose network is too sparse to rank
    # (spectral gap < 0.1 or fewer than ten matched UoEs).
    sparse = sorted(c for c, r in ((r["code"], r) for r in recs)
                    if (r["gap"] or 0) < 0.1 or r["n_matched"] < 10)
    num["sparse_divisions"] = sparse
    dense = div[~div.code.isin(sparse)]
    num["regression_dense"] = {
        md: ols_cluster(g.reset_index(drop=True), ["log_v", "is_go8", "has_rec"], "code", "hep")
        for md, g in (("ALL", dense), ("CA", dense[dense["mode"] == "CA"]),
                      ("PR", dense[dense["mode"] == "PR"]))}
    num["pooled_dense_PR"] = float(spearmanr(
        dense[dense["mode"] == "PR"].groupby("code").v.rank(pct=True),
        dense[dense["mode"] == "PR"].groupby("code").era.rank(pct=True))[0])

    rrows = []
    for md in ("CA", "PR"):
        r1, r2 = reg[md]["go8"], reg[md]["go8_rec"]
        rrows.append(
            f"{MODE_NAME[md]} & {r1['n']} & {r1['log_v']['b']:.2f} ({r1['log_v']['se']:.2f}) & "
            f"{r1['is_go8']['b']:.2f} ({r1['is_go8']['se']:.2f}) & "
            f"{r2['has_rec']['b']:.2f} ({r2['has_rec']['se']:.2f}) \\\\")
    (tables / "tab_era2018_premium.tex").write_text(r"""\begin{table}[htbp]
\centering
\small
\caption{Linear models of the ERA 2018 rating of two-digit UoEs on $\log_{10} v$, with division
fixed effects. Standard errors (in parentheses) are clustered by institution. Go8: membership of
the Group of Eight. REC: the institution had a member on the Research Evaluation Committee that
rated the division (coefficient from the model that also includes Go8).}
\label{tab:era_premium}
\begin{tabular}{lrrrr}
\toprule
Mode & UoEs & $\log_{10} v$ & Go8 & REC member \\
\midrule
""" + "\n".join(rrows) + r"""
\bottomrule
\end{tabular}
\end{table}
""")

    if args.compare_working:
        # same assignment method in both snapshots; fall back to the crosswalk if the other
        # snapshot has no run of the primary method
        csub = args.era_subdir if (args.compare_working / args.era_subdir / "hep_reports").exists() else "era2018"
        other = load_emulation(args.compare_working, csub)
        mine = h if csub == args.era_subdir else load_emulation(working, csub)
        num["snapshot_comparison"] = {"compare_working": str(args.compare_working), "method": csub}
        for lvl in ("division", "group"):
            x = mine[mine.for_level == lvl].merge(other[other.for_level == lvl], on=["hep", "code"])
            num["snapshot_comparison"][lvl] = {
                "n": len(x),
                "rs": float(spearmanr(x.v_x, x.v_y)[0]),
                "rs_within": float(spearmanr(x.groupby("code").v_x.rank(pct=True),
                                             x.groupby("code").v_y.rank(pct=True))[0])}
    else:
        # The other snapshot's working folder may be gone (Jul26's was deleted after the paper
        # quoted its comparison): keep the comparison from the last run that had it, marked as such.
        prev = out_root / f"{era}_numbers.json"
        old = json.loads(prev.read_text()).get("snapshot_comparison") if prev.exists() else None
        if old:
            num["snapshot_comparison"] = {**old, "carried_over": True}

    make_figure(div, figures / "fig_era2018_v_by_rating.pdf")

    # ── Units rebuilt from ERA-submitted works (analysis/era2018_submitted_units.py) ──
    sub_pq = working / args.era_subdir / "submitted" / "era2018_submitted_units.parquet"
    if args.round == 2018 and sub_pq.exists():
        num["submitted"] = submitted_summary(pd.read_parquet(sub_pq), o, mode, go8)

    # ── Comparisons: sentinel (epsilon = 1) and the other work → FoR assignment methods ──
    sent_sub = f"{args.era_subdir}_sentinel"
    variants = (args.variants.split(",") if args.variants is not None else
                [sent_sub] + [v for v in (f"{era}_journal_conf", f"{era}_journal_only", f"{era}_journal", era)
                              if v != args.era_subdir])
    num["primary"] = args.era_subdir
    num["variants"] = {"baseline": variant_summary(o, mode, h, go8)}
    for sub in filter(None, variants):
        if (working / sub / "hep_reports").exists():
            num["variants"][sub] = variant_summary(o, mode, load_emulation(working, sub), go8)
    if (working / sent_sub / "hep_reports").exists():
        num["sentinel_shift"] = sentinel_shift(working, args.era_subdir, h, load_emulation(working, sent_sub), div)
    num["reachable_groups"] = {sub: sum(len(c) == 4 for c in load_diags(working, sub))
                               for sub in (era, f"{era}_journal", f"{era}_journal_only", f"{era}_journal_conf")
                               if (working / sub).exists()}

    if not args.no_figures:
        import era2018_figures as F
        F.WINDOW = WINDOW
        ctx = F.Ctx(working, paths.data, o, titles, sub=args.era_subdir)
        F.facet_figure(ctx, args.example_division, figures / f"fig_era2018_facet_{args.example_division}.pdf")
        F.division_grid(ctx, args.grid_divisions.split(","), figures / "fig_era2018_divisions.pdf")
        supp = out_root / "supplementary"
        supp.mkdir(exist_ok=True)
        F.supplementary_pdf(ctx, supp / "era2018_division_facets.pdf", [f"{i:02d}" for i in range(1, 23)])

    (out_root / f"{era}_numbers.json").write_text(json.dumps(num, indent=1, default=float))
    if args.out_dir is None:
        record("new-era", {"working": working, "outcomes": args.outcomes, "era_subdir": args.era_subdir,
                            "discipline_matrix": ROOT / "data/era2018_discipline_matrix.csv"})
    print(json.dumps({k: num[k] for k in ("n_rated", "n_matched", "pooled", "share_rated_ge4")},
                     indent=1))
    for md in ("ALL", "CA", "PR"):
        for k, r in reg[md].items():
            print(md, k, {c: (round(v["b"], 3), round(v["se"], 3), f"{v['p']:.3g}")
                          for c, v in r.items() if isinstance(v, dict)})


def submitted_summary(d: pd.DataFrame, o: pd.DataFrame, mode: dict, go8: set) -> dict:
    """Agreement, calibration and the Go8/size models for units scored on their ERA-submitted works.

    v_published / v_byline_frac: all byline works, author-fractional (the emulation);
    v_byline_full: all byline works counted once; v_sub_full: submitted works counted once.
    'same' = the units matched in the emulation; 'eligible' = rated units whose submitted works
    in the division total at least 50 (field-weighted), the submission-based analogue of the threshold."""
    m = o[o.code.str.len() == 2].merge(d, on=["hep", "code"], how="left")
    m["mode"] = m.code.map(mode)
    m["is_go8"] = m.hep.isin(go8).astype(int)
    out = {"share_byline_submitted": float(m.n_overlap.sum() / m.n_byline.sum()),
           "share_submitted_not_byline": float(1 - m.n_overlap.sum() / m.n_sub.sum()),
           "same": {}, "eligible": {}}
    same = m[m.v_published.notna()]
    elig = m[m.a_sub >= 50]
    for lab, g, cols in (("same", same, [("v_published", "a_frac"), ("v_byline_full", "a_full"),
                                         ("v_sub_full", "a_sub")]),
                         ("eligible", elig, [("v_sub_full", "a_sub")])):
        for col, acol in cols:
            out[lab][col] = {}
            for md in ("CA", "PR", "MIX"):
                x = g[(g["mode"] == md) & np.isfinite(g[col]) & (g[col] > 0)].copy().reset_index(drop=True)
                if len(x) < 10:
                    continue
                x["log_v"], x["log_a"] = np.log10(x[col]), np.log10(x[acol])
                r = dict(n=len(x), rho_within=pooled_within(x, col), share_ge1=float((x[col] >= 1).mean()),
                         median_log_v=float(x.log_v.median()))
                if md != "MIX":
                    r["go8"] = ols_cluster(x, ["log_v", "is_go8"], "code", "hep")
                    r["go8_size"] = ols_cluster(x, ["log_v", "log_a", "is_go8"], "code", "hep")
                out[lab][col][md] = r
    s = same[np.isfinite(same.v_sub_full) & (same.v_sub_full > 0)]
    out["median_dlog_sub_vs_published"] = float(np.log10(s.v_sub_full / s.v_published).median())
    out["median_dlog_full_vs_frac"] = float(np.log10(same.v_byline_full / same.v_published).median())
    out["n_eligible"] = int(len(elig))
    out["n_eligible_by_mode"] = {k: int(v) for k, v in elig["mode"].value_counts().items()}
    return out


def pooled_within(g: pd.DataFrame, col: str = "v") -> float:
    """Spearman correlation of within-code percentile ranks of `col` and the ERA rating."""
    return float(spearmanr(g.groupby("code")[col].rank(pct=True), g.groupby("code").era.rank(pct=True))[0])


def variant_summary(o: pd.DataFrame, mode: dict, h: pd.DataFrame, go8: set) -> dict:
    """Coverage, pooled agreement and the Go8 model for one emulation variant."""
    m = o.merge(h, on=["hep", "code"], how="left")
    m["mode"] = m.code.map(mode)
    m["level"] = np.where(m.code.str.len() == 2, "division", "group")
    ev = m.dropna(subset=["v"]).assign(log_v=lambda d: np.log10(d.v), is_go8=lambda d: d.hep.isin(go8).astype(int))
    out = {"n_matched": {lvl: int((ev.level == lvl).sum()) for lvl in ("division", "group")}, "pooled": [],
           "division_rho": {}, "regression_go8": {}}
    for lvl in ("division", "group"):
        for md in ("CA", "PR", "MIX"):
            g = ev[(ev.level == lvl) & (ev["mode"] == md)]
            if len(g) >= 5:
                out["pooled"].append(dict(level=lvl, mode=md, n=len(g), rho_within=pooled_within(g)))
    div = ev[ev.level == "division"]
    for code, g in div.groupby("code"):
        if len(g) >= 5 and g.era.nunique() > 1:
            out["division_rho"][code] = dict(n=len(g), rho=float(spearmanr(g.v, g.era)[0]))
    for md in ("CA", "PR"):
        out["regression_go8"][md] = ols_cluster(div[div["mode"] == md].reset_index(drop=True),
                                                ["log_v", "is_go8"], "code", "hep")
    return out


def sentinel_shift(working: Path, sub: str, h: pd.DataFrame, hs: pd.DataFrame, ev_div: pd.DataFrame) -> dict:
    """How v changes with the sentinel: world-wide rank agreement and the Australian shift."""
    out = {"world_rs": {}}
    for f in sorted((working / sub / "division").glob(f"rankings_div_*_{WINDOW}_baseline.parquet")):
        code = f.stem.split("_")[2]
        fs = working / f"{sub}_sentinel" / "division" / f"rankings_div_{code}_{WINDOW}_sentinel.parquet"
        if not fs.exists():
            continue
        b = pd.read_parquet(f, columns=["unit_idx", "unit_type", "v"])
        sv = pd.read_parquet(fs, columns=["unit_idx", "unit_type", "v"])
        x = b[b.unit_type == "U"].merge(sv[sv.unit_type == "U"], on="unit_idx")
        out["world_rs"][code] = dict(n=len(x), rs=float(spearmanr(x.v_x, x.v_y)[0]),
                                     n_base=int((b.unit_type == "U").sum()), n_sent=int((sv.unit_type == "U").sum()))
    rs = np.array([r["rs"] for r in out["world_rs"].values()])
    out["world_rs_median"], out["world_rs_min"] = float(np.median(rs)), float(rs.min())
    x = h[h.for_level == "division"].merge(hs[hs.for_level == "division"], on=["hep", "code"], suffixes=("", "_s"))
    d = np.log10(x.v_s / x.v)
    out["au_division"] = dict(n=len(x), median_dlog=float(d.median()), q25=float(d.quantile(0.25)),
                              q75=float(d.quantile(0.75)), share_up=float((d > 0).mean()),
                              share_ge1_base=float((x.v >= 1).mean()), share_ge1_sent=float((x.v_s >= 1).mean()))
    by_code = x.assign(d=d).groupby("code").d.median()
    out["au_division_median_by_code"] = {k: float(v) for k, v in by_code.items()}
    e = ev_div.merge(hs[hs.for_level == "division"][["hep", "code", "v"]].rename(columns={"v": "v_s"}),
                     on=["hep", "code"])
    out["matched_ge1"] = {md: dict(base=float((g.v >= 1).mean()), sent=float((g.v_s >= 1).mean()), n=len(g))
                          for md, g in e.groupby("mode")}
    return out


def committee_flags(rec: dict, keys: pd.DataFrame) -> set:
    """(REC, HEP) pairs where the HEP had at least one member (chair included)."""
    names = {str(o).lower().replace("the ", "").strip(): h for o, h in zip(keys.Organisation, keys.HEP)}
    alias = {"university of technology, sydney": "UTS", "university of new south wales": "NSW"}
    out = set()
    for code, r in rec.items():
        for p in [r["chair"]] + r["members"]:
            a = p["affiliation"].lower().replace("the ", "").strip()
            hep = alias.get(a) or names.get(a)
            if hep:
                out.add((code, hep))
    return out


def make_figure(div: pd.DataFrame, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.2), sharey=True)
    for ax, md in zip(axes, ("CA", "PR")):
        g = div[div["mode"] == md]
        for r in range(1, 6):
            y = g.loc[g.era == r, "log_v"]
            if y.empty:
                continue
            x = r + RNG.uniform(-0.18, 0.18, len(y))
            ax.scatter(x, y, s=9, color="#4a6fa5", alpha=0.55, linewidths=0)
            ax.hlines(y.median(), r - 0.3, r + 0.3, color="#1b1b1b", lw=1.6)
        ax.axhline(0, color="#999999", lw=0.8, ls="--")
        ax.set_xticks(range(1, 6))
        ax.set_xlabel("ERA 2018 rating")
        ax.set_title(f"{MODE_NAME[md]} disciplines (n = {len(g)})", fontsize=9)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel(r"$\log_{10} v$")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


if __name__ == "__main__":
    main()
