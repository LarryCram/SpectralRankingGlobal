"""Tests for researchers/scopus_checks.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from researchers.scopus_checks import norm_orcid


def test_norm_orcid_formats():
    assert norm_orcid("https://orcid.org/0000-0002-4700-6325") == "0000-0002-4700-6325"
    assert norm_orcid("[0000-0001-5678-536x]") == "0000-0001-5678-536X"
    assert norm_orcid(None) is None and norm_orcid("") is None
