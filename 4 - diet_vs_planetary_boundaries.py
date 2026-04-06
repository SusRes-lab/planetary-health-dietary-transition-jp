"""
Compare diet-related environmental footprints against per-capita planetary
boundary thresholds.

This script assumes that group-level per-capita daily impacts of diets have
already been computed for several environmental dimensions (e.g. GHG, water,
land use, eutrophication, acidification). It then:

    1. Aggregates impacts across food categories for each demographic group.
    2. Compares group-level impacts to predefined per-capita-per-day
       planetary boundary thresholds.
    3. Computes, for each group and metric:
         - Absolute impact,
         - Boundary value,
         - Impact / Boundary ratio,
         - Overshoot (max(ratio - 1, 0)).
    4. Exports both a wide-format table (one row per group) and a long-format
       table (one row per group–metric pair) for further analysis or plotting.

All paths and thresholds are configurable below.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------
# File and column configuration (adapt to your project)
# ---------------------------------------------------------------------

# Input: group × category impacts, e.g. from a previous script
# expected columns include:
#   - COL_GENDER, COL_AGE_BAND (group identifiers)
#   - COL_CATEGORY (food category; will be summed over)
#   - "Impact_<Metric>" for each metric in METRICS
INPUT_CSV = Path("outputs") / "group_category_impacts.csv"

# Output: two CSVs
OUT_WIDE_CSV = Path("outputs") / "group_impacts_vs_boundaries_wide.csv"
OUT_LONG_CSV = Path("outputs") / "group_impacts_vs_boundaries_long.csv"

# Group identifier columns to preserve (you can add/remove as needed)
COL_GENDER = "Gender"
COL_AGE_BAND = "AgeBand"
COL_CATEGORY = "Category"  # used only for aggregation

GROUP_COLS: list[str] = [COL_GENDER, COL_AGE_BAND]

# Environmental metrics to process and their column names
# These metric names should match the suffix in "Impact_<Metric>"
METRICS: list[str] = ["GHG", "Water", "Land", "Eutrophication", "Acidification"]

# ---------------------------------------------------------------------
# Planetary boundary thresholds (per-capita per-day values)
# ---------------------------------------------------------------------
# IMPORTANT:
#   Replace the placeholder values below with the thresholds actually used
#   in your study (e.g. kg CO2-eq cap⁻¹ d⁻¹, m³ water cap⁻¹ d⁻¹, etc.).
#   All units must be consistent with the corresponding Impact_* columns.

PLANETARY_BOUNDARIES_PER_DAY: dict[str, float] = {
    "GHG": 2.5,             # example: kg CO2-eq per cap per day (placeholder)
    "Water": 0.5,           # example: m3 per cap per day (placeholder)
    "Land": 4.0,            # example: m2·year per cap per day (placeholder)
    "Eutrophication": 0.0016,  # example: kg P-PO4-eq per cap per day (placeholder)
    "Acidification": 0.007,    # example: kg SO2-eq per cap per day (placeholder)
}


# =====================================================================
# Core functions
# =====================================================================

def load_group_category_impacts(path: Path) -> pd.DataFrame:
    """
    Load group × category impact data.

    Expected minimal columns:
        - GROUP_COLS (e.g. Gender, AgeBand)
        - COL_CATEGORY
        - "Impact_<Metric>" for each metric in METRICS
    """
    df = pd.read_csv(path)
    missing_group = [c for c in GROUP_COLS if c not in df.columns]
    if missing_group:
        raise ValueError(
            f"Input file is missing group columns: {missing_group}. "
            f"Please check GROUP_COLS and the input CSV."
        )

    if COL_CATEGORY not in df.columns:
        raise ValueError(
            f"Input file must contain a '{COL_CATEGORY}' column for food category."
        )

    missing_impact_cols = [
        f"Impact_{m}" for m in METRICS if f"Impact_{m}" not in df.columns
    ]
    if missing_impact_cols:
        raise ValueError(
            f"Input file is missing impact columns: {missing_impact_cols}. "
            "Make sure METRICS and input CSV are consistent."
        )

    return df


def aggregate_impacts_per_group(
    df: pd.DataFrame,
    metrics: Sequence[str],
) -> pd.DataFrame:
    """
    Sum impacts across categories for each demographic group.

    Returns a DataFrame with one row per unique combination of GROUP_COLS.
    """
    impact_cols = [f"Impact_{m}" for m in metrics]
    group_cols = list(GROUP_COLS)

    df_grouped = (
        df[group_cols + impact_cols]
        .groupby(group_cols, dropna=False)
        .sum()
        .reset_index()
    )
    return df_grouped


def compare_to_boundaries(
    df_group: pd.DataFrame,
    metrics: Sequence[str],
    pb_per_day: dict[str, float],
) -> pd.DataFrame:
    """
    For each group and metric, compute ratio to planetary boundary and overshoot.

    Adds the following columns per metric:
        - "<Metric>_Boundary"       : planetary boundary value
        - "<Metric>_PB_ratio"       : Impact_<Metric> / Boundary
        - "<Metric>_PB_overshoot"   : max(ratio - 1, 0)
    """
    out = df_group.copy()

    for metric in metrics:
        impact_col = f"Impact_{metric}"
        if metric not in pb_per_day:
            raise ValueError(
                f"Planetary boundary for metric '{metric}' not provided in "
                "pb_per_day."
            )
        boundary = float(pb_per_day[metric])
        if boundary <= 0:
            raise ValueError(
                f"Planetary boundary for metric '{metric}' must be positive, "
                f"got {boundary}."
            )

        boundary_col = f"{metric}_Boundary"
        ratio_col = f"{metric}_PB_ratio"
        overshoot_col = f"{metric}_PB_overshoot"

        out[boundary_col] = boundary
        out[ratio_col] = out[impact_col] / boundary
        with np.errstate(invalid="ignore"):
            out[overshoot_col] = np.clip(out[ratio_col] - 1.0, a_min=0.0, a_max=None)

    return out


def to_long_format(
    df_wide: pd.DataFrame,
    metrics: Sequence[str],
) -> pd.DataFrame:
    """
    Convert wide-format group-level results into long format.

    The long-format table has one row per group–metric pair with columns:
        - GROUP_COLS
        - "Metric"
        - "Impact"
        - "Boundary"
        - "PB_ratio"
        - "PB_overshoot"
    """
    records: list[dict] = []

    for _, row in df_wide.iterrows():
        group_info = {col: row[col] for col in GROUP_COLS}
        for metric in metrics:
            impact_col = f"Impact_{metric}"
            boundary_col = f"{metric}_Boundary"
            ratio_col = f"{metric}_PB_ratio"
            overshoot_col = f"{metric}_PB_overshoot"

            rec = dict(group_info)
            rec["Metric"] = metric
            rec["Impact"] = float(row[impact_col])
            rec["Boundary"] = float(row[boundary_col])
            rec["PB_ratio"] = float(row[ratio_col])
            rec["PB_overshoot"] = float(row[overshoot_col])
            records.append(rec)

    return pd.DataFrame.from_records(records)


# =====================================================================
# Main
# =====================================================================

def main() -> None:
    # Ensure output directory exists
    OUT_WIDE_CSV.parent.mkdir(parents=True, exist_ok=True)

    # 1) Load group × category impacts
    df = load_group_category_impacts(INPUT_CSV)

    # 2) Aggregate to group-level total diet impacts
    df_group = aggregate_impacts_per_group(df, metrics=METRICS)

    # 3) Compare to planetary boundaries
    df_wide = compare_to_boundaries(
    df_group,
    metrics=METRICS,
    pb_per_day=PLANETARY_BOUNDARIES_PER_DAY,
    )

    # 4) Convert to long format for plotting or further analysis
    df_long = to_long_format(df_wide, metrics=METRICS)

    # 5) Save
    df_wide.to_csv(OUT_WIDE_CSV, index=False)
    df_long.to_csv(OUT_LONG_CSV, index=False)

    print(f"Saved wide-format results to: {OUT_WIDE_CSV}")
    print(f"Saved long-format results to: {OUT_LONG_CSV}")


if __name__ == "__main__":
    main()