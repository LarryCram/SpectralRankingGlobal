"""Tests for researchers/scopus_work_graph.py: the arc_grants work-graph rules as adapted here."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from researchers.scopus_link import pn
from researchers.scopus_work_graph import (components, core_of, classify, person_graph,
                                           HYPER_AUTHORS)


def test_components_union_and_singleton_features():
    # 10-11 share a co-author, 11-12 an institution; 20-21 share a venue; 30 has a feature of its own
    feats = [(10, ("a", 7)), (11, ("a", 7)), (11, ("i", 500)), (12, ("i", 500)),
             (20, ("v", 9)), (21, ("v", 9)), (30, ("a", 99))]
    c = components([10, 11, 12, 20, 21, 30], feats)
    assert c == {10: 10, 11: 10, 12: 10, 20: 20, 21: 20, 30: 30}


def test_components_chain_merges_to_smallest_label():
    # a chain built in an order that needs re-rooting: 40-41, 30-31, then 31-41 joins them
    feats = [(40, ("a", 1)), (41, ("a", 1)), (30, ("a", 2)), (31, ("a", 2)), (31, ("a", 3)), (41, ("a", 3))]
    c = components([30, 31, 40, 41], feats)
    assert set(c.values()) == {30}


def test_core_prefers_anchors_then_size():
    comp = {1: 1, 2: 1, 3: 1, 10: 10, 11: 10}          # component 1 larger, component 10 anchored
    assert core_of(comp, anchors={10}) == 10
    assert core_of(comp, anchors=set()) == 1
    assert core_of({}, set()) is None


def test_classify_person_namesake_fits_unsure():
    # core: works 1-4 (field 17, 2010-2015, anchored); a big unanchored component 20-25 in field 30,
    # same years (namesake); a big unanchored component 40-44 in the core's field (unsure: maybe the
    # person); isolated 50 in field 17 (fits), 60 in field 30 (unsure), 70 in field 17 but 1980 (unsure)
    comp = {w: 1 for w in (1, 2, 3, 4)}
    comp.update({w: 20 for w in range(20, 26)})
    comp.update({w: 40 for w in range(40, 45)})
    comp.update({50: 50, 60: 60, 70: 70, 80: 80})
    year = {w: 2010 + (w % 6) for w in comp}
    year.update({1: 2008, 2: 2011, 3: 2014, 4: 2017})     # core active years p10-p90: 2009-2016
    year[70] = 1980
    field = {w: 17 for w in comp}
    field.update({w: 30 for w in range(20, 26)})
    field[60] = 30
    anchors = {1, 2, 80}                                  # 80 is anchored on its own
    core = core_of(comp, anchors)
    assert core == 1
    v = {w: classify(w, comp, core, anchors, year, field) for w in (3, 21, 41, 50, 60, 70, 80)}
    assert v == {3: "person", 21: "namesake", 41: "unsure", 50: "fits", 60: "unsure", 70: "unsure",
                 80: "person"}


def test_person_graph_own_authorship_hyperauthor_and_venue():
    # person "Smith, Jane" with OpenAlex id 1; papers a..e
    #  a, b share co-author 7 (both small)                         → joined
    #  c is a 60-author paper sharing co-author 7 with a           → not joined by co-author
    #  d shares the person's institution 500 with b, where the person's authorship has no id but the name
    #  e shares only a mega venue with a                           → not joined
    name = pn("Smith, Jane")
    w_of = {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5}
    au = pd.DataFrame([
        (1, 1, "Jane Smith", None), (1, 7, "Bob Ng", None),
        (2, 1, "Jane Smith", 500), (2, 7, "Bob Ng", None),
        (3, 1, "Jane Smith", None), (3, 7, "Bob Ng", None),
        (4, None, "J. Smith", 500), (4, 8, "Ann Lee", None),
        (5, 1, "Jane Smith", None)], columns=["work_idx", "author_idx", "author_name", "institution_idx"])
    au["author_idx"] = au.author_idx.astype("Int64")
    au_by = {k: g for k, g in au.groupby("work_idx")}
    wauth = {1: 3, 2: 3, 3: HYPER_AUTHORS + 10, 4: 2, 5: 1}
    wsrc = {1: 900, 5: 900}
    rows = person_graph(0, S={"a", "b", "c", "d"}, O={"a", "b", "e"}, own_all={1}, name=name, w_of=w_of,
                        au_by_work=au_by, wauth=wauth, wsrc=wsrc, venue_ok=set(), year={}, field={})
    comp = {r["doi"]: r["component"] for r in rows}
    assert comp["a"] == comp["b"] == comp["d"] == 1
    assert comp["c"] == 3 and comp["e"] == 5
    v = {r["doi"]: r["verdict"] for r in rows}
    assert v["d"] == "person" and v["c"] == "fits" and v["e"] == "fits"
    # with the venue allowed, e joins the core through it
    rows = person_graph(0, S={"a", "b", "c", "d"}, O={"a", "b", "e"}, own_all={1}, name=name, w_of=w_of,
                        au_by_work=au_by, wauth=wauth, wsrc=wsrc, venue_ok={900}, year={}, field={})
    assert {r["doi"]: r["component"] for r in rows}["e"] == 1
