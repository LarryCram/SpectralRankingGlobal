# CHANGELOG — SpectralRankingGlobal

Historical record of major recodes, incidents, and bug fixes. For current pipeline
status and how to run things, see `CLAUDE.md`. For folder structure, schemas, and
design/parameter reference, see `REFERENCE.md`.

## 2026-12-10 — Machine sync, Python 3.14 venv, British English for NewERA

- **WORKING moved to this machine** (2026-12-02): `SpectralRankingGlobal_WORKING_Oct26` rsynced
  (145 GB, mtimes preserved) from the portable SSD to `/home/lc/s/`. 26 `el_{1..5}_*` AREA5
  bloc/sensitivity edge lists were not on the SSD.
- **venv rebuilt on Python 3.14**: the system upgrade removed 3.13, leaving `.venv` without a working
  interpreter. Recreated and reinstalled `requirements.txt`; all tests pass.
- **Guard records restamped** (commit `93f35a0`): after the pull every script looked newer than its
  output and OpenAlex inputs were recorded under `/home/lc/m/`. All 410 records rewritten (paths
  remapped to `/home/lc/s/`, mtimes/sizes refreshed); status went from 410 stale to 384 fresh / 26
  stale (only the missing edge lists). Procedure in REFERENCE.md "Pipeline guard system".
- **Git over SSH**: `origin` now `git@github.com:LarryCram/SpectralRankingGlobal.git`; global
  `url."git@github.com:".insteadOf "https://github.com/"`.
- **NewERA in British English**: `babel` `british` added to `main.tex` and `title_page.tex`; US
  spellings that had crept into the introduction (judgment, Panelists) reverted. LTeX+ enabled for
  the workspace in `en-GB`; neo-ltex uninstalled; shared dictionary at `~/.config/ltex/`.
- **NewERA critique**: plan to drop the Go8/committee analysis and characterise *v*'s uncertainty
  and size dependence before using it on ERA — see the CLAUDE.md TODO.

## 2026-11-29 — NewERA retargeted to Research Evaluation; Antigravity clone retired

- **NewERA → Research Evaluation (OUP)**:
  - Frontiers class, bst, logos and the template zip were removed. The paper now uses
    `oup-authoring-template.cls` + `oup-abbrvnat.bst` with `[namedate,numsec,webpdf,modern,large]`.
    `namedate` is needed for author–date citations.
  - The layout is two-column, so the three figures and the division table are now full-width floats.
    The table writer in `era2018_analysis.py` was changed to match.
  - The journal uses double-anonymised review. `main_blind.tex` builds the anonymised copy and
    `title_page.tex` the separate title page.
  - The abstract was cut to 250 words (from 317). The committee sentence was dropped.
  - Added alt text to each figure, plus data availability, conflicts of interest and generative-AI
    statements.
- **ERA 2018 journal-list-only emulation** (`run_era2018.py --method journal_only`, `fallback=False` in
  `era_journal_assign.py`): only works in listed non-MD ERA journals (8.5M of 12.7M works, 22,637 sources),
  no crosswalk fallback for MD/unlisted/conference works; → `WORKING/era2018_journal_only[_sentinel]/`.
  NewERA now reports this as its primary emulation (530/677 two-digit UoEs matched; pooled r_s 0.55 CA,
  0.50 PR); `era2018_analysis.py --era-subdir` defaults to it, figures read the chosen folder, facets
  draw only groups with ≥50 institutions. Crosswalk/hybrid kept for the planned field-allocation section.
- **Emulated ERA 2018 conference list** (`--method journal_conf`, `conference_codes()` in
  `era_journal_assign.py`): the ARC conference list was confidential, so every OpenAlex conference /
  book-series source that published ≥1 ERA-submitted conference paper (`data/era2018_submitted_conference_papers.parquet`,
  from the Bibliometric_disparities reconciliation) is listed worldwide — 1,676 conferences + 76 book series.
  Codes: up to 3 crosswalk groups with ≥20% of the source's output (book series at two digits). Now the
  NewERA primary (536 two-digit / 948 four-digit UoEs; division 08 2,099 institutions, r_s 0.77).
- **ERA 2012 and 2015 rounds** (`run_era2018.py --round {2012,2015}`, windows 2005–10 / 2008–13, 2018
  journal+conference lists) → `WORKING/era{2012,2015}_journal_conf/`; per-round paper outputs in
  `latex/NewERA/rounds/era{2012,2015}/`; `latex/NewERA/era_rounds.py` compares within and across rounds.
- **Submitted-works units** (`analysis/era2018_submitted_units.py`, `data/era2018_submitted_works.parquet`):
  Australian units re-scored on their ERA-submitted works with the world network fixed (institution
  score is linear in its works; byline reconstruction exact to 1e-14).
- **Scopus link reruns**: name queries now use the name parser's plain ASCII forms (the earlier NFKD +
  ASCII-ignore deleted ø/ł/æ/ı and caused 870 of 1,166 "not in Scopus"); mis-encoded Stanford names
  repaired; loose name evidence (hyphenated / truncated / misspelt / swapped names, dotted initials) and
  null-author-id authorships counted towards acceptance; the old majority rule (> half the DOIs under the
  linked profiles) rejected people OpenAlex splits across several ids. 324,793 → 340,842 linked
  (Scopus-only 21,172 → 5,974; not found 1,166 → 315).
- **pybliometrics** (`researchers/scopus_pyb.py`): the user had asked for pybliometrics on 2026-11-28 and
  a home-made client was written instead; pybliometrics now set up on the shared arc_grants/SmallProjects
  cache, with complete Author Search results converted (19,349 queries) and all APIs capped at 6/s.
- **Scopus DOI sets** (`scopus_doi_sets.py`, 498-person stratified sample): full profiles reproduce
  Stanford's np (median 1.03×); 1% of random links point to another Scopus person (common Chinese names).
  Against the persons' ORCID works lists, OA-only papers are ~9% the person's. The arc_grants **work
  graph was tried and dropped** (`scopus_work_graph.py` removed): it called most disputed papers the
  person's (24–37% accuracy vs 91% for trusting the Scopus profile). Anchor and ORCID helpers kept in
  `scopus_checks.py`. Bug fixed on the way: Scopus Author Search gives ORCIDs as "[0000-…]".
- **Full Scopus profiles** (`scopus_profiles.py`): first run (6/s, 4 workers) fetched 109,000 profiles
  without titles; restarted 2026-11-30 07:27 for the 214,088 profiles that are not high-reliability links,
  with titles for those not yet fetched, at 5.5 requests/s / 8 workers. Rate probes: this key draws 429s at
  ≥ 6/s with enough concurrency — the 9/s allowance did not hold; pybliometrics' throttle made thread-safe.
  Bug on the way: `PUBYEAR > 999` returns no documents (15 empty cache files removed).
- **NewERA**: ERA 2018 rating rules read from the Submission Guidelines (byline requirement for
  census-date staff; conference list without FoR codes since 2018); J / I / J+I normalisations reported.
- **Scopus link stage C OOM** (31.7 GB pandas) killed the job and, via the VSCode cgroup, the IDE and an
  ERA run: stage C now name-checks in 64 candidate buckets; `--resume` reuses stage A/B parquet; `--sample`
  runs write `*_sample` files (a sample run had overwritten the full run's candidates/DOIs). Long jobs
  now run under `systemd-run --user` with MemoryMax.
- **Antigravity clone retired**: `~/Projects_Antigravity/SpectralRankingGlobal` was renamed `_RETIRED`.
  The ERA 2018 Journal List now lives in `data/`.

## 2026-11-28 — Full rebuild on Oct26; config switched; Scopus linking

- **config.yaml → Oct26** in this checkout (jul26 kept for comparisons). Full rerun order executed
  from this checkout (~3 h). `flat_works` rebuilt once more only because guard records named the
  Antigravity scripts (identical output). 421/421 guarded outputs fresh afterwards.
- **First-ever runs**: ERA 2018 sentinel (ε=1, 39 min), ERA 2026 on Oct26 (13 min), AREA5 blocs and
  sensitivity. Pre-conference-paper ERA 2018 Oct26 outputs preserved in
  `WORKING_Oct26/era2018_noconf_20261020/`; retired Leiden candidacy files and a stray guard record
  moved to `WORKING_Oct26/retired_20261128/`.
- **Fixes needed on the way**: OpenAlex tables under `compact/` (`util.oa_glob`, flattened
  work_topics in `hca_extract`); hardcoded jul26 paths removed (whitelist builder, two CWTS
  university comparisons); this checkout had a ResearchClassification commit without FOR2008 —
  pinned to b4e3234 in requirements.txt; `find_committee_v.py` read a non-existent
  `enclave_nmf.topic_name` column (now `topic_label`).
- **NMF topic names** are the fresh algorithmic labels; the 26-field AI naming pass has not been
  reapplied on Oct26.
- **NewERA numbers moved** (`era2018_analysis.py` rerun; conference papers now in the corpus):
  matched division UoEs 506 → 513, groups 864 → 898; pooled within-division ρ CA 0.533 → 0.530,
  PR 0.510 → 0.540, MIX 0.82 → 0.65 (n=20); Go8 premium at equal v CA ~0.31, PR ~0.94–0.96
  (was 0.35 / 0.97); REC coefficient with Go8 still n.s. Paper text not yet updated.
- **Scopus linking** (`researchers/scopus_link.py`) and the vendored arc_grants name parser
  (`util/human_names.py`, `util/name_diacritic_variants.py`) added — see CLAUDE.md.

## 2026-11-28 — CWTS Leiden groups retired; AREA5 is the broad-area level

- **Why**: the Leiden 5-group scheme was outdated; AREA5 (`util/areas.py`, ANZSRC-grounded)
  differs only in moving Veterinary (34) from Biomedical/Health to Life & Earth.
- **Shared code made area-generic**: `Run.is_leiden` → `is_area`, `all_leiden_fields` →
  `all_area_fields`; candidacy `leiden_*_cands` → `area_*_cands`, re-aggregated from the field
  candidacy tables (`build_area_candidacy`, exact); `build_edge_list` filters areas by
  `field_idx IN AREA_GROUPS[a]`. `LEIDEN_*` aliases removed from `util/areas.py`; new
  `util.areas.area_case_sql()`.
- **Runners**: `run_leiden_bloc.py` → `run_area_bloc.py` (baseline + 4 blocs, also replaces the
  baseline-only `run_area5.py`, removed); `run_leiden_sensitivity.py` → `run_area_sensitivity.py`.
  Outputs keep the `rankings_{1..5}_{window}_{label}` names, so readers switch automatically once
  rebuilt. Existing `rankings_{1..5}` files in jul26/Oct26 are still Leiden until rerun.
- **Readers**: `hep_heatmap.py`/`country_heatmap.py` `--mode leiden` → `--mode area`;
  `impact_facets.py` outputs `area_*`; `plot_hca_hcr.py` groups by AREA5; NewERA
  `generate_tables.py` reads `rankings_{1..5}` instead of `area5/`; `summary_flat_works.py` and
  `compute_hass_share_by_year_and_country.py` use AREA5 fields. `check_leiden_and_for.py` and
  `compare_hass_definitions.py` (one-off Leiden-vs-FoR diagnostics) moved to `ZARCHIVE/`.
  `compare_all_leiden_countries.py`/`compare_international_universities.py` are about the CWTS
  Leiden *Ranking* university list, not the groups, and are unchanged; so is
  `compare_snapshots_newera.py` (reads the historical `area5/` directories).
- **Kept**: `flat_works.leiden_idx`/`leiden_name` (no rebuild); their tests remain.
- Tests: `test_leiden_edge_list.py` → `test_area_edge_list.py` (adds a check that the legacy
  column is ignored); area candidacy and Vet-in-area-3 tests added. 417 pass.

## 2026-11-28 — Researchers subproject; Oct26 baseline rankings refreshed

- **Oct26 refresh (minimal chain)**: Oct26 `flat_works` had been rebuilt on 2026-11-03 (conference
  papers) but candidacy and all rankings dated from 2026-10-20. Rebuilt, from the Antigravity checkout
  (which owns Oct26 config and guard records): `build_field_candidacy.py`, `run_field_bloc.py --label
  baseline` (26 OA fields), `build_work_v.py` (first Oct26 build). Leiden, bloc and sensitivity outputs
  on Oct26 remain stale. ERA 2018/2026 outputs (`WORKING/era20*/`) are separate files and untouched;
  they predate the conference-paper flat_works.
- **New `researchers/`**: researcher spectral scores as an alternative to the Stanford/Elsevier top-2%
  database (v9, Aug 2026). Six guard-wired scripts with `--working/--openalex`; self-citation join over
  1.19B corpus references in 32 buckets (~10 min). Report drafted in `latex/Researchers/`.
- **Matching incidents**: first versions of `match_stanford.py` materialised 140M person×name pairs in
  pandas (swap exhausted) and then hit DuckDB OOM on `list()` aggregates. Fixed by scalar-only SQL
  steps, country/h filters inside the join, top-5 by volume, cached name keys. Name rule tightened
  after hand audits (prefix rule produced Yanfei→Yan errors; `bin`/`al` had been treated as particles;
  single-year-table h is not comparable with OA h — paper count used instead).

## 2026-11-27 — NewERA rebuilt around ERA 2018; discipline-mode misclassification found

- **Paper restructured** (`latex/NewERA/`): ported to the Frontiers in Research Metrics and Analytics
  template (`FrontiersinHarvard.cls`, `Frontiers-Harvard.bst`). Abstract and §3–5 rewritten around the
  ERA 2018 testbed; the 2020–24 AREA5 / UK / bloc material is out of the main text (still in git history
  and `tables/tab1–4`, `figures/fig2–5`).
- **New `latex/NewERA/era2018_analysis.py`**: single source for every Results number
  (`era2018_numbers.json`, `tables/tab_era2018_*.tex`, `figures/fig_era2018_v_by_rating.pdf`). Reads the
  Oct26 WORKING dir via `--working` (this checkout's `config.yaml` still points at jul26).
- **New `data/era2018_discipline_matrix.csv`**: parsed from the official ERA 2018 Discipline Matrix PDF
  (179 FoR codes; citation analysis / peer review / mixed).
- **Bug — evaluation mode misclassified** in `analysis/compute_division_indicators.py` and the
  citation-vs-peer-review split of `analysis/test_committee_representation_hypothesis.py`: 08 (ICS) and
  14 (Economics) were treated as citation disciplines; the Discipline Matrix assesses both by peer review,
  and 01 and 10 are mixed. With the correct modes, division fixed effects and institution-clustered SEs,
  the REC-representation coefficient is 0.19 (s.e. 0.08) alone but 0.10 (s.e. 0.08, n.s.) once Go8
  membership is included; the large association is a Go8 premium (0.35 pts citation, 0.97 pts peer
  review, at equal v). The conclusions of `ERA2018_COMMITTEE_REPRESENTATION_AND_ERA_BIAS.md` need revising.
- **Sentinel ERA 2018 outputs** (`WORKING/era2018_sentinel/`) do not exist in either jul26 or Oct26
  WORKING dirs, although CLAUDE.md lists the stage as complete.
- **`make_bib.py`**: writes a trimmed `references.bib` from `../MyLibrary.bib` and converts BibLaTeX
  fields/names to BibTeX (the current Zotero export is Better BibLaTeX).

## 2026-11-03 — DuckDB Insulation, FUSE Temp Spill Removal & Conference Papers Work Type

- **DuckDB Connection & Resource Insulation (`pipeline/build_flat_works.py`, `pipeline/build_field_candidacy.py`)**:
  - Investigated OS freeze and reboot during `flat_works` build with the expanded corpus filters.
  - Identified root causes: long-lived shared `duckdb.connect()` connection across sequential stages, unconstrained thread count defaulting to all 24 hardware threads, and temp spilling (`temp_directory`) directed to `{paths.working}/.tmp` located on `/media/s-drive` (`fuseblk` user-space FUSE mount), which caused Linux kernel page writeback deadlocks under memory pressure.
  - **Connection isolation**: Refactored `build_flat_works.py` and `build_field_candidacy.py` with an isolated connection helper (`_make_db()`). `build_flat_works` and `build_corpus_references` now run under separate, dedicated DuckDB connections, releasing memory and jemalloc arenas immediately upon completion.
  - **Local NVMe temp directory**: Redirected DuckDB's `temp_directory` to `paths.project_root / '.tmp'` on the native NVMe SSD (`/dev/nvme1n1p5`, ext4 with 225 GB free space), completely eliminating FUSE user-space writeback stalls. Added `.tmp/` to `.gitignore`.
  - **Eager table cleanup**: Dropped `_valid_inst` and `_topic_meta` temp tables immediately after dependent tables are built rather than holding them in memory through the final export.
  - **Thread and memory capping**: Set `memory_limit: "28GB"` and `threads: 8` in `settings.yaml`, leaving over 34 GB of system RAM headroom for OS buffers and GUI session. Wired `threads` into `GlobalSettings` (`util/runs.py`) and `load_settings()` (`util/load_config.py`).
  - **Cleanup of crash artifacts**: Deleted 13 GB of orphaned `.tmp` spill files from the FUSE drive and removed corrupted partial `flat_works_2000_2025.parquet` (which lacked magic bytes).
- **Corpus Configuration Update (`settings.yaml`, `pipeline/build_flat_works.py`)**:
  - Added `"conference-paper"` to `corpus.work_types` in `settings.yaml` (now 9 work types) to capture proceedings reclassified in the Oct26 OpenAlex snapshot.
  - Synchronized docstring in `pipeline/build_flat_works.py`.

## 2026-11-01 — LaTeX NewERA Introduction Revisions (external TeXstudio edits)

- **`latex/NewERA/sections/01_introduction.tex`** (edited outside the IDE; commits `d59b76f`, `799e1cb`, `b4e6be3`, following `4e8cb12` and `70913b4`):
  - Citations migrated to the master Zotero `MyLibrary.bib`; local `references.bib` removed.
  - Streamlined introduction; added Universities Accord (2024) and Docampo (2026) references.
  - Reframed bibliometric critiques around Abramo's (2024) quality-vs-impact distinction.
  - Positioned DORA, Leiden Manifesto, CoARA and *The Metric Tide* as responses to indicator critiques that treat peer review as the gold standard; contrasted with Traag & Waltman (2019) and Pride & Knoth (2018) institutional-level reanalyses.
  - Tightened the TEQSA vs. ERA-discontinuation (Sheil 2023 / Accord) paragraph.

## 2026-10-21 — LaTeX NewERA Introduction Expansion, csquotes Integration & IDE BibTeX Indexing

- **LaTeX NewERA Manuscript Updates (`latex/NewERA/`)**:
  - Expanded `sections/01_introduction.tex` with theoretical and literature context examining critiques of peer review and bibliometrics:
    - Incorporated peer review partiality and sociality framework (\cite{leeBiasPeerReview2013}).
    - Added Matthew Effect foundational citations (\citep{mertonMatthewEffectScience1968,mertonMatthewEffectScience1988}).
    - Synthesized major international assessment manifestos and declarations (DORA, Leiden Manifesto, CoARA, The Metric Tide) and Abramo's (2024) analysis distinguishing research quality (peer review) from scholarly impact (scientometrics).
  - Integrated `csquotes` package into `main.tex` and utilized `\enquote{...}` for context-adaptive quotations throughout the introduction.
  - Added `% !TeX root = ../main.tex` root magic comment to `sections/01_introduction.tex` for reliable multi-file IDE project navigation.
  - Recompiled `main.pdf` (17 pages) with full Natbib/BibTeX citation resolution and zero undefined warnings.
- **IDE & Workspace BibTeX Configuration**:
  - Increased `latex-workshop.bibtex.maxFileSize` to 50 MB in `.vscode/settings.json`, `SpectralRankingGlobal.code-workspace`, and user settings, enabling IDE auto-complete indexing for the full 8.6 MB (6,959-entry) master Zotero bibliography (`MyLibrary.bib`).

## 2026-10-20 — OpenAlex Oct26 Snapshot Migration, NewERA Replication & Committee Rating Deficit Estimation

- **OpenAlex Oct26 Snapshot Migration & Pipeline Dual Compatibility**:
  - Pointed `config.yaml` to the new October 2026 OpenAlex consolidated snapshot (`openalex_oct26/parquet_converted/compact`) and new working directory (`/home/lc/s/SpectralRankingGlobal_WORKING_Oct26`).
  - Updated `pipeline/build_flat_works.py` with strict routing to `compact/` partitioned tables and dual-compatibility handling for pre-flattened `work_topics` (direct `subfield_idx`, `score`) and pre-unnested `references` (`citer_idx`, `cited_idx`).
  - Built master corpus tables: `flat_works_2000_2025.parquet` (255.8M works) and `corpus_references_2000_2025.parquet` (1.125B citation pairs).
  - Built subfield candidacy tables for both 2020–2024 and 2011–2016 windows.
- **NewERA Pipeline Runs & Artifacts Regeneration**:
  - Generated baseline rankings for all 5 broad disciplines (AREA5: MCS, PSE, LES, BHS, SSH).
  - Executed Leiden bloc runs (`OECDG20`, `OECDG20CIA`, `CIAA`, `BASELINECIA`) and sensitivity runs (`tau20`, `rho1`, `eps1`, `om1`, `beta1`) across Leiden groups 1..5.
  - Added `--label` flag to `pipeline/run_field_bloc.py` and ran baseline across all 26 OpenAlex fields.
  - Regenerated Tables 1–4 and Figures 2–5 in `latex/NewERA/`; recompiled `latex/NewERA/main.pdf`.
  - Built `analysis/compare_snapshots_newera.py`, demonstrating extreme stability between Jul26 and Oct26 ($r = 0.9996$, $\rho_s = 0.9994$).
- **ERA 2018 Emulation on Oct26 Snapshot**:
  - Evaluated all 22 FoR 2008 Divisions and 110 Groups in `pipeline/run_era2018.py --all`, producing 1,601 Australian unit evaluations.
  - Created `analysis/compare_era2018_snapshots.py`, validating cross-snapshot correlation ($r = 0.8935$, $\rho_s = 0.9056$) and agreement with official ARC ratings ($\rho_s = 0.4453$).
- **Committee Representation Hypothesis & Rating Deficit Estimation**:
  - Created `analysis/compare_committee_effects.py` replicating the committee representation hypothesis on Oct26 ($N = 506$ units across all 22 divisions). Confirmed exact replication of $+0.30$ rating points net committee premium ($p = 0.0001$).
  - Created `analysis/estimate_committee_attribution.py` decomposing the ERA-spectral difference across both quasi-continuous ($\Delta R$, Shapley/LMG variance decomposition) and categorical (discrete 1–5 tiers, odds ratios, attributable downgrade risk fractions) frameworks.
  - Confirmed that in HASS peer review, committee representation accounts for 12.8% of explained rating variance (nearly double that of citation impact, 6.8%), increases odds of receiving Rating 4/5 by 2.34x, and accounts for 49.0% of all downgrades among above-parity unrepresented departments.
  - Documented complete snapshot comparison and attribution findings in Section 8 of `ERA2018_COMMITTEE_REPRESENTATION_AND_ERA_BIAS.md`.

## 2026-10-16 — ERA Committee Spectral & Enclave Evaluation (find_committee_v.py)

- **ERA Committee Spectral & Enclave Evaluation (`analysis/find_committee_v.py`)**:
  - Ingested 160 committee members across the 8 ERA 2018 Research Evaluation Committees (150 chairs/members from `data/era2018_rec_rosters.json`) and the national ERA EI Advisory Committee (10 members from the 2020–2021 ARC review report).
  - Resolved 157 / 160 (98.1%) committee members to OpenAlex author records using name normalization (`util.name_util`) and institutional concordance matching (`data/HEP_concordances.xlsx`).
  - Extracted 34,089 author-work pairs (spanning 84,332 work-field records in `flat_works`).
  - Attached spectral $v$-values: journal source prestige ($v_s$), author institutional prestige ($\bar{v}_u$), blended work prestige ($v_{\text{work}}$), citer prestige ($\langle v \rangle = \text{mean\_citer\_v}$), citer quality ratio ($n_{\text{citer\_hi}} / (n_{\text{citer\_hi}} + n_{\text{citer\_lo}})$), and enclave quadrant classification ($HCW^{++}, HCW^{+-}, HCW^{-+}, HCW^{--}$) with NMF topic names.
  - Aggregated member-level summary profiles to `WORKING/era_committee_v_profiles.parquet` (and `.csv`) and work-level details to `WORKING/era_committee_works_v.parquet`.
  - Confirmed committee members have mean work prestige well above global parity ($\langle\langle v_{\text{work}} \rangle\rangle \approx 1.5 - 2.6$) and virtually zero echo chamber participation (only 4 works out of 84k in $HCW^{--}$, in Engineering), supporting the moral suasion hypothesis from `ERA2018_COMMITTEE_REPRESENTATION_AND_ERA_BIAS.md`.
- **ERA 2018 Generic Facet Plotter Refinements (`analysis/plot_era2018_generic.py`)**:
  - Added horizontal top-panel legend displaying ERA 5 to ERA NA rating symbols and color swatches above the top facet.
  - Simplified suptitle to clean `FoR {div_code} {div_name}` and x-axis label to `Ordinal Global Rank (Division {div_code} {div_name})`.
  - Added minor tick locators along the y-axis and adjusted facet title position to clear the $\log_{10}(v) = -2$ threshold line.
- **LaTeX Manuscript Update (`latex/NewERA/sections/01_introduction.tex`)**:
  - Revised introduction opening to frame national evaluations around the cycle of peer review and scholarly publication reference lists as peer evaluation.

## 2026-10-15 — ERA 2018 Facet Plots Alignment to Baseline with Sentinel (*) Overlay

- **ERA 2018 Generic Facet Plotter (`analysis/plot_era2018_generic.py`)**:
  - Aligned hierarchical division and group facet plots to the baseline ($\varepsilon = 0$, sentinel off) spectral rankings as the primary coordinate space ($x = \text{rank}_{2\text{d}}^{\text{baseline}}$), matching official ARC ERA ratings (ERA 5, 4, 3, 2, 1, NA) where baseline rankings show superior replication.
  - Plotted each Australian institution's with-sentinel ($\varepsilon = 1$) score as an asterisk (`*`) on the same vertical drop line at $(x = \text{rank}_{2\text{d}}^{\text{baseline}}, y = \log_{10}(v_{\text{sent}}))$, allowing immediate visual inspection of how exogenous citations shift institutional prestige relative to the baseline.
  - Retained quarter-turn CCW (90°) rotated text callouts anchored to baseline positions.
  - Regenerated publication-quality PNG (300 DPI) and vector PDF facet figures for all 22 divisions under `WORKING/era2018/plots/`.
  - Cleaned up redundant legacy plot series (`*_sentinel_comparison.*` and `*_sentinel_facet.*`) from `WORKING/era2018_sentinel/plots/`.

## 2026-10-12 — ERA 2018 Sentinel Model (ε=1) Emulation & Comparative Facet Visualizations

- **ERA 2018 Sentinel Model Integration (`pipeline/run_era2018.py`)**:
  - Extended runner with `--epsilon` / `--sentinel` CLI flags enabling exogenous cross-field citations via the sentinel citation model ($\varepsilon = 1$).
  - Results are isolated in `WORKING/era2018_sentinel/` (`division/`, `group/`, `hep_reports/`, `plots/`), maintaining clean separation from the baseline dataset (`WORKING/era2018/`).
  - Executed all 22 ANZSRC FoR 2008 Divisions and 102 active 4-digit Groups with the sentinel-augmented edge list.
  - Generated Australian HEP Sentinel Performance Report (1,589 evaluations across 42 Australian HEPs) in `WORKING/era2018_sentinel/hep_reports/era2018_sentinel_au_hep_spectral_rankings.parquet` and `.csv`.
- **Comparative Visualization Tool (`analysis/plot_era2018_sentinel_comparison.py`)**:
  - Implemented dual-panel publication-ready facet plotting comparing Baseline ($\varepsilon = 0$) and Sentinel ($\varepsilon = 1$) performance per 2-digit ANZSRC division.
  - Shared $x$-axis coordinates anchored to baseline institutional ranks ($x = \text{rank}_{2\text{d}}^{\text{baseline}}$), enabling direct vertical visual inspection of rank and log-spectral shifts.
  - Added directional displacement vectors ($\uparrow$ green / $\downarrow$ red) with delta annotations ($\Delta \text{rank}$ and new rank).
  - Designed collision-free adaptive staggering algorithm with legend-avoidance logic for dense Australian HEP labeling.
  - Rendered 300 DPI PNG and vector PDF charts for all 22 divisions and a national cross-divisional summary dashboard (`era2018_all_divisions_sentinel_comparison.png` / `.pdf`).
- **Generic Facet Plotter Extension (`analysis/plot_era2018_generic.py`)**:
  - Added `--model {baseline, sentinel}` CLI argument to render full hierarchical facets (Division + 4-digit Groups) for either model.
  - Linked `--sentinel` flag to invoke comparative analysis seamlessly via CLI.

## 2026-10-08 — ERA 2026 emulation (2020–2025) + 4-digit FoR groups + Global CWTS Leiden comparative study

- **ERA 2026 Dedicated Runner (`pipeline/run_era2026.py`)**:
  - Implemented modern ERA 2026 evaluation over the 6-year window `2020_2025` using ANZSRC FoR 2008 (Divisions 01–22 and 110 Groups).
  - Matches ERA thresholds: $\tau_u = 50/6 \approx 8.333$/yr (50.0 weighted works total, ERA LVT) and $\tau_s = 10.0$/yr.
  - Successfully executed all 22 Divisions (550 Australian HEP evaluations) and all 110 active 4-digit Groups (1,234 Australian HEP evaluations), producing 1,784 total evaluations in `WORKING/era2026/hep_reports/era2026_au_hep_spectral_rankings.parquet`.
  - Added skip-existing/resume capability and graceful error handling across batch runs.
- **Matched Longitudinal Evaluation (2018 vs. 2026)**:
  - Created `analysis/compare_era2018_era2026.py` producing `era2018_vs_era2026_matched_comparison.csv` across 503 matched division units and 1,018 matched group units.
  - Documented findings in `ERA2026_EMULATION_REPORT.md`: national mean $v$ shifted from 0.921 to 1.530 (82.0% $\ge 1.0$), with ATN and regional universities crossing world parity.
- **Global University Benchmark & HASS Indexing Shock Analysis**:
  - Benchmarked all 1,506 universities across 72 countries from the CWTS Leiden Ranking Open Edition universe (`analysis/compare_all_leiden_countries.py`).
  - Demonstrated that global parity proportion is conserved at ~27%, while Western OECD powerhouses (UK, US, Nordics, Singapore) experienced upward $v$ shifts due to high prestige retention.
  - Discovered the root cause of the Australian surge: global HASS volume explosion (+129% globally, +300% to +450% in emerging economies) diluted Australia's publication volume share ($a_u$) while Australia's established English-language citation prestige share ($\pi_u$) held firm, driving $v = A \cdot (\pi_u / a_u)$ upward across HASS divisions.
  - Documented in `ERA_GLOBAL_COMPARATIVE_STUDY.md`.
- **Katz Ranker Disconnected Component Handling**:
  - Updated `pipeline/katz_ranker.py` to identify multiple eigenvalues near 1.0 ($>0.999$) and reliably isolate the giant component via node support rather than absorbing traps.

## 2026-10-06 — ERA 2018 evaluation emulation + Multidisciplinary Whitelist + FoR 2008 resolution

- **ResearchClassification Integration**: Fast-forward merged branch `oax-for2008` into `main`
  in `LarryCram/ResearchClassification` and reinstalled into the project environment.
  All 252 subfields in the master dataset now dynamically resolve to ANZSRC FoR 2008 4-digit
  groups and parent 2-digit divisions via `Resolver.resolve(sf, "OAX", "FOR2008")`.
- **Multidisciplinary Whitelist**:
  - Implemented optional source whitelist support in `pipeline/build_edge_list_field.py` via
    `whitelist_s_path` and `whitelist_tau_abs` (defaults to 1.0 weighted work across window).
  - Built `data/md_journal_whitelist.parquet` (708 OpenAlex sources matching the 798 official
    `MD`-flagged multidisciplinary journals in the ERA 2018 Journal List, including *Nature*,
    *Science*, *PNAS*, *PLOS ONE*, *Nature Communications*, *Scientific Reports*).
  - Added unit test `TestWhitelistFiltering` to `pipeline/tests/test_pipeline_params.py` (71/71 tests passing).
- **ERA 2018 Dedicated Runner (`pipeline/run_era2018.py`)**:
  - Encapsulates ERA 2018 6-year census window (`2011_2016`).
  - Sets institutional retention threshold to match the ERA Low Volume Threshold (LVT):
    `tau_u = 50 / 6` (~8.333/yr, exactly 50.0 weighted works across 6 years).
  - Isolates all ERA 2018 outputs under `WORKING/era2018/` (`candidacy/`, `division/`,
    `group/`, `hep_reports/`).
  - Implemented automated Australian HEP performance summary extraction across all 42 HEPs.
  - Successfully ran baseline for **Division 01: Mathematical Sciences**: 18 Australian HEPs
    evaluated with continuous cardinal $v$-scores showing near-perfect alignment with ERA 5 outcomes
    (top 5 AU HEPs UWA, ANU, MEL, QUT, SYD all rated ERA 5; DKN confirmed as boundary case at 50.58 works).

## 2026-07-04 — flat_works master table recode + full pipeline rebuild

`flat_works` now carries `title`, `cited_by_count`, `authors_count`,
`institutions_distinct_count` verbatim from raw OA works (not recomputed after
institution/topic pruning), plus two new filters: `title IS NOT NULL` + dedup to the
earliest (lowest publication_year, then work_idx) work per duplicate title, and
`authors_count <= MAX_AUTHORS` (29, in `pipeline/build_flat_works.py`) to drop
hyper-authored consortium papers. Goal: `flat_works` is the single master table other
stages should read from instead of re-scanning raw OA works.

**Reconciled**: `settings.yaml`'s `work_types` broadened from `[article, review]` to the
full 8-type list (`article, review, book, book-chapter, dissertation, letter, preprint,
report`), matching `hca_extract.py`'s own list — affects the core ranking corpus
project-wide, not just HCA matching (expected impact: small, per explicit sign-off).
`analysis/hca_extract.py` stage 1 (`build_filtered_works_topics`) now reads its base
work list from `flat_works` instead of independently re-scanning raw OA works — title
dedup, type filter, is_paratext/is_retracted, and `authors_count<=29` are all inherited
from flat_works; stage 1 now only adds its own `cited_by_count > (2027-year)` filter.
The now-redundant `authors_count <= MAX_AUTHORS` check in stage 2
(`build_hcw_flat_works`) was removed; the `MAX_AUTHORS` constant was removed from
`hca_extract.py` entirely (now only in `build_flat_works.py`, value 29).

**Side effect of this consolidation** (not explicitly requested, flagged for awareness):
the HCA candidate pool now also inherits flat_works' other membership rules it never had
before — `referenced_works_count > 0`, source type in the retained set (journal/
conference/book series), and ≥1 qualifying-institution-type authorship. A highly-cited
work failing any of those (e.g. zero references, hosted on a non-retained source type,
or authored only by company/funder/archive-affiliated people) no longer enters the HCA
candidate pool, whereas it would have before. Expected to be rare among genuinely
highly-cited works.

**Why flat_works row count grew ~70% (153.5M → 261.4M rows) despite the new filters
being restrictive**: NOT primarily the recode above. The dominant cause was a separate,
same-day fix (commit `bd8041c`, landed *after* the row-count-153.5M build had already
run) that changed the topics join from a legacy `topics/*.parquet` (already reduced to
one row per work — its single *main* topic) to `work_topics/*.parquet` (one row per work
with a `topics` array) unnested against `topics.parquet` (the topic→subfield/field
definition table — the rename was cosmetic, just to avoid the name clash with this
definition table). The material change: flat_works now gets a row per (work ×
institution × every assigned topic's subfield) instead of just the main topic's
subfield, since most OA works carry several topics. Measured contribution of the other
two changes: work_types broadening (2→8 types) added only +5.5% of final distinct works;
the title-dedup + `authors_count<=29` filter reduced the raw eligible pool by ~0.35%
— both small, as originally anticipated for work_types. **Lesson**: when judging whether
a WORKING/ output reflects current code, compare its mtime against `git log -- <script>`
for *every* commit touching that script, not just the most recent one you're aware of —
a same-day commit can still postdate a same-day build.

**Done**: `enclaves/build_enclave_hcw.py`'s title-attach step now reads `title` from
`flat_works` instead of a separate OA works scan (simplification only, no behavior change
beyond inheriting flat_works' new title-dedup).

**Also fixed** (prerequisite, in `analysis/hca_extract.py` and `analysis/hca_crossfield.py`):
HCA qualification (`n_hcw`, `cf_paper_score`, `cf_cite_score`) now counts only HCW with
`publication_year` in `[HCA_YEAR_MIN, HCA_YEAR_MAX] = [2014, 2024]`, matching Clarivate's
rolling ~11-year HCR citation window — HCW *selection* itself (stage 1–3, which works can
be a HCW at all) is unaffected and still spans the full 2000–2025 range.

**Test coverage**: `pipeline/tests/test_build_flat_works.py`'s synthetic fixture was extended
with a duplicate-title pair and a 35-author work to cover the two new filters, plus a
raw-passthrough test for `title`/`cited_by_count`/`authors_count`/`institutions_distinct_count`.
Full project test suite (389 tests) passes clean.

After the recode landed, the full pipeline (candidacy → edge lists → rankings → work_v →
HCA extract/crossfield → enclave E1–E5 → plots) was deleted and rebuilt from scratch
against it, and verified fresh via `pipeline_status.py` (421/421 guarded outputs).

## 2026-07-04 — Pipeline guard system introduced

Every skip-if-exists cache checkpoint in the pipeline used to trust bare file existence,
which let a stage silently skip rebuilding even when its inputs (or its own code) had
changed since the output was last built. This happened twice in the same session: 155
baseline/bloc rankings, and one `tau20` leiden-1 ranking, sat stale under freshly rebuilt
edge lists with no visible symptom — the rankings still existed from before the
flat_works recode, so `run_field_bloc.py`/`run_leiden_bloc.py`/`run_leiden_sensitivity.py`
skipped reranking even though the edge list underneath had completely changed.

Fix: `util/guard.py` — see the "Pipeline guard system" section in `REFERENCE.md` for the
current design and usage pattern. Wired into every build stage in the pipeline the same
day; `util/tests/test_guard.py` (16 tests) covers it.

## 2026-07-04 — ARPACK/NaN crash on ε=1 sensitivity edge lists

`build_csr_field.py`'s ρ=0 weighting computed `ew = edge_field_weight * (r_bar / R_i)`.
One ε=1 sentinel-citer edge had `R_i = edge_field_weight = 0.0`, so
`0.0 * (r_bar / 0.0) = 0.0 * inf = NaN`. That single NaN poisoned the whole
`SUM(...) GROUP BY citer_source_idx` aggregate for the sentinel row, crashing ARPACK's
eigensolve (`DLASCL`/Arnoldi errors) on leiden 2's `eps1` ranking. Confirmed absent from
all 26 baseline (non-ε) edge lists — only the ε=1 sentinel path is affected.
Fixed with `CASE WHEN R_i = 0 THEN 0.0 ELSE r_bar/R_i END`.

## 2026-07-04 — researcher_enclaves.py stale OA authors schema

`enclaves/researcher_enclaves.py` queried `a.id` (regex-parsed to get author_idx) and
`a.summary_stats.h_index`, but the current OA authors parquet snapshot has `author_idx`
and `h_index` as flat top-level columns already (no `id` VARCHAR, no nested
`summary_stats` struct — only a struct `ids` with `openalex`/`orcid` sub-fields). This
silently broke stage E5 entirely (had been stale since Jun 27). Fixed to query
`a.author_idx`/`a.h_index` directly; verified against real data after the fix.

## HCW enclave connectivity check (Engineering field 22, Maths field 26)

HCW with work_v < 1 are NOT tightly connected citation rings:
- Engineering: 2,922 HCW, 259K distinct citers, 0.5% loop rate, 11% internal citation rate
- Maths: 1,016 HCW, 40K distinct citers, 1.4% loop rate, 25% internal citation rate

These are large diffuse sub-fields, not orchestrated citation rings (unlike EconBusiness
where the corpus was more curated and rings were visible against a tighter background).

## Earlier fixes

- **Source candidacy overcounting**: `flat_works` has one row per (work×institution×subfield),
  so naïve `SUM(field_weight)` for sources counted field_weight once per institution per work.
  Fixed with `SELECT DISTINCT work_idx, source_idx, field_idx, field_weight` before summing.
  Institution candidacy (`SUM(field_weight * inst_weight)`) was correct.
- **Stale unlabeled ranking files**: runners now write `rankings_{fid}_{window}_{label}.parquet`;
  old unlabeled files were deleted manually after the field runner was updated.
- **DuckDB segfault on large Leiden runs**: using a single connection across all leiden groups
  caused memory accumulation → segfault on leiden 2 (39M citation pairs). Fixed by opening
  a fresh connection per leiden group in the sensitivity and bloc runners.
- **Corrupt edge list from crashed run**: if a build crashes mid-write, the parquet file exists
  but has no magic bytes. Detection: `duckdb.execute("SELECT COUNT(*) FROM 'file'")` raises
  `InvalidInputException`. Fix: delete and re-run.
- **`util/tests/test_runs.py` / `test_load_runs.py` silently stale**: `Run` had been refactored
  (`window` became a derived `@property` from `tc0`/`tc1` instead of a constructor kwarg, `m`
  changed from a `'0110'` string to a `(0,1,1,0)` tuple, the `run_code` field was dropped,
  `el_path()`'s filename format changed from tau-embedded to label-based) but the tests were
  never updated — 18 failures, unrelated to any single session's changes, just drift over time.
  Fixed by rewriting both test files against current `Run`/`load_runs()` behavior; also moved
  `test_load_runs.py` off the live, evolving `params.csv` onto local CSV fixtures (only
  `test_skip_filters` did this before) so the suite won't silently drift again as the experiment
  list changes. Run `.venv/bin/python -m pytest <dir> --import-mode=importlib` — plain `pytest`
  errors on collection because `pipeline/tests/` has no `__init__.py` while the other three
  `tests/` packages do, causing a module-name collision across separately-run test directories.
