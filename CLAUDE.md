# CLAUDE.md — SpectralRankingGlobal

Current-state operating reference only. For stable design/schema/mechanics material
(folder structure, data schemas, parameter semantics, field mappings, spectral gap
tables) see `REFERENCE.md`. For dated incidents, recodes, and bug-fix history see
`CHANGELOG.md`.

## Project root
`/home/lc/Projects/SpectralRankingGlobal` (the old `~/Projects_Antigravity/SpectralRankingGlobal` clone is retired — do not read, run or build there)

## Purpose
Generalised spectral ranking of sources and institutions across all fields.
Rankings are always over sources {S} and institutions {I}. See `REFERENCE.md` for
set types, run parameters, and full design details; `NEW_PROJECT_DESIGN.md` for the
rationale.

## Python environment
Always use `.venv/bin/python` and `.venv/bin/pip`. Never invoke bare `python` or `pip`.
The venv is on Python 3.14 (rebuilt 2026-12-02 after the system dropped 3.13). If the system
Python changes again: `/usr/bin/python3.X -m venv --clear .venv && .venv/bin/pip install -r requirements.txt`.
`requirements.txt` pulls `research-classification` from GitHub; git rewrites GitHub https URLs to
SSH globally, so the install needs the GitHub SSH key.

## Testing
`.venv/bin/pytest` (521 tests).

## Machine-specific config
`config.yaml` (gitignored) — keys: `PROJECT_ROOT`, `SNAPSHOT`, `XPAC`, and optionally `WORKING`/`OPENALEX`.
`SNAPSHOT` (since 2026-11-28 **oct26**) names the OpenAlex snapshot the outputs come from: `WORKING` defaults to
`~/working/SpectralRankingGlobal/<SNAPSHOT>` and `OPENALEX` to `~/data/openalex/<SNAPSHOT>/parquet_converted`
(`~/working` is a symlink to `/media/m-drive/projects_working`; `~/data/openalex/<snapshot>` are symlinks to
wherever each snapshot is kept; layout set up 2026-12-12). Oct26 keeps partitioned OpenAlex tables under
`compact/`; use `util.oa_glob(openalex, table)` rather than building `{openalex}/{table}` paths.
jul26 WORKING (`~/working/SpectralRankingGlobal/jul26`, the ERA 2018 run only) is kept read-only for snapshot comparisons (`compare_*` scripts).
Read via `util.load_config()` → `Paths`. Never inline yaml loading.

## Pipeline status — window 2020_2024
All stages ✅ complete and verified fresh on **Oct26** as of 2026-11-28 (full rebuild in rerun
order, ~3 h — see CHANGELOG.md). Run `.venv/bin/python pipeline/pipeline_status.py` for a live
freshness report — 421/421 guarded outputs fresh at last check (only the deliberately kept
`flat_works_2000_2025_noconf.parquet`, the pre-conference-paper corpus, is unmanaged).
On this machine (after the 2026-12-02 sync and guard restamp): 384 fresh, 26 stale — the stale ones
are AREA5 bloc/sensitivity rankings whose `el_{1..5}_*` edge lists were not on the SSD; not needed
for now, and a stage run would rebuild them. See `REFERENCE.md`'s "Pipeline guard
system" section for how staleness is now caught automatically instead of silently.

- ✅ Stage 1a/1b: `build_flat_works.py` — flat_works/corpus_references, recoded schema
  (title, cited_by_count, authors_count, institutions_distinct_count carried verbatim;
  title dedup + authors_count<=29 filter; work_types broadened to 9 types including conference-paper)
- ✅ Stage 2: `build_field_candidacy.py` — all 6 candidacy parquets
- ✅ Stage 3+4: `run_field_bloc.py` — 26 OA fields, baseline + all 4 blocs
  (OECDG20, OECDG20CIA, CIAA, BASELINECIA)
- ✅ Stage 3+4 (areas): `run_area_bloc.py` — 5 AREA5 broad areas (`util/areas.py`), baseline +
  4 blocs; replaced the CWTS Leiden groups and `run_area5.py` on 2026-11-28. Built on Oct26;
  jul26's `rankings_{1..5}` are still the old Leiden runs.
- ✅ Sensitivity suite: `run_area_sensitivity.py` — 5 variants × 5 AREA5 areas
- ✅ Stage 4c: `build_work_v.py` — work_v_2020_2024_baseline.parquet
- ✅ Stage E1–E3: HCW detection, TF-IDF, NMF — all 26 fields. NMF topic names (the
  26-field AI merge+name pass) will need reapplying after any future from-scratch
  rebuild, since `enclave_nmf_*.parquet` regenerates without them.
- ✅ Stage E4: `network_enclave.py` — enclave network MD reports (26 fields)
- ✅ Stage E5: `researcher_enclaves.py` — 26 researcher MD reports (OA authors schema
  bug fixed this session — see CHANGELOG.md)
- ✅ `enclaves/plot_hca_hcr.py` — 6 PDFs (combined + 5 AREA5 areas), HCR-overlay included
- ✅ FOR2020 classification: `pipeline/run_for_division.py` (FOR2020 division-level rankings) —
  baseline label only, not part of the guarded rerun order below (decoupled from `Run`; see
  REFERENCE.md's "FOR2020/AREA5 classification" section). AREA5 itself is now the
  main-pipeline broad-area level (`run_area_bloc.py` above; Indigenous Studies, unreachable
  from OA data, is listed but never ranked). `flat_works` still carries the legacy
  `leiden_idx`/`leiden_name` columns; nothing reads them. Reference tables
  (`data/oax_field_to_area5.csv`/`data/oax_subfield_to_for2020.csv`) built once by
  `util/build_for_mapping.py`, re-run only if `ResearchClassification` itself is updated.
- ✅ ERA 2018 emulation (ANZSRC FoR 2008): `pipeline/run_era2018.py` — official 6-year window
  (2011–2016), τ_u = 50/6 ≈ 8.33/yr (50.0 works, matching ERA Low Volume Threshold),
  τ_s = 10.0/yr, multidisciplinary whitelist (`data/md_journal_whitelist.parquet`, threshold
  ≥1.0 work). Evaluates all 22 FoR 2008 divisions and 110 groups, isolated under
  `WORKING/era2018/` with Australian HEP performance reporting.
- ✅ ERA 2018 Sentinel model (ANZSRC FoR 2008): `pipeline/run_era2018.py --sentinel --all` —
  evaluates all 22 divisions and 102 groups incorporating exogenous citations via the sentinel
  node (ε=1), isolated under `WORKING/era2018_sentinel/` with complete Australian HEP reporting.
  Visualized via `analysis/plot_era2018_generic.py` (hierarchical division + group facets on baseline
  coordinates with `*` overlay for with-sentinel score) saved to `WORKING/era2018/plots/`.
- ✅ ERA 2026 emulation (ANZSRC FoR 2008): `pipeline/run_era2026.py` — modern 6-year window
  (2020–2025), matching ERA thresholds (τ_u = 50/6, τ_s = 10.0, MD whitelist). Evaluates all
  22 FoR 2008 divisions (550 Australian evaluations) and all 110 groups (1,234 Australian
  evaluations), totaling 1,784 evaluations isolated under `WORKING/era2026/`. Includes
  longitudinal report `ERA2026_EMULATION_REPORT.md` and global comparative study
  `ERA_GLOBAL_COMPARATIVE_STUDY.md` (1,506 CWTS Leiden universities across 72 countries).
- ✅ ERA Committee Spectral & Enclave Evaluation: `analysis/find_committee_v.py` —
  evaluates 160 members across the 8 ERA 2018 RECs and the ERA EI Advisory Committee
  (157/160 resolved to OpenAlex author records), calculating individual spectral source ($v_s$),
  institutional ($\bar{v}_u$), work ($v_{\text{work}}$), and citer ($\langle v \rangle$) prestige, alongside
  HCW quadrant ($HCW^{++}, HCW^{+-}, HCW^{-+}, HCW^{--}$) and NMF enclave topic memberships.
  Saved to `WORKING/era_committee_v_profiles.parquet` (and `.csv`) and `WORKING/era_committee_works_v.parquet`.

- ✅ Researcher v-scores vs Stanford top-2% (`researchers/`; scripts also take `--working/--openalex`).
  8.24M eligible OA authors (≥5 article/review/conference-paper);
  publication v and citer ⟨v⟩ (full/frac × with/without self-citations × career/2025); Stanford v9
  matched by name (80.9% career, 74.8% single-year). Report: `Papers/researchers-spectral/` in the Papers repo (numbers, tables,
  figures generated by `researchers/compare_stanford.py`). See REFERENCE.md "Researcher v-scores".
  ✅ `researchers/scopus_link.py`: Stanford person → Scopus author ID → OpenAlex author ID via ≥2
  shared DOIs; 340,842/347,131 linked (2026-11-29). Raw responses in `SCOPUS_CACHE_DIR/raw_api/`.
  pybliometrics (`researchers/scopus_pyb.py`) uses the cache shared with arc_grants/SmallProjects
  (`SCOPUS_CACHE_DIR/Scopus/…`). `scopus_doi_sets.py` (sample: full Scopus profiles vs OA clusters) and
  `scopus_checks.py` (Stanford-anchor and ORCID checks); the arc_grants work graph was tried and dropped.
✅ `scopus_profiles.py`: full Scopus DOI lists (+ titles) for 214,088 linked researchers; completed
2026-11-30 18:09 (38,487 s, ~10.7 h); 42,042,527 documents fetched with automatic rate-limit handling.
Author Search quota 100k/week; Scopus Search reports none.
✅ `merge_stanford_v.py`: Stanford 2% list merged with OAX author_v v-scores → `stanford_oa_match_v.parquet`
(347,131 rows, 88 columns); 276,178 matched to OAX (79.5%). Alignment validated with Stanford h vs OAX
pubv_full scatter plot (2026-11-30).

## Rerun order
Every stage above is guard-wired (see `REFERENCE.md`): each script checks its own
inputs' and its own (plus its real code dependencies') mtimes before deciding to skip
a rebuild, so manual delete-then-rerun is not required to pick up a code or data change.
To rebuild everything from scratch in dependency order, just run in sequence (each
auto-skips whatever is already fresh):
```
.venv/bin/python pipeline/build_flat_works.py
.venv/bin/python pipeline/build_field_candidacy.py
.venv/bin/python pipeline/run_field_bloc.py
.venv/bin/python pipeline/run_area_bloc.py
.venv/bin/python pipeline/run_area_sensitivity.py
.venv/bin/python pipeline/build_work_v.py
.venv/bin/python analysis/hca_extract.py
.venv/bin/python analysis/hca_crossfield.py
.venv/bin/python enclaves/build_enclave_hcw.py
.venv/bin/python enclaves/tfidf_enclave.py
.venv/bin/python enclaves/nmf_enclave.py
.venv/bin/python enclaves/network_enclave.py
.venv/bin/python enclaves/researcher_enclaves.py
.venv/bin/python enclaves/plot_hca_hcr.py
.venv/bin/python pipeline/run_era2018.py --all
.venv/bin/python pipeline/run_era2018.py --sentinel --all
.venv/bin/python pipeline/run_era2018.py --method journal_conf --all            # NewERA primary
.venv/bin/python pipeline/run_era2018.py --method journal_conf --sentinel --all
.venv/bin/python pipeline/run_era2018.py --method journal_only --all            # journal list alone
.venv/bin/python pipeline/run_era2018.py --round 2015 --method journal_conf --all   # ERA 2015 window, 2018 lists
.venv/bin/python pipeline/run_era2018.py --round 2012 --method journal_conf --all   # ERA 2012 window, 2018 lists
.venv/bin/python analysis/era2018_submitted_units.py   # units re-scored on ERA-submitted works
.venv/bin/python analysis/plot_era2018_sentinel_comparison.py --all
.venv/bin/python pipeline/run_era2026.py --all
# researchers/
.venv/bin/python researchers/build_author_works.py
.venv/bin/python researchers/build_work_scores.py
.venv/bin/python researchers/build_author_scores.py
.venv/bin/python researchers/load_stanford.py
.venv/bin/python researchers/match_stanford.py
.venv/bin/python researchers/compare_stanford.py
.venv/bin/python researchers/scopus_link.py            # Scopus linking (API; cached)
.venv/bin/python researchers/scopus_doi_sets.py        # sample: full DOI sets (API; cached)
.venv/bin/python researchers/scopus_checks.py         # Stanford-anchor check on the sample
.venv/bin/python researchers/scopus_profiles.py --skip-high-reliability --workers 8 --rate 5.5   # API, ~10 h
```
Append `--yes`/`-y` to any of them to skip the confirmation prompt on an expensive stale
rebuild (safe for unattended/background runs). Run `.venv/bin/python
pipeline/pipeline_status.py` any time to see what's fresh/stale without rebuilding anything.

## LaTeX (NewERA)
The papers (NewERA, enclaves, PrestigeEsteem, Researchers) moved on 2026-12-12 to the Papers repo (LarryCram/Papers): `new-era/`, `enclaves/`,
`prestige-esteem/`, `researchers-spectral/`. Scripts here write into them through `PAPERS_DIR`.
Exports: scripts that write a paper's figures, tables and numbers write only into its `generated/`
folder, through `exports/provenance.py` (`generated_dir(paper)`; `record(paper, inputs)` adds the run
to `generated/PROVENANCE.yaml` with this repo's commit). NewERA's are `exports/new_era/`
(`era2018_analysis.py` [--round 2012|2015], `era2018_figures.py`, `era_rounds.py`); Researchers' is
`researchers/compare_stanford.py`. Each paper's `sources.yaml` lists its export commands.
British English: `\usepackage[british]{babel}` in `main.tex` (so also `main_blind.tex`) and
`title_page.tex`. Spell/grammar check is LTeX+ only (neo-ltex removed), `en-GB`; the shared word
list for all projects is `~/.config/ltex/ltex.dictionary.en-GB.txt`, loaded from VS Code user
settings, and "Add to dictionary" writes to user settings, not `.vscode/`.

## TODO — NewERA revision (from a 2026-12-10 critique; local notes in
`~/Documents/NewERA_socratic_review_2026-12-10.md`, not in the repo)
- Drop the Go8 and committee-composition analysis (`tab_era2018_premium`, RQ3, abstract's last
  result, two Discussion paragraphs, Conclusion, the audit implication, Go8 link in Earlier Rounds).
- Characterise *v* first: unit-level uncertainty bands (bootstrap), and dependence on size,
  collaboration and subfield breadth, including constructed networks with quality held fixed.
- Then use *v* on ERA: rating vs log *v* + log FTE (FTE per rating rises ~1.3 per step); 4/5
  discernibility; why only r_s 0.56 in citation disciplines.
- Check the ERA 2018 committee guidelines for size-dependent information shown to committees.
- Fix: intro says institutions gain from sources they "appear in" (equations: only being
  referenced); Conclusion asks for ERA 2015 (already done); Go8 0.93 vs 0.92; REC coefficients
  text vs table; N 536 vs 503 in regressions; ERA procedural facts uncited.

## TODO — next: spectral_analysis/
- Compute top-k eigenvectors for small-gap fields (Arts 0.117, Business 0.091, Econ 0.149, Vet 0.110, Engineering 0.210, Maths 0.332)
- Embed sources+institutions in eigenvector space → identify co-clusters / subfield structure
- The second eigenvector sign-pattern partitions the field into its two dominant sub-communities

## TODO — Australian HEP heatmap
- `analysis/hep_heatmap.py` produces the heatmap for 26 OA fields with baseline rankings
- Extension: AREA5-level heatmap (`--mode area`, 5 columns instead of 26) once `run_area_bloc.py` has run
- Extension: bloc-filtered heatmap (OECDG20CIA, CIAA) — bloc rankings are now complete,
  ready to build against

## TODO — Subfield rankings
- Investigate running spectral ranking at the OA subfield level (below the 26 fields)
  to expose finer disciplinary structure; assess corpus sparsity vs. spectral signal trade-off
