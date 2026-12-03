"""Verify the two condensed supplementary tables from rebuilt demographic results."""
import argparse
import csv
import re
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream))[1:]


def scenario(label):
    return "2019" if label == "2019 baseline" else re.search(r"\(([^)]+)\)$", label).group(1)


def verify(label, published, calculated):
    if published != calculated:
        raise ValueError(f"{label}: printed {published!r}, calculated {calculated!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=ROOT / "scenario/source_data")
    source = parser.parse_args().scenario
    tables = ROOT / "publication/tables"
    scores = rows(source / "Table_S4_NBS.csv")
    risks = rows(source / "Table_S6_PIF_by_group.csv")
    baseline = mean(float(v) for s, _, _, v in scores if s == "2019")
    for name, score, span, change in rows(tables / "Table_S4_summary.csv"):
        values = [float(v) for s, _, _, v in scores if s == scenario(name)]
        verify(name, len(values), 12)
        delta = mean(values) - baseline
        expected_change = "0.00" if scenario(name) == "2019" else f"{delta:+.2f}".replace("-", "−")
        verify(name, [score, span, change], [
            f"{mean(values):.2f}", f"{min(values):z.2f}–{max(values):.2f}", expected_change
        ])
    for name, *estimates in rows(tables / "Table_S6_summary.csv"):
        for disease, printed in zip(("CHD", "Stroke", "Colorectal cancer", "Type 2 diabetes"), estimates, strict=True):
            values = [float(v) for s, _, _, d, v in risks if s == scenario(name) and d == disease]
            verify(f"{name} {disease}", len(values), 12)
            verify(f"{name} {disease}", printed, f"{mean(values):.2f} ({min(values):z.2f}–{max(values):.2f})")
    print("Verified Table S4 and Table S6 summaries against all underlying groups.")


if __name__ == "__main__":
    main()
