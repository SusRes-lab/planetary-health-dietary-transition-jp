"""
Diet environmental footprints and quantity–structure decomposition.

This script links individual-level (or group-level) food consumption data
to LCI factors, computes environmental footprints for multiple impact
categories, aggregates them by demographic group and food category, and
performs a simple decomposition of group-level impacts into quantity and
structure effects.

Inputs (to be adapted by the user):
    - CONSUMPTION_FILE: Excel file with food consumption records.
    - LCI_FILE: Excel file with per-kg environmental intensities.

Outputs:
    - outputs/group_category_impacts.csv
    - outputs/decomposition_impacts.csv
"""

from pathlib import Path
import pandas as pd
import numpy as np

# ---------------------------------------------------------------------
# File paths (adapt to your project structure)
# ---------------------------------------------------------------------
DATA_DIR = Path("data")
LCI_FILE = DATA_DIR / "lci_factors.xlsx"
CONSUMPTION_FILE = DATA_DIR / "consumption_by_food.xlsx"
OUTPUT_DIR = Path("outputs")

CONSUMPTION_SHEET = "Combined"  # sheet name in the consumption file
LCI_SHEET = None                # use default sheet if None

# ---------------------------------------------------------------------
# Column names in the consumption file (adapt to your data)
# ---------------------------------------------------------------------
COL_GENDER = "Gender"
COL_AGE_BIN = "AgeBin"      # detailed age bins, e.g. "20-29", "30-39", ...
COL_AGE_BAND = "AgeBand"    # optional pre-defined life-course groups
COL_CATEGORY = "Category"   # food category name (e.g. "Meat", "Vegetables")
COL_FOOD = "Food"           # food item name (not required for this script)
COL_CONS_G = "Consumption_g"  # daily intake in grams
COL_LCI_CODE = "LCI_code"     # code used to link to LCI_FILE

# Column name in the LCI file that matches COL_LCI_CODE
LCI_CODE_COL = "LCI_code"

# ---------------------------------------------------------------------
# Environmental metrics and corresponding column names in the LCI file
# (adapt the right-hand side to your LCI column names)
# ---------------------------------------------------------------------
METRIC_COLUMN_MAP = {
    "GHG": "GHG_kgCO2e",
    "Water": "Water_m3",
    "Land": "LandUse_m2a",
    "Eutrophication": "Eutrophication_kgPO4e",
    "Acidification": "Acidification_kgSO2e",
}


# =====================================================================
# I/O helpers
# =====================================================================
def load_consumption(path: Path, sheet: str | None = None) -> pd.DataFrame:
    """Load individual-level (or group-level) food consumption data."""
    if sheet is None:
        return pd.read_excel(path)
    return pd.read_excel(path, sheet_name=sheet)


def load_lci_factors(path: Path, sheet: str | None = None) -> pd.DataFrame:
    """Load LCI factors and set the LCI code as index."""
    if sheet is None:
        df = pd.read_excel(path)
    else:
        df = pd.read_excel(path, sheet_name=sheet)
    if LCI_CODE_COL not in df.columns:
        raise ValueError(f"LCI file must contain a '{LCI_CODE_COL}' column.")
    df = df.set_index(LCI_CODE_COL)
    return df


# =====================================================================
# Pre-processing
# =====================================================================
def ensure_age_band(df: pd.DataFrame) -> pd.DataFrame:
    """
    Ensure an AgeBand column exists, using AgeBin to derive it if needed.

    Default mapping:
        20–29, 30–39 -> "Young"
        40–49, 50–59 -> "Mid-age"
        60–69, Over 70, 70+ -> "Elderly"
    """
    if COL_AGE_BAND in df.columns:
        return df
    if COL_AGE_BIN not in df.columns:
        raise ValueError(
            f"Neither '{COL_AGE_BAND}' nor '{COL_AGE_BIN}' is present in the "
            "consumption data."
        )

    def map_age_bin_to_band(age_bin: str) -> str:
        if isinstance(age_bin, str):
            if age_bin in ("20-29", "30-39"):
                return "Young"
            if age_bin in ("40-49", "50-59"):
                return "Mid-age"
            if age_bin in ("60-69", "Over 70", "70+"):
                return "Elderly"
        return "Other"

    out = df.copy()
    out[COL_AGE_BAND] = out[COL_AGE_BIN].apply(map_age_bin_to_band)
    return out


def adjust_grams(df: pd.DataFrame) -> pd.DataFrame:
    """
    Return a copy of df with an 'Adjusted_g' column for cooked/raw adjustment.

    By default, this function returns the original grams unchanged. If needed,
    users can modify this function to implement food-specific conversion rules
    (e.g. dividing rice and noodles by cooked/raw ratios).
    """
    if COL_CONS_G not in df.columns:
        raise ValueError(f"Consumption file must contain a '{COL_CONS_G}' column.")
    out = df.copy()
    out["Adjusted_g"] = out[COL_CONS_G].astype(float)
    return out


# =====================================================================
# Impact calculation
# =====================================================================
def attach_lci_intensities(
    df: pd.DataFrame,
    lci: pd.DataFrame,
    metric_column_map: dict[str, str],
) -> pd.DataFrame:
    """
    Attach LCI factors for each environmental metric and compute impacts.

    For each row, this function multiplies Adjusted_g (in grams) by the
    per-kilogram LCI factor to obtain an impact in the same unit as the LCI
    column (e.g. kg CO2 eq).
    """
    if COL_LCI_CODE not in df.columns:
        raise ValueError(f"Consumption file must contain a '{COL_LCI_CODE}' column.")
    if "Adjusted_g" not in df.columns:
        raise ValueError("'Adjusted_g' column not found. Run adjust_grams() first.")

    out = df.copy()
    for metric, col_name in metric_column_map.items():
        if col_name not in lci.columns:
            raise ValueError(
                f"LCI factors file must contain a '{col_name}' column for metric "
                f"'{metric}'."
            )
        factors = lci[col_name]
        factor_series = out[COL_LCI_CODE].map(factors)
        out[f"Impact_{metric}"] = out["Adjusted_g"] / 1000.0 * factor_series
    return out


def aggregate_by_group_and_category(
    df: pd.DataFrame, metrics: list[str]
) -> pd.DataFrame:
    """Aggregate grams and impacts by gender, age band, and food category."""
    required_cols = [COL_GENDER, COL_AGE_BAND, COL_CATEGORY, "Adjusted_g"]
    for metric in metrics:
        required_cols.append(f"Impact_{metric}")
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns for aggregation: {missing}")

    group_cols = [COL_GENDER, COL_AGE_BAND, COL_CATEGORY]
    agg_dict = {"Adjusted_g": "sum"}
    for metric in metrics:
        agg_dict[f"Impact_{metric}"] = "sum"

    grouped = (
        df[required_cols]
        .groupby(group_cols, dropna=False)
        .agg(agg_dict)
        .reset_index()
        .rename(columns={"Adjusted_g": "Total_g"})
    )
    return grouped


def compute_category_intensities(
    df_grouped: pd.DataFrame, metrics: list[str]
) -> dict[str, pd.Series]:
    """
    Compute mean impact per gram for each category and metric.

    Returns a dict mapping metric -> pd.Series indexed by Category.
    """
    if "Total_g" not in df_grouped.columns:
        raise ValueError("'Total_g' column not found in grouped data.")

    intensities: dict[str, pd.Series] = {}
    for metric in metrics:
        impact_col = f"Impact_{metric}"
        if impact_col not in df_grouped.columns:
            raise ValueError(f"Grouped data must contain '{impact_col}'.")

        cat_sum = (
            df_grouped.groupby(COL_CATEGORY, dropna=False)[["Total_g", impact_col]].sum()
        )
        with np.errstate(divide="ignore", invalid="ignore"):
            cat_intensity = cat_sum[impact_col] / cat_sum["Total_g"]
        cat_intensity = cat_intensity.replace([np.inf, -np.inf], np.nan)
        intensities[metric] = cat_intensity
    return intensities


# =====================================================================
# Quantity–structure decomposition
# =====================================================================
def decompose_quantity_structure(
    df_grouped: pd.DataFrame,
    category_intensities: dict[str, pd.Series],
    metrics: list[str],
    reference_gender: str,
    reference_ageband: str,
) -> pd.DataFrame:
    """
    Decompose group-level impacts into quantity and structure effects.

    For each (gender, age band) and metric, this function computes:
        - Actual impact (using observed grams and observed impacts),
        - Structure-only counterfactual (group's total grams with reference
          category shares),
        - Quantity-only counterfactual (reference total grams with group's
          category shares).

    The decomposition assumes fixed category-level impact intensities
    (category_intensities), so differences are attributed to changes in
    total intake and dietary composition.
    """
    required_cols = [COL_GENDER, COL_AGE_BAND, COL_CATEGORY, "Total_g"]
    for metric in metrics:
        required_cols.append(f"Impact_{metric}")
    missing = [c for c in required_cols if c not in df_grouped.columns]
    if missing:
        raise ValueError(f"Missing required columns in grouped data: {missing}")

    df_grouped = df_grouped.copy()

    # All categories used in the decomposition
    all_categories = sorted(df_grouped[COL_CATEGORY].dropna().unique())

    # Reference group totals and shares
    ref_mask = (
        (df_grouped[COL_GENDER] == reference_gender)
        & (df_grouped[COL_AGE_BAND] == reference_ageband)
    )
    ref_group = df_grouped[ref_mask]
    if ref_group.empty:
        raise ValueError(
            f"Reference group ({reference_gender}, {reference_ageband}) not found."
        )

    ref_totals_by_cat = ref_group.set_index(COL_CATEGORY)["Total_g"].reindex(
        all_categories, fill_value=0.0
    )
    ref_total_g = ref_totals_by_cat.sum()
    if ref_total_g <= 0:
        raise ValueError("Reference group has zero total grams; cannot decompose.")

    ref_shares = ref_totals_by_cat / ref_total_g

    records: list[dict] = []

    # Iterate over each group
    group_keys = df_grouped[[COL_GENDER, COL_AGE_BAND]].drop_duplicates()

    for _, g_row in group_keys.iterrows():
        g_gender = g_row[COL_GENDER]
        g_ageband = g_row[COL_AGE_BAND]

        mask = (
            (df_grouped[COL_GENDER] == g_gender)
            & (df_grouped[COL_AGE_BAND] == g_ageband)
        )
        g_data = df_grouped[mask]
        totals_by_cat = g_data.set_index(COL_CATEGORY)["Total_g"].reindex(
            all_categories, fill_value=0.0
        )
        g_total_g = totals_by_cat.sum()
        if g_total_g <= 0:
            # Skip groups with no consumption
            continue

        g_shares = totals_by_cat / g_total_g

        # Actual impacts by metric
        actual_impacts = {}
        for metric in metrics:
            impact_col = f"Impact_{metric}"
            actual_impacts[metric] = g_data[impact_col].sum()

        # Counterfactuals
        for metric in metrics:
            intensity = category_intensities[metric].reindex(all_categories)
            intensity = intensity.fillna(0.0)

            # Structure-only: group's total grams, reference shares
            struct_only = float((g_total_g * ref_shares * intensity).sum())

            # Quantity-only: reference total grams, group's shares
            qty_only = float((ref_total_g * g_shares * intensity).sum())

            records.append(
                {
                    COL_GENDER: g_gender,
                    COL_AGE_BAND: g_ageband,
                    "Metric": metric,
                    "Scenario": "Actual",
                    "Impact": float(actual_impacts[metric]),
                }
            )
            records.append(
                {
                    COL_GENDER: g_gender,
                    COL_AGE_BAND: g_ageband,
                    "Metric": metric,
                    "Scenario": "Structure_only",
                    "Impact": struct_only,
                }
            )
            records.append(
                {
                    COL_GENDER: g_gender,
                    COL_AGE_BAND: g_ageband,
                    "Metric": metric,
                    "Scenario": "Quantity_only",
                    "Impact": qty_only,
                }
            )

    return pd.DataFrame.from_records(records)


# =====================================================================
# Main entry point
# =====================================================================
def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Load and prepare consumption data
    consumption = load_consumption(CONSUMPTION_FILE, sheet=CONSUMPTION_SHEET)
    consumption = ensure_age_band(consumption)
    consumption = adjust_grams(consumption)

    # Load LCI factors
    lci = load_lci_factors(LCI_FILE, sheet=LCI_SHEET)
    metrics = list(METRIC_COLUMN_MAP.keys())

    # Attach impacts
    consumption_with_impacts = attach_lci_intensities(
        consumption,
        lci,
        metric_column_map=METRIC_COLUMN_MAP,
    )

    # Aggregate by gender × age band × food category
    grouped = aggregate_by_group_and_category(consumption_with_impacts, metrics=metrics)
    grouped.to_csv(OUTPUT_DIR / "group_category_impacts.csv", index=False)

    # Compute category-level intensities
    category_intensities = compute_category_intensities(grouped, metrics=metrics)

    # Decomposition reference group (adapt if needed)
    reference_gender = "Female"
    reference_ageband = "Young"

    decomposition = decompose_quantity_structure(
        grouped,
        category_intensities=category_intensities,
        metrics=metrics,
        reference_gender=reference_gender,
        reference_ageband=reference_ageband,
    )
    decomposition.to_csv(OUTPUT_DIR / "decomposition_impacts.csv", index=False)


if __name__ == "__main__":
    main()
