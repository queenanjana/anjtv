"""[REQ-001] anjtv package layout."""

from pathlib import Path

import pytest

import anjtv

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.req("REQ-001")
def test_req001_package_has_version():
    assert anjtv.__version__.count(".") == 2


@pytest.mark.req("REQ-001")
def test_req001_fs42_licence_kept():
    assert "Mozilla Public License" in (ROOT / "LICENSE").read_text(encoding="utf-8")
