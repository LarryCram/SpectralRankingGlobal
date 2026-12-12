"""
era_rounds.py — spectral ranking against ERA 2012, 2015 and 2018 ratings, within and across rounds.

Each round is emulated separately (pipeline/run_era2018.py --round R --method journal_conf, output
WORKING/eraR_journal_conf/), all with the ERA 2018 Journal List and the conference list emulated from
ERA 2018 submissions; FoR 2008 was used in all three rounds. Two-digit units only. Evaluation mode is
taken from the ERA 2018 Discipline Matrix for every round.

  within   pooled within-division r_s of v_R and rating_R (as in era2018_analysis.py)
  across   on the units matched in round t and rated in rounds t and t':
             v_t vs rating_t'      (does last round's spectral ranking anticipate this round's rating?)
             rating_t vs rating_t' (how stable are the ratings themselves?)
             v_t vs v_t'           (how stable is the spectral ranking?)

Writes rounds/era_rounds_numbers.json and rounds/tab_era_rounds.tex in Papers/new-era/generated/.
Usage: .venv/bin/python exports/new_era/era_rounds.py
"""

import json
import sys
from itertools import permutations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent))
import era2018_analysis as ea  # noqa: E402
from util import load_config  # noqa: E402
from exports.provenance import generated_dir, record  # noqa: E402

ROUNDS = (2012, 2015, 2018)


def pooled(g: pd.DataFrame, x: str, y: str) -> float:
    return float(spearmanr(g.groupby("code")[x].rank(pct=True), g.groupby("code")[y].rank(pct=True))[0])


def main():
    paths = load_config()
    W = paths.working
    mode = dict(zip(*ea.load_matrix()[["code", "mode"]].T.values))
    rat = {r: ea.load_outcomes(ea.DEFAULT_OUTCOMES, r).rename(columns={"era": f"r{r}"}) for r in ROUNDS}
    v = {}
    for r in ROUNDS:
        f = W / f"era{r}_journal_conf" / "hep_reports" / f"era{r}_au_hep_spectral_rankings.parquet"
        h = pd.read_parquet(f).rename(columns={"hep_short_name": "hep", "for_code": "code"})
        v[r] = h[h.for_level == "division"][["hep", "code", "v"]].rename(columns={"v": f"v{r}"})
    keys = pd.MultiIndex.from_frame(pd.concat([d[["hep", "code"]] for d in list(rat.values()) + list(v.values())])
                                    .drop_duplicates())
    u = pd.DataFrame(index=keys).reset_index()
    for r in ROUNDS:
        u = u.merge(rat[r], on=["hep", "code"], how="left").merge(v[r], on=["hep", "code"], how="left")
    u = u[u.code.str.len() == 2].copy()
    u["mode"] = u.code.map(mode)

    num = {"within": {}, "across": {}}
    for r in ROUNDS:
        num["within"][r] = {}
        for md in ("CA", "PR"):
            g = u[(u["mode"] == md)].dropna(subset=[f"v{r}", f"r{r}"])
            num["within"][r][md] = dict(n=len(g), n_rated=int(u[(u["mode"] == md)][f"r{r}"].notna().sum()),
                                        rs=pooled(g, f"v{r}", f"r{r}"))
    for t, t2 in permutations(ROUNDS, 2):
        if t2 < t:
            continue
        num["across"][f"{t}->{t2}"] = {}
        for md in ("CA", "PR"):
            g = u[(u["mode"] == md)].dropna(subset=[f"v{t}", f"r{t}", f"r{t2}"])
            gv = g.dropna(subset=[f"v{t2}"])
            num["across"][f"{t}->{t2}"][md] = dict(
                n=len(g), v_t__rating_t2=pooled(g, f"v{t}", f"r{t2}"),
                rating_t__rating_t2=pooled(g, f"r{t}", f"r{t2}"),
                v_t__rating_t=pooled(g, f"v{t}", f"r{t}"),
                n_v_both=len(gv), v_t__v_t2=pooled(gv, f"v{t}", f"v{t2}"))
    out = generated_dir("new-era") / "rounds"
    out.mkdir(exist_ok=True)
    (out / "era_rounds_numbers.json").write_text(json.dumps(num, indent=1))

    rows = []
    for r in ROUNDS:
        w = num["within"][r]
        rows.append(f"ERA {r} & {ea.ROUND_WINDOWS[r].replace('_', '--')} & {w['CA']['n']} / {w['CA']['n_rated']} & "
                    f"{w['CA']['rs']:.2f} & {w['PR']['n']} / {w['PR']['n_rated']} & {w['PR']['rs']:.2f} \\\\")
    rows2 = []
    for k, a in num["across"].items():
        t, t2 = k.split("->")
        rows2.append(f"{t} $\\to$ {t2} & " + " & ".join(
            f"{a[md]['n']} & {a[md]['v_t__rating_t2']:.2f} & {a[md]['rating_t__rating_t2']:.2f} & {a[md]['v_t__v_t2']:.2f}"
            for md in ("CA", "PR")) + " \\\\")
    (out / "tab_era_rounds.tex").write_text(r"""\begin{table*}[!t]
\centering
\small
\caption{Spectral influence and ERA ratings in three rounds (two-digit UoEs; works assigned through the
ERA 2018 journal and conference lists in every round). Top: pooled within-division $r_s$ between $v$ and
the rating of the same round, with matched and rated UoEs. Bottom: for UoEs matched in the earlier round
and rated in both, pooled within-division $r_s$ between the earlier $v$ and the later rating, between the
two ratings, and between the two values of $v$ (UoEs matched in both rounds).}
\label{tab:era_rounds}
\begin{tabular}{llrrrr}
\toprule
& Outputs & \multicolumn{2}{c}{Citation} & \multicolumn{2}{c}{Peer review} \\
Round & published & Matched / rated & $r_s$ & Matched / rated & $r_s$ \\
\midrule
""" + "\n".join(rows) + r"""
\bottomrule
\end{tabular}

\medskip
\begin{tabular}{lrrrrrrrr}
\toprule
& \multicolumn{4}{c}{Citation} & \multicolumn{4}{c}{Peer review} \\
Rounds & UoEs & $v_t$, rating$_{t'}$ & rating$_t$, rating$_{t'}$ & $v_t$, $v_{t'}$ &
UoEs & $v_t$, rating$_{t'}$ & rating$_t$, rating$_{t'}$ & $v_t$, $v_{t'}$ \\
\midrule
""" + "\n".join(rows2) + r"""
\bottomrule
\end{tabular}
\end{table*}
""")
    record("new-era", {"working": W, "outcomes": ea.DEFAULT_OUTCOMES})
    print(json.dumps(num, indent=1))


if __name__ == "__main__":
    main()
