"""The Power BI project must match the tables the pipeline writes."""
import importlib.util
import re
from pathlib import Path

import pandas as pd
import pytest

import dashboard

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_dashboard", ROOT / "build_dashboard.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


@pytest.mark.parametrize("table", B.TABLES)
def test_columns_match_the_csv(table):
    csv, _ = B.TABLES[table]
    have = pd.read_csv(ROOT / "outputs" / "dashboard" / f"{csv}.csv", nrows=1).columns
    missing = {raw for raw, _ in B.COLUMNS[table].values()} - set(have)
    assert not missing


def test_measures_refer_to_things_that_exist():
    for name, dax, *_ in B.MEASURES:
        for quoted, plain, column in re.findall(r"(?:'([^']+)'|\b([A-Z][a-z]+))\[([^\]@]+)\]", dax):
            table = quoted or plain
            assert column in B.COLUMNS[table], (name, table, column)
        for ref in re.findall(r"(?<![\w'])\[([^\]@]+)\]", dax):
            assert ref in B.MEASURE or ref == "Stage", (name, ref)


def test_charts_and_slicers_have_alt_text():
    for *_, page in B.PAGES:
        for v in page()[0]:
            if v["visual"]["visualType"] != "textbox":
                assert "general" in v["visual"]["visualContainerObjects"], v["visual"]["visualType"]


def test_wording():
    assert [dashboard.nth(n) for n in (1, 2, 3, 4, 11, 12, 21, 30)] == ["1st", "2nd", "3rd", "4th", "11th", "12th", "21st", "30th"]
    assert dashboard.pct(.999) == ">99%" and dashboard.pct(.001) == "<1%" and dashboard.pct(.634) == "63%"
