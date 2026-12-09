# REFERENCE.md — SpectralRankingGlobal design & mechanics reference

Stable material that rarely changes: design concepts, schemas, parameter semantics,
lookup tables. For current pipeline status, active TODOs, and day-to-day operating
instructions, see `CLAUDE.md`. For dated incidents/recodes/bug fixes, see `CHANGELOG.md`.

## Purpose
Generalised spectral ranking of sources and institutions across all fields.
Rankings are always over sources {S} and institutions {I}. Set type controls
only how the corpus is filtered (by seed journals, or by OA subfield topics).
See NEW_PROJECT_DESIGN.md for the full design rationale.

## Set types
Two parallel set types, identical downstream pipeline. Both rank sources {S} and
institutions {I}; set type controls corpus filtering only:
- `journal`: corpus = works in seed journals {S}; filter is `work.source_id IN {S}`
- `topic`: corpus = works tagged with topics in a field; filter via `topics WHERE field_idx = X`

Topic-type sets are auto-generated from the 26 OA fields (`field_idx` 11–36).
No explicit set config is needed for topic sets; only runs need a config file.

## Run parameters (`util.Run` dataclass)
- `window`: `{census_start}_{census_end}` e.g. `2020_2024`
- `field_idx`: grouping index — OA field 11–36, AREA5 area 1–5, or OA subfield 1100–3616
  - `run.is_area` = True when field_idx ∈ 1–5 (AREA5, `util/areas.py`); `run.is_subfield` = True when field_idx ≥ 1000
  - `sc_path`/`ic_path` auto-select the right candidacy file for the level
- `tau_s`, `tau_u`: retention thresholds in **weighted works per year**
  (actual cutoff = tau × window_years applied to candidacy totals)
  Baseline: τ_s = τ_u = 10/yr → 50 w.w. over the 5-year window
- `m`: block mask `(m_SS, m_SI, m_IS, m_II)`; `(0,1,1,0)` = bipartite (standard)
- `alpha`: Katz damping; `1.0` = pure Perron eigenvector
- `rho`: `0` = fixed-count (R̄/Rᵢ); `1` = full-count
- `chi`: source–institution mixing; `-1` = χ* = Nᵤ/(Nₛ+Nᵤ); only for `m=(1,1,1,1)`
- `mu_type`: `''` for `alpha=1`; `'uniform'` or `'unit_scaled'` for `alpha<1`
- `label`: string encoded in all output filenames (e.g. `baseline`, `tau20`, `OECDG20CIA`)
- `bloc`: key into `GlobalSettings.blocs`; `''` = all countries

## Work types included
`('article', 'review', 'book', 'book-chapter', 'dissertation', 'letter', 'preprint', 'report', 'conference-paper')`
9 types specified in `settings.yaml`. Excludes: `reference-entry` (low citation signal), `dataset`, `editorial`, `erratum`, `paratext`, `retracted`.

## Institution types included
`('education', 'nonprofit', 'government', 'healthcare', 'other')`
Excludes: company, funder, archive. Healthcare was added to capture clinical
research institutions (MSK, Mayo, Kaiser, Ragon, etc.) which OA classifies
separately from education/nonprofit.

## DuckDB resource & connection insulation
Pipeline DuckDB executions (`build_flat_works.py`, `build_field_candidacy.py`, `run_area_bloc.py`,
`run_area_sensitivity.py`) follow insulation best practices:
- **Fresh connection per stage**: Avoids sharing connections across massive queries; closes connection and frees jemalloc memory immediately when a stage completes.
- **NVMe temp directory**: Sets `temp_directory` to `paths.project_root / '.tmp'` (local NVMe SSD) rather than `paths.working / '.tmp'` (mounted via FUSE user-space, e.g. `/media/s-drive`), preventing kernel dirty-page writeback deadlocks during disk spills.
- **Capped memory and threads**: Managed globally via `settings.yaml` (`memory_limit: 28GB`, `threads: 8`).
- **Eager table drop**: Drops intermediate temp tables (`_valid_inst`, `_topic_meta`) immediately after their dependents are built.

## Folder structure
```
SpectralRankingGlobal/
  pipeline/                    # all pipeline stages + ranking engine
    build_flat_works.py        #   ✅ stage 1a/1b: flat works + corpus references
    build_field_candidacy.py   #   ✅ stage 2: per-field/area/subfield candidacy
    build_edge_list_field.py   #   ✅ stage 3: field citation edge list
    build_csr_field.py         #   ✅ stage 4a: parquet edge list → CSRData
    run_rankings.py            #   ✅ stage 4b: rank one field
    build_work_v.py            #   ✅ stage 4c: work_v = (v_S + mean(v_I))/2 for all retained works
    run_area_sensitivity.py    #   ✅ parameter sensitivity suite for the 5 AREA5 areas
    run_area_bloc.py           #   ✅ AREA5 rankings: baseline + country blocs
    run_field_bloc.py          #   ✅ country-bloc OA field rankings
    run_for_division.py        #   ✅ FOR2020 division-level rankings (baseline only) — see FOR/AREA5 section
    run_era2018.py             #   ✅ ERA 2018 emulation (Divisions + Groups, baseline & sentinel)
    run_era2026.py             #   ✅ ERA 2026 emulation (Divisions + Groups)
    pipeline_status.py         #   ✅ "where am I up to" freshness report — see Pipeline guard system
    show_rankings.py           #   display rankings with OA names
    katz_ranker.py             #   spectral algorithms (Perron/Katz, bipartite) — pure math
    summary_flat_works.py      #   diagnostic summary of flat_works
    tests/
  analysis/
    plot_era2018_generic.py    #   ✅ ERA 2018 hierarchical division + group facet plotter
    plot_era2018_sentinel_comparison.py # ✅ ERA 2018 dual-panel baseline vs sentinel comparative plots
    find_committee_v.py        #   ✅ ERA REC & Advisory Committee spectral v and enclave profiling
    hep_heatmap.py             #   ✅ AU HEP influence heatmap across 26 fields or 5 areas
    country_heatmap.py         #   ✅ per-country institution heatmap (areas or fields)
    impact_facets.py           #   ✅ 2×5 AREA5 baseline-vs-variant/bloc facets
  enclaves/
    build_enclave_hcw.py       #   ✅ HCW detection + v attachment (stage E1)
    tfidf_enclave.py           #   ✅ TF-IDF term lift per field (stage E2)
    nmf_enclave.py             #   ✅ NMF topic clustering per field (stage E3)
    network_enclave.py         #   ✅ 1-hop citation network per enclave (stage E4)
    researcher_enclaves.py     #   ✅ top-3 frequent authors per enclave network (stage E5)
    reports/                   #   per-field MD reports (network + researcher)
  spectral_analysis/           # next: eigenvector community structure
  util/
    load_config.py             #   load_config() → Paths, load_runs() → list
    runs.py                    #   Run dataclass + GlobalSettings
    areas.py                   #   AREA5 single source of truth (AREA_GROUPS, names, colours, area_case_sql)
    guard.py                   #   freshness tracking for pipeline outputs — see Pipeline guard system
  data/
    bloc.xlsx                  #   bloc_name → ISO-3166-1-alpha-2 country codes
    HEP_concordances.xlsx      #   AU HEP name → institution_idx mapping
    oax_field_to_area5.csv     #   OA field_idx → FOR2020_AREA5 code — see FOR/AREA5 section
    oax_subfield_to_for2020.csv #  OA subfield_idx → FOR2020 group/division — see FOR/AREA5 section
  ZARCHIVE/                    # superseded EconomicsBusiness code
  config.yaml                  # machine-specific paths (gitignored)
  requirements.txt
  NEW_PROJECT_DESIGN.md        # design rationale
  CHANGELOG.md                 # past recodes, incidents, bug-fix history
  REFERENCE.md                 # this file
```

## Data persistence
`config.yaml`'s `OPENALEX` key points directly at the OA converted-data root (its subfolder
name — `parquet`, `parquet_converted`, etc. — has changed across snapshots; `paths.openalex`
always means "the directory containing `works/`, `sources.parquet`, ...", no code hardcodes
the subfolder name):
```
OPENALEX/
  works/*.parquet            OA snapshot — works
  authorships/*.parquet      OA snapshot — authorships
  work_topics/*.parquet      OA snapshot — work×topic×score + full hierarchy
  sources.parquet            OA snapshot — source metadata
  institutions.parquet       OA snapshot — institution metadata
  references/*.parquet       OA snapshot — (citer_idx, cited_idx)

WORKING/
  flat_works_2000_2025.parquet              stage 1a; master table.
                                              (work×institution×subfield, with weights)
                                              cols: work_idx, publication_year,
                                                source_idx, institution_idx, country_code,
                                                inst_weight, direct_inst_weight,
                                                subfield_idx, subfield_name,
                                                field_idx, field_weight,
                                                leiden_idx, leiden_name,   (legacy CWTS groups;
                                                  kept, unused since 2026-11-28)
                                                referenced_works_count,
                                                title, cited_by_count, authors_count,
                                                institutions_distinct_count
                                                (last 4 cols: raw OA values, unrecomputed)
  corpus_references_2000_2025.parquet       stage 1b; (citer_idx, cited_idx),
                                              both in flat_works
  field_source_cands_{window}.parquet       stage 2; source weighted works per OA field
  field_inst_cands_{window}.parquet         stage 2; inst weighted works per OA field
  area_source_cands_{window}.parquet        stage 2; source weighted works per AREA5 area
  area_inst_cands_{window}.parquet          stage 2; inst weighted works per AREA5 area
                                              (re-aggregated from field_*_cands)
  subfield_source_cands_{window}.parquet    stage 2; source weighted works per subfield
  subfield_inst_cands_{window}.parquet      stage 2; inst weighted works per subfield
  el_{field_idx}_{window}_{label}.parquet   stage 3; one per (field, label)
  rankings_{field_idx}_{window}_{label}.parquet      stage 4; ranked units
  rankings_{field_idx}_{window}_{label}_diag.json    stage 4; diagnostics
  for_division/rankings_{division_code}_{window}_baseline.parquet   FOR2020 division rankings
  for_division/rankings_{division_code}_{window}_baseline_diag.json (+ division label/members)
  enclave_hcw_{window}_{label}.parquet     stage E1; HCW with v scores + titles
                                             cols: field_idx, work_idx, publication_year,
                                               source_idx, n_intra, year_threshold,
                                               source_v, mean_inst_v, mean_citer_v,
                                               n_citer_hi, n_citer_lo, mean_inst_v, gap, title
  enclave_tfidf_{window}_{label}.parquet   stage E2; enclave-distinctive TF-IDF terms
  enclave_nmf_{window}_{label}.parquet     stage E3; NMF topic assignments per enclave work
  work_v_{window}_{label}.parquet          stage 4c; work_v for all retained works
                                             cols: work_idx, field_idx, source_v,
                                               mean_inst_v (null if no retained insts),
                                               work_v = (source_v + COALESCE(mean_inst_v,source_v))/2
  filtered_works_topics.parquet            hca_extract.py stage 1
  hcw_flat_works.parquet                   hca_extract.py stage 2
  hcw_works.parquet                        hca_extract.py stage 3 (HCW, top 1%)
  hcw_authors.parquet                      hca_extract.py stage 4
  hcw_authorships.parquet                  hca_extract.py stage 5
  hca_crossfield_{window}_{label}.parquet  cross-field paper+cite scores
  era_committee_v_profiles.parquet         find_committee_v.py (member-level v-scores & enclaves)
  era_committee_works_v.parquet            find_committee_v.py (work-level v-scores & quadrants)
```
Stage E4 + E5 outputs are MD files in `enclaves/reports/`:
```
enclaves/reports/
  {fid}_{window}_{label}.md              stage E4; 1-hop network report per field
  {fid}_{window}_{label}_researchers.md  stage E5; top-3 authors per enclave per field
```
`window` = `{census_start}_{census_end}` (e.g. `2020_2024`).
`field_idx` = OA field 11–36, AREA5 area 1–5, or subfield ≥ 1000.

For current row counts / freshness of any of the above, run
`.venv/bin/python pipeline/pipeline_status.py` (see CLAUDE.md) rather than trusting
numbers written here — they're a point-in-time snapshot, not live state.

## Sensitivity variants (AREA5, window 2020_2024)
Five one-at-a-time parameter variants against the baseline (τ=10, ρ=0, ε=0, ω=0, β=0):

| label   | change        | needs new edge list? |
|---------|---------------|----------------------|
| tau20   | τ_s=τ_u=20/yr | yes                  |
| rho1    | ρ=1           | no (symlink)         |
| eps1    | ε=1           | yes                  |
| om1     | ω=1           | no (symlink)         |
| beta1   | β=1           | no (symlink)         |

`run_area_sensitivity.py` uses symlinks for no-el variants to avoid duplicating
5–9 GB edge lists for areas 3/4. Fresh DuckDB connection per area prevents
memory accumulation across large edge list builds.

## Bloc runs (AREA5 + OA field, window 2020_2024)
All-in filter: a work is included only if EVERY affiliated institution is in the bloc.
Candidacy parquets are global (shared with baseline); new edge lists built per bloc.
Applies to both `run_field_bloc.py` (26 OA fields) and `run_area_bloc.py` (5 AREA5 areas).

| label       | bloc key     | countries |
|-------------|--------------|-----------|
| OECDG20     | OECDG20      | 46 (OECD ∪ G20) |
| OECDG20CIA  | OECDG20-CIA  | 43        |
| CIAA        | CIAA         | 4 (AU,CN,IN,US) |
| BASELINECIA | BASELINE-CIA | all OA countries except CN,IN,US |

## Analysis outputs
- `analysis/plots/area_{cmp}_ordinal.pdf`, `area_{cmp}_influence.pdf` — `impact_facets.py`,
  2×5 (sources/institutions × AREA5 areas), one pair per bloc or sensitivity variant
- `analysis/hep_heatmap.pdf` — AU HEP institution scores across 26 OA fields

## Pipeline guard system
Freshness tracking that replaces bare `file.exists()` caching everywhere in the
pipeline — see CHANGELOG.md for the incident that motivated it.

`util/guard.py`: every guarded output gets a `<output>.guard.json` sidecar recording
the exact (path, mtime, size) of each declared input and the mtime of each declared
producing script at build time. `guard.ensure_fresh(out_path, *inputs, script=__file__,
auto_yes=args.yes, label=...)` replaces the bare existence check — returns `True` if
the caller should (re)build, `False` if fresh. If stale and the previously recorded
build took longer than ~3 minutes (or there's no timing history), it prompts for
confirmation on stdin unless `auto_yes=True` (wired to a `--yes`/`-y` flag on every
guarded script). Script mtime is tracked as a real dependency, not just data files.

Wired into: `build_flat_works.py`, `build_field_candidacy.py`, `run_field_bloc.py`,
`run_area_bloc.py`, `run_area_sensitivity.py`, `build_work_v.py`, `hca_extract.py`,
`hca_crossfield.py`, `build_enclave_hcw.py`, `tfidf_enclave.py`, `nmf_enclave.py`,
`network_enclave.py`, `researcher_enclaves.py`, `plot_hca_hcr.py` — i.e. every stage.

`pipeline/pipeline_status.py` answers "where am I up to" in one command: it `rglob`s the
whole project tree (guard sidecars live next to whatever they guard — e.g. E4/E5 report
guards are in `enclaves/reports/`, plot guards in `enclaves/plots/`, not just WORKING/)
for `*.guard.json` files and re-checks each one's freshness right now. It also flags
WORKING/ outputs matching known pipeline naming patterns with no guard record at all
("unmanaged" — predates the system or was built by a script not yet wired up).

**Moving WORKING/ between machines.** Copy with mtimes preserved (`rsync -rt`). Two things
then make everything look stale even though nothing changed: `git pull`/checkout stamps code
files with the checkout time (so every "script modified since build"), and guard records hold
absolute input paths from the old machine (e.g. OpenAlex at `/home/lc/m/...` vs `/home/lc/s/...`).
If the copied outputs are trusted, rewrite each `*.guard.json` in place: remap old input-path
prefixes to the local ones (only where the remapped file exists), refresh each recorded script
and input `mtime`/`size` to its current value, and leave missing inputs untouched so their
outputs stay stale. This hides any genuine code change since the last build, so do it only
straight after a sync. Done 2026-12-02 (see CHANGELOG.md).

Pattern for adding a new guarded stage:
```python
if guard.ensure_fresh(out_path, *input_paths, script=__file__,
                      auto_yes=args.yes, label='thing being built'):
    t0 = time.time()
    ... build ...
    guard.record_build(out_path, *input_paths, script=__file__,
                       build_seconds=time.time() - t0)
```
When a build has multiple real script dependencies (e.g. rankings depend on
`run_rankings.py` *and* `build_csr_field.py` *and* `katz_ranker.py`), pass `script=` a
**list** and reuse the exact same list in both the `ensure_fresh` and `record_build`
calls — passing a shorter list to `record_build` silently drops those scripts from
future freshness checks. Tests: `util/tests/test_guard.py` (16 tests).

## FOR2020/AREA5 classification (`pipeline/run_area_bloc.py`, `pipeline/run_for_division.py`)
Two ANZSRC-grounded groupings, sourced from `LarryCram/ResearchClassification`
(`pip install git+https://github.com/LarryCram/ResearchClassification.git`).

**AREA5 is the broad-area level of the main pipeline** (since 2026-11-28; it replaced the
CWTS Leiden 5-group scheme). Areas are ranked with `field_idx` = area id 1–5 (`run.is_area`):
candidacy `area_{source,inst}_cands_{window}.parquet` is re-aggregated from the field
candidacy tables over `util.areas.AREA_GROUPS` (exact — each subfield belongs to one field);
the edge list filters `flat_works` by `field_idx IN` the area's member fields (the legacy
`leiden_idx` column is ignored). `run_area_bloc.py` (baseline + 4 blocs) and
`run_area_sensitivity.py` (5 variants) write `WORKING/rankings_{1..5}_{window}_{label}.parquet`
— the same filenames the Leiden runs used, so readers of `rankings_{1..5}` now see AREA5.
`_diag.json` carries `area_code`/`area_label`/`member_field_idx`. Older snapshots also hold
a standalone `WORKING/area5/` directory from the retired `run_area5.py` (baseline only).

**FOR2020 divisions** (`run_for_division.py`) remain decoupled from `Run`'s field_idx-range
dispatch (`is_area`/`is_subfield`): `field_idx` inside `Run` is just that run's scratch-
candidacy identity, scoped to a throwaway temp file under `WORKING/.tmp/`.

- `data/oax_field_to_area5.csv` / `data/oax_subfield_to_for2020.csv` — built once by
  `util/build_for_mapping.py` (manual, not part of the guarded rerun order — only needs
  re-running if `ResearchClassification` itself is updated). Neither touches `flat_works`;
  joined ad hoc against the existing `field_source_cands`/`subfield_source_cands` (etc.)
  candidacy tables at ranking time.
- FOR divisions: no new candidacy or edge-list files — `run_for_division.py` re-aggregates
  `subfield_source_cands`/`subfield_inst_cands` into scratch temp parquets, builds the edge
  list as a scratch temp file and deletes both after ranking. Only
  `WORKING/for_division/rankings_*.parquet` + `_diag.json` are kept. Baseline label only.

### AREA5 areas (`util/areas.py`) — differ from the retired CWTS Leiden groups in one field
```
1  MCS  Mathematics, Computing and Information Science   [17, 26]
2  PSE  Physical Science and Engineering                 [15, 16, 21, 22, 25, 31]
3  LES  Life and Earth Science                           [11, 13, 19, 23, 24, 34]
4  BHS  Biomedical and Health Science                     [27, 28, 29, 30, 35, 36]
5  SSH  Social Science and Humanities                     [12, 14, 18, 20, 32, 33]
6  IND  Indigenous Studies                                 []  — unreached by any OA field;
       carried as a recognized, always-listed, currently-unpopulated category (see below)
```
Relative to the retired CWTS Leiden groups (still in `flat_works.leiden_idx`), only
Veterinary (34) moves, from Biomedical/Health to Life & Earth Science — ANZSRC places Veterinary Science under FOR division 30 ("Agricultural,
Veterinary and Food Sciences"), not clinical medicine.

**Indigenous Studies**: confirmed exhaustively — no OA field or subfield in this project's
data resolves there via OpenAlex's topic hierarchy (there is no dedicated Indigenous-studies
branch distinguishable from the underlying discipline it's expressed through, and
`ResearchClassification` only bridges *from* FOR2020 division 45 outward via a
`cultural_proxy`, never the OAX→FOR direction this project needs). The area runners skip
computing a ranking for it (nothing to rank) but still lists it explicitly rather than
silently omitting it. Actual per-work identification of Indigenous-studies-relevant works
would need a different data source entirely — not something this package or OpenAlex's
topic hierarchy can provide.

### FOR2020 division level — resolved at subfield precision, only 16–22 of 23 divisions reached
Resolved from `subfield_idx` (not `field_idx`) via the fully-audited OAX-subfield→FOR2020-group
bridge (0 `below_floor` across all 252 subfields), then truncated to 2 digits for division —
higher fidelity than the coarser 26-row field→division bridge, and (since `flat_works` already
carries `subfield_idx`) gives finer, more divisions-reached coverage for free. Regenerate
`data/oax_subfield_to_for2020.csv` (via `util/build_for_mapping.py`) to get the current exact
division→member-subfield breakdown; at field-level granularity alone (for context/comparison)
only 16 of 23 divisions are reached and 21 of 26 OA fields land 1:1 in their own division —
division-level ranking is a much smaller step up from field-level than AREA5 is. See each
division's own `_diag.json` for its exact member `subfield_idx` list.

## Field index mapping (OA → Clarivate HCR categories)
Clarivate HCR uses ESI categories, not OA fields. Several OA fields map to the same Clarivate
category; fields with no dedicated category are subsumed under a broader one.
Source: `analysis/hca_report.py` (CONCORDANCE list, now archived).

| field_idx | OA Field                                      | Clarivate HCR Category                       | Note |
|-----------|-----------------------------------------------|----------------------------------------------|------|
| 11        | Agricultural and Biological Sciences          | Agricultural Sciences + Plant and Animal Science | Ag+plant/animal covers ag+bio scope; misses pure cell biology |
| 12        | Arts and Humanities                           | Social Sciences                              | No dedicated Arts & Humanities category; Social Sciences is closest |
| 13        | Biochemistry, Genetics and Molecular Biology  | Biology and Biochemistry + Molecular Biology and Genetics | Both categories together span biochem/genetics/molbio |
| 14        | Business, Management and Accounting           | Economics and Business                       | Same Clarivate category used for fields 18, 20 |
| 15        | Chemical Engineering                          | Engineering                                  | Shared with fields 21, 22; chemical engineering subsumed in Engineering |
| 16        | Chemistry                                     | Chemistry                                    | Good match |
| 17        | Computer Science                              | Computer Science                             | Good match |
| 18        | Decision Sciences                             | Economics and Business                       | Shared with fields 14, 20; Decision Sciences subsumed |
| 19        | Earth and Planetary Sciences                  | Geosciences                                  | Good match; Space Science excluded (planetary astro minor) |
| 20        | Economics, Econometrics and Finance           | Economics and Business                       | Shared with fields 14, 18 |
| 21        | Energy                                        | Engineering                                  | Shared with fields 15, 22; energy subsumed in Engineering |
| 22        | Engineering                                   | Engineering                                  | Good match |
| 23        | Environmental Science                         | Environment and Ecology                      | Good match |
| 24        | Immunology and Microbiology                   | Immunology + Microbiology                    | Two Clarivate categories combine cleanly |
| 25        | Materials Science                             | Materials Science                            | Good match |
| 26        | Mathematics                                   | Mathematics                                  | Good match |
| 27        | Medicine                                      | Clinical Medicine                            | Good match; shared with fields 29, 35, 36 |
| 28        | Neuroscience                                  | Neuroscience and Behavior                    | Good match |
| 29        | Nursing                                       | Clinical Medicine                            | Shared with field 27; Nursing subsumed |
| 30        | Pharmacology, Toxicology and Pharmaceutics    | Pharmacology and Toxicology                  | Good match |
| 31        | Physics and Astronomy                         | Physics + Space Science                      | Physics+Space Science spans field 31 well |
| 32        | Psychology                                    | Psychiatry and Psychology                    | Partial — Clarivate combines psychiatry with psychology |
| 33        | Social Sciences                               | Social Sciences                              | Shared with field 12 |
| 34        | Veterinary                                    | Plant and Animal Science                     | Partial — animal science overlaps; no dedicated veterinary category |
| 35        | Dentistry                                     | Clinical Medicine                            | Shared with field 27; Dentistry subsumed |
| 36        | Health Professions                            | Clinical Medicine                            | Shared with field 27; Health Professions subsumed |

## Spectral gap by field (window 2020_2024, bipartite m=(0,1,1,0), label=baseline)
Small gap = near-reducible internal structure (sub-communities); large gap = unified hierarchy.
The bipartite walk blends through institutions — only joint source+institution co-clusters
survive as eigenvector signal. The second eigenvector reveals the dominant partition when gap is small.

Snapshot as of the 2026-07-04 rebuild — recompute via `run_rankings.py`/`show_rankings.py`
diagnostics if you need current values.

### OA fields (field_idx 11–36)
| field_idx | Field                                  | gap   |
|-----------|-----------------------------------------|-------|
| 11        | Agricultural and Biological Sciences   | 0.653 |
| 12        | Arts and Humanities                    | 0.117 |
| 13        | Biochemistry, Genetics and Mol. Bio.   | 0.748 |
| 14        | Business, Management and Accounting    | 0.091 |
| 15        | Chemical Engineering                   | 0.817 |
| 16        | Chemistry                              | 0.724 |
| 17        | Computer Science                       | 0.439 |
| 18        | Decision Sciences                      | 0.530 |
| 19        | Earth and Planetary Sciences           | 0.587 |
| 20        | Economics, Econometrics and Finance    | 0.149 |
| 21        | Energy                                 | 0.791 |
| 22        | Engineering                            | 0.210 |
| 23        | Environmental Science                  | 0.722 |
| 24        | Immunology and Microbiology            | 0.653 |
| 25        | Materials Science                      | 0.793 |
| 26        | Mathematics                            | 0.332 |
| 27        | Medicine                               | 0.648 |
| 28        | Neuroscience                           | 0.860 |
| 29        | Nursing                                | 0.435 |
| 30        | Pharmacology, Toxicology               | 0.548 |
| 31        | Physics and Astronomy                  | 0.751 |
| 32        | Psychology                             | 0.801 |
| 33        | Social Sciences                        | 0.351 |
| 34        | Veterinary                             | 0.110 |
| 35        | Dentistry                              | 0.856 |
| 36        | Health Professions                     | 0.288 |

### AREA5 areas (field_idx 1–5)
Not yet computed: the Leiden-group gaps previously listed here are obsolete. Read
`rankings_{1..5}_2020_2024_baseline_diag.json` after `run_area_bloc.py` has run.

## HCW analysis (enclaves/ pipeline)

Identifies Highly Cited Works (HCW) with below-average unit scores — works that punch
above their citation weight relative to their publishing context.

### Definitions
- **HCW**: top 1% of `n_intra` (retained-corpus citation count) per `(publication_year, field_idx)`.
  Year range: 2014–2023 (10-year window). Rankings window: 2020_2024.
- **n_intra**: count of citations received from any retained work in ANY field
  (cross-field citations included; citer v = MAX source_v across all fields that work appears in).
- **work_v**: `(source_v + mean_inst_v) / 2` — equal 50/50 weight between source and institution pool.
  `mean_inst_v` = unweighted mean v of affiliated institutions in the field's ranking.
  Null mean_inst_v (no retained institutions) filled with source_v.

### Counts snapshot (window 2020_2024, label=baseline, as of 2026-07-04 rebuild)
341,695 total HCW across 26 fields; ~49,858 have work_v < 1 (~14.6% overall).
Fraction varies by field: Pharmacology 34.9%, Vet 37.8%, Nursing 29.8% at high end;
Arts&Hum 7.5%, SocSci 7.9%, Ag&Bio 10.5% at low end.

### Pipeline stages
- **E1** `build_enclave_hcw.py`: single-pass over flat_works + corpus_references using
  DuckDB TEMP TABLEs; attaches source_v and mean_inst_v from field rankings; adds titles
  from OA works parquet. Output: `enclave_hcw_{window}_{label}.parquet`.
- **E2** `tfidf_enclave.py`: TF-IDF lift analysis comparing HCW with work_v<1 vs rest.
  Output: `enclave_tfidf_{window}_{label}.parquet`.
- **E3** `nmf_enclave.py`: NMF topic clustering on HCW titles per field.
  Adaptive k = min(10, n_enc // 20); min 30 works to run.
  Output: `enclave_nmf_{window}_{label}.parquet`.

## Parameter flags (all implemented)

### ε — epsilon (cross-boundary sentinel, default 0)
- ε=0: standard edge list (only within-field retained↔retained citations)
- ε=1: append sentinel edges (`source_idx=1`, `institution_idx=1`) that absorb
  cross-field citations; sentinel v-scores masked to NaN in output.

**Semantics**: cross-field = any corpus_reference pair where citer xor cited is
NOT in the retained `_fw` set for this field.
- type1 (retained citer → sentinel cited): citer retained, cited not retained in this field
- type2 (sentinel citer → retained cited): citer not retained in this field, cited retained
- `edge_field_weight` = `field_weight / 2` (half of the retained side's weight, zero for the other)
- type1 `R_i` = within-field `R_i` of citer (reuses `_Ri`); type2 `R_i` = `SUM(cited_fw/2)` for that citer

**Implementation**:
- `build_edge_list_field.py`: `SX_IDX/IX_IDX = 1`, `_add_epsilon_edges()` inserts type1+type2 rows
  into `_edges_out` before the final COPY when `run.epsilon == 1`.
- `build_csr_field.py`: injects sentinel rows into `src_df`/`inst_df` (not in candidacy tables),
  sets `is_sentinel_s`/`is_sentinel_u` bool masks on the returned `CSRData`.
- `katz_ranker.py`: masks sentinel positions to NaN in `v_s`/`v_u` via `_mask_nan()`.

### ω — omega (institution weighting mode, default 0)
- ω=0: **author-fractional** weighting — institution credit proportional to author share
  (`inst_weight / cited_inst_weight` columns from edge list)
- ω=1: **direct 1/N_inst** weighting — equal credit per affiliated institution
  (`direct_inst_weight / direct_cited_inst_weight` columns from edge list)

**Implementation**: `build_csr_field.py` selects `direct_inst_weight` /
`direct_cited_inst_weight` when `run.omega == 1`, aliased as `inst_weight` /
`cited_inst_weight` in `_el` so block queries are unchanged.
Both columns have been in the edge list (and `flat_works`) since the original build.

### β — beta (unit self-reference exclusion, default 0)
- β=0: self-references included (baseline)
- β=1: exclude edges where `citer_source_idx == cited_source_idx`
  AND `citer_inst_idx == cited_inst_idx`

**Implementation**: `build_csr_field.py` appends
`WHERE NOT (citer_source_idx = cited_source_idx AND citer_inst_idx = cited_inst_idx)`
to the `_el` materialisation when `run.beta == 1`.
The edge-list file itself is unchanged; the filter is applied at CSR-build time.

### 🌐 bloc — country-group filter (default `''` = all countries)
Restricts the works corpus to works affiliated with institutions in a named country bloc.
Bloc → country code mapping is read from `data/bloc.xlsx` into `GlobalSettings.blocs`.

- `bloc=''`: no filter; all countries included (current behavior)
- `bloc='AU'`: Australia only
- `bloc='CIAA'`: China, India, America, Australia (`{AU, CN, IN, US}`)
- `bloc='OECDG20'`: union of OECD (38) and G20 (19 sovereign members), 46 countries total
- `bloc='OECDG20-CIA'`: OECDG20 minus `{CN, IN, US}` (43 countries)

**Semantics**: all-in — a work is included only if EVERY affiliated institution (in that
field+window) has a country_code in the bloc.  A single out-of-bloc collaborator excludes
the whole work.  Below-tau institutions still count for this test (they are checked in
the full flat_works scan before the tau filter is applied).

**Implementation**:
- `build_flat_works.py` — carries `country_code VARCHAR` from `institutions.country_code`
  through `_valid_inst` → `_iw` → parquet output.
- `build_edge_list_field.py` — `build_edge_list(..., bloc_codes=())`: when non-empty,
  materialises `_excl_works` (works with any out-of-bloc institution) then applies
  `work_idx NOT IN (SELECT work_idx FROM _excl_works)` before the tau filter.
- `run_area_bloc.py` / `run_field_bloc.py` — resolve `settings.blocs[run.bloc]` and pass to `build_edge_list`.
- Candidacy (`build_field_candidacy.py`) is NOT bloc-filtered; candidacy thresholds are
  global.  Bloc runs share the same candidacy parquets as the baseline run.

## ERA 2018 Emulation & ANZSRC FoR 2008 Evaluation (`pipeline/run_era2018.py`)

Emulates the Australian Research Council's Excellence in Research for Australia (ERA) 2018 evaluation:
- **Census Window**: `2011_2016` (6-year official reference window for ERA 2018 outputs).
- **Classification Standard**: ANZSRC Fields of Research 2008 (FoR 2008), resolved dynamically via
  `LarryCram/ResearchClassification` (`Resolver.resolve(..., "OAX", "FOR2008")`).
  - Covers all 22 Two-Digit Divisions (`01`–`22`) and 110 Four-Digit Groups reachable from the corpus.
- **Minimum Volume Thresholds & Alignment**:
  - `tau_u = 50 / 6` (~8.333/yr): exactly 50.0 weighted works across the 6-year window, directly mirroring
    the official ERA Low Volume Threshold (LVT = 50 apportioned research outputs). Australian HEPs with
    fewer than 50 works are flagged as `NA` (Low Volume), matching ARC convention.
  - `tau_s = 10.0/yr`: 60.0 weighted works across the 6-year window.
- **Multidisciplinary Source Whitelist**:
  - Flagship generalist journals (*Nature*, *Science*, *PNAS*, *PLOS ONE*, *Nature Communications*, etc.)
    derived from the official ERA 2018 Journal List (`FoR == 'MD'`) are tracked in `data/md_journal_whitelist.parquet`
    (708 matched OpenAlex sources).
  - In `build_edge_list_field.py`, whitelisted sources qualify under a relaxed threshold:
    `weighted_works >= 1.0` across the 6-year window.
  - This dynamically allocates generalist journals to every FoR where they published eligible research.
- **Data & Output Isolation**:
  All ERA 2018 data and rankings are isolated under `WORKING/era2018/` (baseline) and `WORKING/era2018_sentinel/` (sentinel model):
  - `candidacy/`: `subfield_source_cands_2011_2016.parquet`, `subfield_inst_cands_2011_2016.parquet`
  - `division/`: `rankings_div_{code}_2011_2016_{label}.parquet` and `_diag.json` (all 22 divisions)
  - `group/`: `rankings_grp_{code}_2011_2016_{label}.parquet` and `_diag.json` (all qualifying 4-digit groups)
  - `hep_reports/`: `era2018_{label}_au_hep_spectral_rankings.parquet` and `.csv` summarizing the 42 Australian HEPs.
  - `plots/`: hierarchical division and group facet visualisations in `WORKING/era2018/plots/` generated by `plot_era2018_generic.py`.
- **Sentinel (Exogenous) Citation Model ($\varepsilon = 1$)**:
  - Activated via `--sentinel` / `--epsilon` in `pipeline/run_era2018.py`.
  - In `build_edge_list_field.py`, `_add_epsilon_edges()` connects all citations between retained in-field works
    and external works in the global corpus through a dedicated sentinel node (node index `0`), ensuring cross-field
    prestige flows are captured in the Perron eigensolve.
  - Visualized via `analysis/plot_era2018_generic.py`: hierarchical division and group facets plotted on the baseline
    coordinate space ($x = \text{rank}_{2\text{d}}^{\text{baseline}}$) to preserve alignment with official ARC ERA outcomes,
    with with-sentinel scores marked as an asterisk (`*`) on each Australian institution's vertical drop line.

## ERA 2026 Emulation & ANZSRC FoR 2008 Evaluation (`pipeline/run_era2026.py`)

Emulates a modern "ERA 2026" evaluation using the spectral ranking bipartite engine:
- **Census Window**: `2020_2025` (6-year evaluation window: 2020 through 2025).
- **Classification Standard**: ANZSRC Fields of Research 2008 (FoR 2008), resolved dynamically via
  `LarryCram/ResearchClassification` (`Resolver.resolve(..., "OAX", "FOR2008")`).
  - Covers all 22 Two-Digit Divisions (`01`–`22`, yielding 550 Australian evaluations) and all reachable
    Four-Digit Groups (1,234 Australian evaluations), totaling 1,784 evaluations.
- **Minimum Volume Thresholds & Alignment**:
  - `tau_u = 50 / 6` (~8.333/yr): exactly 50.0 weighted works across the 6-year window, directly mirroring
    the official ERA Low Volume Threshold (LVT = 50 apportioned research outputs). Australian HEPs with
    fewer than 50 works are flagged as `NA` (Low Volume), matching ARC convention.
  - `tau_s = 10.0/yr`: 60.0 weighted works across the 6-year window.
- **Multidisciplinary Source Whitelist**:
  - Generalist journals in `data/md_journal_whitelist.parquet` qualify under a relaxed threshold:
    `weighted_works >= 1.0` across the 6-year window.
  - This dynamically allocates generalist journals to every FoR where they published eligible research.
- **Data & Output Isolation**:
  All ERA 2026 data and rankings are isolated under `WORKING/era2026/`:
  - `candidacy/`: `subfield_source_cands_2020_2025.parquet`, `subfield_inst_cands_2020_2025.parquet`
  - `division/`: `rankings_div_{code}_2020_2025_baseline.parquet` and `_diag.json`
  - `group/`: `rankings_grp_{code}_2020_2025_baseline.parquet` and `_diag.json`
  - `hep_reports/`: `era2026_au_hep_spectral_rankings.parquet` and `.csv` summarizing the Australian HEP evaluations.


## Researcher v-scores (`researchers/`)

Researcher-level alternative to the Stanford/Elsevier "top 2%" standardized citation metrics
database (Ioannidis et al.; v9, August 2026 update, zip in `data/UNTRACKED/`). Run on Oct26 only:
every script takes `--working`/`--openalex` (default `config.yaml`), so this checkout can stay on jul26.
Report: `latex/Researchers/`.

### Definitions
- **Eligible author**: ≥ 5 corpus works (`flat_works` 2000–2025) of type article / review /
  conference-paper, counted on OA `author_idx` from `compact/authorships` (Stanford's volume baseline).
  Scores use those works only.
- **Publication score** `pub_v` (per work): field-weighted mean of `work_v` (`build_work_v.py`) over the
  work's OA fields; field weight = Σ subfield weights of the work in that field.
- **Citer score** ⟨v⟩ (per work): mean over citing corpus works of their v, where a citing work's v =
  MAX `source_v` across fields (enclave convention). Citing works with no retained source are excluded.
  **Self-citation** = citing and cited work share ≥ 1 `author_idx` (Stanford definition).
  Single-year variant: citing works published in 2025 only.
- **Author scores**: weighted means over the author's works — full (weight 1) or fractional
  (weight 1/authors_count). `pubv_{full,frac}`; `cv_{full,frac}_{all,ns,25all,25ns}` over cited works only
  (`n_cited_*` gives the count). Ranks / within-field (`top_field_*`) / within-subfield (`top_sub_*`)
  fractions only for measures with ≥ 5 contributing works; `top_sub_* <= 0.02` is the top-2% analogue.

### Stages (all guard-wired; outputs in `WORKING/researchers/`)
| Script | Output |
|---|---|
| `build_author_works.py` | `author_works_2000_2025.parquet`, `author_volume_2000_2025.parquet` |
| `build_work_scores.py` | `work_scores_2000_2025_baseline.parquet`, `work_subfields_2000_2025.parquet` (self-citation join in 32 `cited_idx` buckets) |
| `build_author_scores.py` | `author_v_2000_2025_baseline.parquet` |
| `load_stanford.py` | `stanford/stanford_{career,singleyr}.parquet`, Table 2 thresholds (normalised column names: `nc`, `h`, `hm`, `c`, `*_ns`, `self_pct`, …) |
| `match_stanford.py` | `stanford_oa_match.parquet`, `stanford_match_audit_sample.csv` |
| `compare_stanford.py` | `latex/Researchers/{numbers.tex, researchers_numbers.json, tables/, figures/}` |

### Stanford → OA matching
Name-only (Stanford has no Scopus ID / ORCID). 347,131 persons (career ∪ single-year tables).
1. Name keys of eligible OA authors' authorship name variants (surname token, first initial, first
   token, middle initial) — cached at `WORKING/researchers/oa_name_keys.parquet` (~6 min to build;
   delete to rebuild).
2. DuckDB join: same surname key + initial, compatible first name, Stanford country among OA
   affiliation countries, |log h ratio| ≤ log 2.5 vs **career** h (single-year-only persons: paper-count
   ratio instead — single-year h counts 2025 citations only); keep the 5 closest in works + h per person.
3. pandas: OA canonical display_name must contain the Stanford surname and agree on given names
   (`name_quality`: concatenated full given names equal, or same first name when one side has no more
   full names; initials consistent; no prefix rule — Yanfei ≠ Yan). Initials-only agreement needs an
   institution hit (token Jaccard ≥ 0.5). Score = 3·inst + 1·middle initial + 1.5·name − 1.5·|log works
   ratio| − 1.5·|log h ratio|; `matched` needs margin ≥ 1 over the runner-up; double claims → `conflict`.
Result (2026-11-28): 261,826 matched; 80.9% of the career table, 74.8% of the single-year table;
hand audit of 100 random matches: 98 consistent, 2 unconfirmable common names. Keep DuckDB steps
scalar-only (no `list()` aggregates over the person×name join): earlier versions OOM-ed/swapped.

### Stanford → Scopus → OA linking (`scopus_link.py`)
Stanford persons come from Scopus profiles, so the Scopus author id is recovered and confirmed by
shared DOIs. Credentials and cache from `.env` (`sco_apikey`, `sco_insttoken`, `SCOPUS_CACHE_DIR`);
rate ≤ 6 requests/s; long runs under `systemd-run --user … --property=MemoryMax=…` (an out-of-memory
kill inside the VSCode cgroup takes the IDE down with it).
- **A** Author Search, grouped `AFFIL(k) AND (name OR …)` queries, canonical over the whole person list
  so the cache key is reproducible. Names are the name parser's plain ASCII forms (`bare()`: Gotzsche,
  Dabrowski — not NFKD + ASCII-ignore, which deletes ø/ł/æ/ı/ð/œ); mis-encoded Stanford text is repaired
  (`fix_text()`), an unrecoverable character becomes a `?` wildcard.
- **B** Scopus Search `AU-ID(x)`: the 10 newest DOIs (+ the oldest) per candidate — enough to confirm a
  link, not a full publication list.
- **C** DOIs → OA works → authorships. A paper "carries the name" under the loose rule
  (`names_agree_any_order`: extra given token, truncated first name, one-letter misspelling, swapped
  order, dotted initials), with or without an OA author id; the OA profile is chosen on the strict rule.
  Accepted when the best profile has ≥ 2 shared DOIs and the name is on ≥ half the DOIs found in OA;
  every OA profile carrying the name is kept in `member_ids` (OA splits). Name-checked in 64 candidate
  buckets (the unbucketed version needed 32 GB). `--resume` reuses A/B parquet; `--sample` writes `*_sample`.
- **D** one candidate per person (Scopus document count closest to Stanford's).
Result (2026-11-29): 340,842 / 347,131 linked (98.2%), 5,974 Scopus-only, 315 not found; agreement with
name matching where both link 95.3%. 7% of all OA Oct26 authorships have no author id (OA's own raw data).

### pybliometrics and the shared Scopus cache (`scopus_pyb.py`)
pybliometrics uses the cache shared with arc_grants and SmallProjects, `SCOPUS_CACHE_DIR/Scopus/<api>/…`
(the layout of arc_grants' `init_scopus()`; config written to `SCOPUS_CACHE_DIR/pybliometrics.cfg`
without credentials; all APIs capped at 6 requests/s). pybliometrics keys a search cache file on
`md5(query)` alone and treats it as the complete result set: only complete raw Author Search results
(19,349 queries) were converted (`--convert-author`, verified with downloads blocked); the partial
Scopus Search pages of stage B were not. GET queries are limited to ~60 `DOI("…")` clauses (414/413
beyond); the Scopus Search API also accepts POST (4,000 DOIs in one query), which pybliometrics does not use.

### DOI-set comparison and checks (`scopus_doi_sets.py`, `scopus_checks.py`)
For a stratified sample (single / split / OA-large / OA-small / random, 498 persons, 2026-11-29),
S = the person's full Scopus profile (pybliometrics, AU-ID, STANDARD view, cursor paging; 4 threads under
the shared 6/s throttle), O = DOIs of their OA cluster; S\O looked up in OA, O\S in Scopus (DOI
OR-queries, COMPLETE view for author ids). Findings:
- **Stanford anchor** (`scopus_checks.py`): Stanford's np counts every Scopus document of the profile;
  our profiles hold a median 1.03× np (IQR 1.00–1.08) and start in Stanford's first year. 37/498 links
  are "bizarre" (ratio outside 0.67–1.5 or first year off > 3): 1% of random persons, 20% of the OA-large
  stratum, almost all common Chinese names where linking chose another person.
- **Per-paper truth from ORCID works lists** (persons whose Scopus profile has an ORCID and whose record
  claims ≥ 60% of S∩O; 109 persons): only ~9% of O\S papers are claimed (articles alone ~10%) — OA
  clusters hold mostly other people's papers; trusting the Scopus profile is 91% accurate on them.
  S\O: 49% claimed (35% where OA gives the paper to another author id).
- **Work graph dropped**: arc_grants' graph (co-author / own institution / venue links, components, S∩O
  anchors) called most disputed papers the person's — 24–37% accuracy on O\S against 91% for the
  Scopus profile; arc_grants itself defers to the trusted Scopus profile for doubtful works.
- Scopus Search responses carry no X-RateLimit headers for this key + InstToken (no visible quota);
  Author Search reports its weekly quota.

### Full Scopus profiles (`scopus_profiles.py`)
DOI (and title) lists of linked persons' Scopus profiles → `WORKING/researchers/scopus/profiles/part_*.parquet`
(`au_id, eid, doi, year, subtype, title`; parts rebuilt from the cache on every run; the first run's parts,
without titles and including high-reliability links, kept in `profiles/run1_parts/`).
- **Which profiles**: `--skip-high-reliability` leaves out links with confidence 1, ≥ 8 of the sampled DOIs
  shared, agreement with name matching, one OA profile, OA works 0.5–2× Stanford's np and not conflated
  (121,182 persons): for them the full Scopus list adds ~4% of papers (5,000-person check), so the OA
  author is used as it stands. 214,088 profiles remain.
- **Queries**: cache first — arc_grants' full-record `AU-ID(x)`; then ours. Full STANDARD pages take
  ~5.7 s / 200 records, so ours restrict `field` (`dc:identifier,prism:doi,prism:coverDate,subtype` +
  `dc:title` since 2026-11-30; ~0.5 s per page). pybliometrics keys its cache on the query text alone and
  treats the file as complete, so restricted fetches use their own query text and never overwrite the
  full-record entries: `AU-ID(x) AND PUBYEAR > 1000` (no titles, first run) and `AU-ID(x) AND PUBYEAR > 1001`
  (titles). `PUBYEAR > 999` returns nothing (4-digit years only). Results read from the raw entries
  (pybliometrics' `.results` needs fields the restricted pages leave out).
- **Rate**: pybliometrics' throttle is not thread-safe (threads all pass its check before any logs a
  request); `scopus_pyb._thread_safe_throttle` spaces request starts evenly. Measured 2026-11-29/30:
  9, 8 and 7 requests/s draw 429s within seconds; 6/s with 8 workers a 429 every few minutes; 5.5/s with
  8 workers (or 6/s with 4 workers, which only reach ~4.5/s) none. A 429 pauses all workers (15 s, then
  60 s, …). Titles do not slow the pages.
- **Titles and missing DOIs** (6,813 full-record profiles): 7.1% of Scopus documents have no DOI (mostly
  conference papers and older articles); title + year ±1 + author name matches 59% of them to OA works
  (5% ambiguous), and 30% of documents whose DOI is not in OA — +4.4% of profile documents in all.
