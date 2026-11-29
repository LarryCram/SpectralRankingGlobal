"""
ERA 2018 journal-list assignment: journal codes vs crosswalk fallback.

Three works in 2012, one institution:
  W1 in source S1, an ERA-listed journal coded 0801 (4-digit)     → 0801 / 08
  W2 in source S2, an ERA journal coded MD                         → crosswalk only
  W3 in source S3, not on the list (e.g. a conference)             → crosswalk only
W2 and W3 sit in OpenAlex subfield 1702, which the crosswalk maps to group 0802.

fallback=True  (method "journal"):      all three works are assigned.
fallback=False (method "journal_only"): only W1 is assigned.
"""

import sys
from pathlib import Path

import duckdb
import openpyxl

sys.path.insert(0, str(Path(__file__).parent.parent))

from era_journal_assign import build_journal_tables


def _era_xlsx(path: Path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'ERA 2018 Journal List'
    ws.append(['ERA ID', 'Title', 'x', 'FoR1', 'x', 'FoR2', 'x', 'FoR3', 'x',
               'ISSN1', 'ISSN2', 'ISSN3', 'ISSN4', 'ISSN5', 'ISSN6', 'ISSN7'])
    ws.append([1, 'Journal One', None, '0801', None, None, None, None, None, '1111-1111'])
    ws.append([2, 'Mega Journal', None, 'MD', None, None, None, None, None, '2222-2222'])
    wb.save(path)


def _build(tmp_path, fallback):
    db = duckdb.connect()
    db.execute("""
        CREATE TABLE fw AS FROM (VALUES
            (1, 2012, 101, 201, 'AU', 1.0, 1.0, 1701, 1.0),
            (2, 2012, 102, 201, 'AU', 1.0, 1.0, 1702, 1.0),
            (3, 2012, 103, 201, 'AU', 1.0, 1.0, 1702, 1.0)
        ) t(work_idx, publication_year, source_idx, institution_idx, country_code,
            inst_weight, direct_inst_weight, subfield_idx, field_weight)
    """)
    fw = str(tmp_path / 'fw.parquet'); db.execute(f"COPY fw TO '{fw}'")
    src = str(tmp_path / 'sources.parquet')
    db.execute(f"""COPY (FROM (VALUES (101, 'Journal One', ['1111-1111'], '1111-1111'),
                                      (102, 'Mega Journal', ['2222-2222'], '2222-2222'),
                                      (103, 'Some Conference', NULL, NULL))
                        t(source_idx, display_name, issn, issn_l)) TO '{src}'""")
    xlsx = tmp_path / 'era.xlsx'; _era_xlsx(xlsx)
    out = tmp_path / ('fb' if fallback else 'nofb')
    paths = build_journal_tables(db, fw, xlsx, src, {1701: '0801', 1702: '0802'},
                                 out, 2011, 2016, '2011_2016', fallback=fallback)
    res = {}
    for level, (fw_out, _, _) in paths.items():
        res[level] = sorted(db.execute(
            f"SELECT work_idx, subfield_name, field_weight FROM '{fw_out}' ORDER BY 1, 2").fetchall())
    return res


def test_fallback_assigns_md_and_unlisted_by_crosswalk(tmp_path):
    r = _build(tmp_path, fallback=True)
    assert r['group'] == [(1, '0801', 1.0), (2, '0802', 1.0), (3, '0802', 1.0)]
    assert r['division'] == [(1, '08', 1.0), (2, '08', 1.0), (3, '08', 1.0)]


def test_journal_only_keeps_listed_journals_only(tmp_path):
    r = _build(tmp_path, fallback=False)
    assert r['group'] == [(1, '0801', 1.0)]
    assert r['division'] == [(1, '08', 1.0)]


def test_conference_list_from_submitted_papers(tmp_path):
    """S3 (a conference) hosted an ERA-submitted paper → listed, coded by its crosswalk groups;
    S4 (a repository) also hosted one but is not a conference source → not listed."""
    from era_journal_assign import conference_codes
    db = duckdb.connect()
    fw = str(tmp_path / 'fw.parquet')
    db.execute(f"""COPY (FROM (VALUES
            (3, 2012, 103, 1702, 1.0), (5, 2013, 103, 1702, 1.0), (6, 2013, 103, 1701, 0.5),
            (6, 2013, 103, 1703, 0.5), (7, 2012, 104, 1702, 1.0))
        t(work_idx, publication_year, source_idx, subfield_idx, field_weight)) TO '{fw}'""")
    works = str(tmp_path / 'works.parquet')
    db.execute(f"COPY (FROM (VALUES (3, 103), (5, 103), (6, 103), (7, 104)) t(work_idx, source_id)) TO '{works}'")
    src = str(tmp_path / 'sources.parquet')
    db.execute(f"COPY (FROM (VALUES (103, 'conference'), (104, 'repository')) t(source_idx, type)) TO '{src}'")
    sub = str(tmp_path / 'sub.parquet')
    db.execute(f"COPY (FROM (VALUES (3), (7)) t(work_idx)) TO '{sub}'")
    c = conference_codes(db, sub, works, src, fw, {1701: '0801', 1702: '0802', 1703: '0803'},
                         set(), 2011, 2016, min_share=0.2)
    # S3 output: 0802 = 2.0 of 3.0 (0.67), 0801 = 0.5 (0.17), 0803 = 0.5 (0.17) → only 0802 passes 0.2
    assert c[['source_idx', 'code', 'share']].values.tolist() == [[103, '0802', 1.0]]
    assert c.era_id.tolist() == [-103]


def test_book_series_gets_division_codes(tmp_path):
    """A book series (many conferences) is coded at two digits: 0801/0802/0803 all fall in 08."""
    from era_journal_assign import conference_codes
    db = duckdb.connect()
    fw = str(tmp_path / 'fw.parquet')
    db.execute(f"""COPY (FROM (VALUES (3, 2012, 105, 1701, 1.0), (5, 2013, 105, 1702, 1.0),
                                  (6, 2013, 105, 1703, 1.0))
        t(work_idx, publication_year, source_idx, subfield_idx, field_weight)) TO '{fw}'""")
    works = str(tmp_path / 'works.parquet')
    db.execute(f"COPY (FROM (VALUES (3, 105)) t(work_idx, source_id)) TO '{works}'")
    src = str(tmp_path / 'sources.parquet')
    db.execute(f"COPY (FROM (VALUES (105, 'book series')) t(source_idx, type)) TO '{src}'")
    sub = str(tmp_path / 'sub.parquet')
    db.execute(f"COPY (FROM (VALUES (3)) t(work_idx)) TO '{sub}'")
    c = conference_codes(db, sub, works, src, fw, {1701: '0801', 1702: '0802', 1703: '0803'},
                         set(), 2011, 2016)
    assert c[['source_idx', 'code', 'share']].values.tolist() == [[105, '08', 1.0]]
