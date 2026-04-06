#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Scenario evaluation pipeline for dietary transition analysis.

This script aggregates multiple dimensions for a set of dietary scenarios:
  1) Health co-benefits (e.g. potential impact fraction, PIF)
  2) Nutrient balance score (NBS) relative to recommended intakes
  3) Environmental impacts (e.g. GHG, water, land, eutrophication)
  4) Daily diet cost

It then rescales each dimension to a 0–100 score (higher is better),
and combines them into a single "dietary transition efficiency" score
using a weighted geometric mean. Finally, it runs a Dirichlet-based
Monte Carlo sensitivity analysis on the weights to check how robust
scenario rankings are to changes in preferences for the four dimensions.

Expected input files (per Config below):
  - Detailed_Nutrient_By_Scenario.xlsx
      • One sheet per scenario (Original, Flex, PSC, etc.)
      • Rows: individual food items
      • Columns: Gender, Group, nutrients (ENERC_KCAL, PROT-, ...), etc.

  - updated_栄養目安量.xlsx
      • Recommended nutrient intakes by gender and age group
      • Columns: Gender, Group, and nutrient columns matching the
        SCENARIO_TO_STD mapping below.

  - Scenario_EnvImpact.xlsx
      • Environmental impact summaries by Scenario × Gender × Group
      • At least one sheet with columns: Scenario, Gender, Group,
        and numeric environmental indicators (e.g. GHG, Water, Land, Eutro).

  - Daily_cost_by_scenario_and_category.xlsx
      • Daily per-person food cost by Scenario × Gender × Group × category
      • Contains columns: Scenario, and at least one "cost" column.

  - health_pif_summary_by_group.csv
      • Health co-benefits (e.g. PIF) by Scenario × Gender × Group
      • Contains at least a scenario column and one column that includes
        "pif" or "deaths_averted"/"dalys_averted" in its name.

Outputs:
  - scenario_diet_transition_scores.xlsx
      • Scores (scenario level) on sheet "Scores"
      • Raw inputs used for scoring on sheet "RawInputs"
      • Monte Carlo results on sheets "MC_WinProb", "MC_RankStats", "MC_Rho"

  - CSV files with prefix "mc_weights_" for Monte Carlo summaries.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


# =============================================================================
# Configuration
# =============================================================================


@dataclass
class Config:
    """Configuration for file locations and scenario definitions."""

    data_root: Path = Path(".")  # change to your data directory if needed

    detailed_scenarios_xlsx: str = "Detailed_Nutrient_By_Scenario.xlsx"
    ref_intake_xlsx: str = "updated_栄養目安量.xlsx"
    env_xlsx: str = "Scenario_EnvImpact.xlsx"
    cost_xlsx: str = "Daily_cost_by_scenario_and_category.xlsx"
    health_csv: str = "health_pif_summary_by_group.csv"

    out_scores_xlsx: str = "scenario_diet_transition_scores.xlsx"
    mc_prefix: str = "mc_weights_"

    # Scenario sheets to include in the evaluation
    scenarios: List[str] = field(
        default_factory=lambda: [
            "Original",
            "Flex",
            "PSC",
            "VGT",
            "VGN",
            "Ani-25",
            "Ani-50",
            "Ani-75",
            "Ani-100",
            "WASHOKU",
        ]
    )


# Default dimension weights (must sum to 1.0)
BASE_WEIGHTS: Dict[str, float] = {
    "Health": 0.25,
    "Nutrition": 0.25,
    "Environment": 0.40,
    "Cost": 0.10,
}

# Monte Carlo settings
N_DRAWS: int = 5000       # number of Dirichlet samples for weights
DIRICHLET_CONC: float = 100.0  # concentration; larger = closer to base weights
RANDOM_SEED: int = 42


# =============================================================================
# Helper functions: scaling and statistics
# =============================================================================


def minmax(s: pd.Series) -> pd.Series:
    """Simple min-max scaling to [0, 1]."""
    s = pd.to_numeric(s, errors="coerce")
    mn, mx = s.min(), s.max()
    if not np.isfinite(mn) or not np.isfinite(mx) or mx == mn:
        return pd.Series(np.nan, index=s.index)
    return (s - mn) / (mx - mn)


def _clip01(a: np.ndarray | pd.Series) -> np.ndarray:
    """Rescale an array to [0, 1] based on its min and max, with a flat 0.5 if constant."""
    arr = np.asarray(a, dtype=float)
    mask = np.isfinite(arr)
    if not mask.any():
        return np.full_like(arr, 0.5)
    mn, mx = np.nanmin(arr[mask]), np.nanmax(arr[mask])
    if np.isclose(mx, mn):
        return np.full_like(arr, 0.5)
    out = (arr - mn) / (mx - mn)
    out[~np.isfinite(out)] = np.nan
    return out


def robust_norm_higher_better(x: pd.Series | np.ndarray) -> np.ndarray:
    """
    Robust scaling for positive quantities where higher is better.

    Steps:
      1) Replace +/- inf by NaN.
      2) Shift up so minimum >= 0 if there are negatives.
      3) Apply log1p.
      4) Winsorize to [1st, 99th] percentile.
      5) Linearly rescale to [0, 1] and return as 0–100.
    """
    s = pd.Series(x, dtype=float).replace([np.inf, -np.inf], np.nan)
    if (s < 0).any():
        s = s - float(np.nanmin(s)) + 1e-6
    z = np.log1p(s)
    valid = z.dropna()
    if valid.empty:
        return np.full(len(s), np.nan)
    p1, p99 = np.nanpercentile(valid, [1, 99])
    z = z.clip(p1, p99)
    scaled = _clip01(z.to_numpy()) * 100.0
    return scaled


def weighted_geom_mean(values: Dict[str, float], weights: Dict[str, float]) -> float:
    """
    Weighted geometric mean for the four dimensions.

    values  : dict with keys "Health", "Nutrition", "Environment", "Cost",
              values are scores (typically 0–100, higher = better).
    weights : same keys, non-negative weights (need not sum to 1).

    Returns a single scalar. Missing or NaN values are ignored, and the
    remaining weights are renormalized.
    """
    xs: List[float] = []
    ws: List[float] = []
    for dim, w in weights.items():
        v = values.get(dim, np.nan)
        if np.isfinite(v):
            xs.append(max(float(v), 1e-9))
            ws.append(float(w))
    if not xs:
        return np.nan
    x = np.array(xs, dtype=float)
    w = np.array(ws, dtype=float)
    w = w / w.sum()
    return float(np.exp(np.dot(np.log(x), w)))


def dirichlet_draws(center: Dict[str, float],
                    conc: float,
                    n: int,
                    seed: int) -> pd.DataFrame:
    """
    Sample n weight vectors around 'center' using a Dirichlet distribution.

    center : base weights (non-negative, will be normalized to sum to 1)
    conc   : concentration parameter; higher values keep samples closer to center.
    """
    keys = ["Health", "Nutrition", "Environment", "Cost"]
    p = np.array([center[k] for k in keys], dtype=float)
    p = p / p.sum()
    alpha = conc * p
    rng = np.random.default_rng(seed)
    draws = rng.dirichlet(alpha, size=n)
    return pd.DataFrame(draws, columns=keys)


def spearman_rho(a: np.ndarray, b: np.ndarray) -> float:
    """
    Spearman rank correlation without SciPy.

    Uses Pearson correlation on rank-transformed data. Only finite
    entries (both a and b) are considered.
    """
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    mask = np.isfinite(a) & np.isfinite(b)
    if mask.sum() < 2:
        return np.nan
    ar = pd.Series(a[mask]).rank(method="average").to_numpy()
    br = pd.Series(b[mask]).rank(method="average").to_numpy()
    if np.std(ar) == 0 or np.std(br) == 0:
        return np.nan
    return float(np.corrcoef(ar, br)[0, 1])


# =============================================================================
# Data loaders
# =============================================================================


def load_health_summary(cfg: Config) -> pd.DataFrame:
    """
    Load health co-benefit summary (e.g., PIF) by scenario.

    Input is a CSV with at least:
      - A scenario column: "Scenario", "scen", or "scenario_name" (any case)
      - A metric column: containing "pif" or "deaths_averted" or "dalys_averted"

    Returns a DataFrame with columns:
      - Scenario
      - HealthMetric   (higher = better)
    """
    path = cfg.data_root / cfg.health_csv
    if not path.exists():
        print(f"[Health] WARNING: file not found: {path}")
        return pd.DataFrame(columns=["Scenario", "HealthMetric"])
    df = pd.read_csv(path)
    df.columns = [str(c).strip() for c in df.columns]

    scen_col = next(
        (c for c in df.columns if c.lower() in ("scenario", "scen", "scenario_name")),
        None,
    )
    if scen_col is None:
        print("[Health] WARNING: no scenario column found")
        return pd.DataFrame(columns=["Scenario", "HealthMetric"])

    metric_candidates = [
        c for c in df.columns
        if any(k in c.lower() for k in ["pif", "deaths_averted", "dalys_averted", "yll_averted", "yld_averted"])
    ]
    if not metric_candidates:
        print("[Health] WARNING: no PIF/health metric column found")
        return pd.DataFrame(columns=["Scenario", "HealthMetric"])

    metric_col = metric_candidates[0]
    out = (
        df.groupby(scen_col, as_index=False)[metric_col]
        .mean()
        .rename(columns={scen_col: "Scenario", metric_col: "HealthMetric"})
    )
    out["Scenario"] = out["Scenario"].astype(str).strip()
    return out


def load_cost_summary(cfg: Config) -> pd.DataFrame:
    """
    Load daily diet cost by scenario.

    Input is an Excel file with at least:
      - Scenario column
      - One column containing "cost" in its name (e.g., "Cost_JPY_perPersonPerDay")

    The function averages cost across sex/age groups for each scenario.
    """
    path = cfg.data_root / cfg.cost_xlsx
    if not path.exists():
        print(f"[Cost] WARNING: file not found: {path}")
        return pd.DataFrame(columns=["Scenario", "DailyCost"])

    xls = pd.ExcelFile(path)
    frames: List[pd.DataFrame] = []

    for sheet in xls.sheet_names:
        df = xls.parse(sheet)
        if df.empty:
            continue
        df.columns = [str(c).strip() for c in df.columns]

        scen_col = next(
            (c for c in df.columns if c.lower() in ("scenario", "scen", "scenario_name")),
            None,
        )
        cost_col = next((c for c in df.columns if "cost" in c.lower()), None)
        if scen_col is None or cost_col is None:
            continue

        tmp = (
            df.groupby(scen_col, as_index=False)[cost_col]
            .mean()
            .rename(columns={scen_col: "Scenario", cost_col: "DailyCost"})
        )
        frames.append(tmp)

    if not frames:
        print("[Cost] WARNING: no usable sheets found")
        return pd.DataFrame(columns=["Scenario", "DailyCost"])

    out = (
        pd.concat(frames, ignore_index=True)
        .groupby("Scenario", as_index=False)["DailyCost"]
        .mean()
    )
    out["Scenario"] = out["Scenario"].astype(str).str.strip()
    return out


def load_env_summary(cfg: Config) -> pd.DataFrame:
    """
    Load environmental impacts by scenario.

    Input is an Excel file with one or more sheets that contain at least:
      - Scenario column
      - One or more numeric impact columns (e.g. "GHG", "Water", "Land", "Eutro").

    The function aggregates over Gender/Group and returns one row per Scenario,
    summing impacts across demographic groups.
    """
    path = cfg.data_root / cfg.env_xlsx
    if not path.exists():
        print(f"[Env] WARNING: file not found: {path}")
        return pd.DataFrame(columns=["Scenario"])

    xls = pd.ExcelFile(path)
    frames: List[pd.DataFrame] = []

    for sheet in xls.sheet_names:
        df = xls.parse(sheet)
        if df.empty:
            continue
        df.columns = [str(c).strip() for c in df.columns]

        scen_col = next(
            (c for c in df.columns if c.lower() in ("scenario", "scen", "scenario_name")),
            None,
        )
        if scen_col is None:
            continue

        # numeric columns excluding scenario and obvious non-impact columns
        exclude = {scen_col, "Gender", "Group", "Sex"}
        num_cols = [c for c in df.columns if c not in exclude and np.issubdtype(df[c].dtype, np.number)]
        if not num_cols:
            continue

        tmp = (
            df[[scen_col] + num_cols]
            .groupby(scen_col, as_index=False)[num_cols]
            .sum()
            .rename(columns={scen_col: "Scenario"})
        )
        frames.append(tmp)

    if not frames:
        print("[Env] WARNING: no usable sheets found")
        return pd.DataFrame(columns=["Scenario"])

    # Outer-join all sheets and average duplicate columns if necessary
    from functools import reduce

    def outer_merge(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
        return pd.merge(a, b, on="Scenario", how="outer", suffixes=("", "_dup"))

    env = reduce(outer_merge, frames)
    for col in list(env.columns):
        if col.endswith("_dup"):
            base = col[:-4]
            if base in env.columns:
                env[base] = env[[base, col]].mean(axis=1, skipna=True)
            env.drop(columns=[col], inplace=True)

    env["Scenario"] = env["Scenario"].astype(str).str.strip()
    return env


# =============================================================================
# Nutrient balance score (NBS)
# =============================================================================


# Mapping from columns in Detailed_Nutrient_By_Scenario.xlsx to columns
# in updated_栄養目安量.xlsx
SCENARIO_TO_STD: Dict[str, str] = {
    "ENERC_KCAL": "Energy (kcal)",
    "PROT-": "Protein (g)",
    "CHOLE": "Cholesterol (mg)",
    "FAT-": "Fat (g)",
    "FIB-": "Total fiber (g)",
    "VITA_RAE": "Vitamin A (μg)",
    "VITD": "Vitamin D (μg)",
    "TOCPHA": "Vitamin E (mg).1",
    "VITK": "Vitamin K (μg)",
    "RIBF": "Vitamin B2 (mg)",
    "VITB6A": "Vitamin B6 (mg).1",
    "VITB12": "Vitamin B12 (μg)",
    "FOL": "Folic acid (μg)",
    "PANTAC": "Pantothenic Acid (mg).1",
    "BIOT": "Biotin (ug).1",
    "VITC": "Vitamin C (mg).1",
    "NACL_EQ": "Salt equivalent (g)",
    "K": "Potassium (mg).1",
    "CA": "Calcium (mg).1",
    "MG": "Magnesium (mg).1",
    "P": "Phosphorus (mg).1",
    "FE": "Iron (mg).1",
    "ZN": "Zinc (mg).1",
    "CU": "Copper (mg)",
    "MN": "Manganese (mg).1",
    "ID": "Iodine (ug).1",
    "SE": "Selenium (ug).1",
    "CR": "Chromium (ug).1",
    "MO": "Molybdenum (ug).1",
    "THIA": "Vitamin B1 (mg)",
}


def _pick_dynamic_col(df_cols: List[str], primary: str, alt: str) -> str | None:
    """Return primary if present, else alt if present, else None."""
    if primary in df_cols:
        return primary
    if alt in df_cols:
        return alt
    return None


def load_reference_intakes(cfg: Config) -> pd.DataFrame:
    """
    Load recommended nutrient intakes.

    The reference file may have multiple sheets. The function:
      - concatenates them
      - renames any "gender"/"sex" column to 'Gender'
      - renames any "group"/"age" column to 'Group'
    """
    path = cfg.data_root / cfg.ref_intake_xlsx
    if not path.exists():
        print(f"[NBS] WARNING: reference file not found: {path}")
        return pd.DataFrame()

    xls = pd.ExcelFile(path)
    frames = [xls.parse(sh) for sh in xls.sheet_names]
    ref = pd.concat(frames, ignore_index=True)
    ref.columns = [str(c).strip() for c in ref.columns]

    col_map: Dict[str, str] = {}
    for c in ref.columns:
        cl = c.lower()
        if re.search(r"gender|sex|性別|性别", cl):
            col_map[c] = "Gender"
        elif re.search(r"group|age|年齢|年龄", cl):
            col_map[c] = "Group"
    ref = ref.rename(columns=col_map)

    # Convert nutrient columns to numeric where possible
    for c in ref.columns:
        if c not in ("Gender", "Group"):
            ref[c] = pd.to_numeric(ref[c], errors="coerce")

    return ref


def compute_nbs_by_scenario(cfg: Config) -> pd.DataFrame:
    """
    Compute a nutrient balance score (NBS) for each scenario.

    NBS is defined as the mean adequacy across nutrients (0–100),
    where adequacy is:
      - For "positive" nutrients (higher is better):
            score = min(intake / target, 1.0) * 100
      - For "negative" nutrients (e.g. salt, cholesterol):
            score = min(target / intake, 1.0) * 100

    Steps:
      1) For each scenario sheet, aggregate daily nutrient intakes by Gender × Group.
      2) Match each Gender × Group to the corresponding reference row.
      3) Compute NBS per Gender × Group.
      4) Average NBS over Gender × Group to get a scenario-level NBS.
    """
    ref = load_reference_intakes(cfg)
    if ref.empty:
        return pd.DataFrame(columns=["Scenario", "NBS"])

    has_gender = "Gender" in ref.columns
    has_group = "Group" in ref.columns

    scen_path = cfg.data_root / cfg.detailed_scenarios_xlsx
    if not scen_path.exists():
        print(f"[NBS] WARNING: scenario nutrient file not found: {scen_path}")
        return pd.DataFrame(columns=["Scenario", "NBS"])

    xls = pd.ExcelFile(scen_path)
    rows: List[Dict[str, object]] = []

    for sheet in cfg.scenarios:
        if sheet not in xls.sheet_names:
            print(f"[NBS] NOTE: scenario sheet '{sheet}' not found, skipping")
            continue

        df = xls.parse(sheet)
        if df.empty:
            continue
        df.columns = [str(c).strip() for c in df.columns]

        if not {"Gender", "Group"}.issubset(df.columns):
            print(f"[NBS] WARNING: sheet '{sheet}' missing Gender/Group, skipping")
            continue

        scen_cols = SCENARIO_TO_STD.copy()
        carbs_col = _pick_dynamic_col(list(df.columns), "CHOAVLDF-", "CHOAVL")
        if carbs_col is not None:
            scen_cols[carbs_col] = "carbohydrates (g)"
        nia_col = _pick_dynamic_col(list(df.columns), "NE", "NIA")
        if nia_col is not None:
            scen_cols[nia_col] = "Niacin (mg).1"

        present = {k: v for k, v in scen_cols.items() if (k in df.columns and v in ref.columns)}
        if not present:
            print(f"[NBS] WARNING: no overlapping nutrient columns for sheet '{sheet}', skipping")
            continue

        agg = (
            df.groupby(["Gender", "Group"], as_index=False)[list(present.keys())]
            .sum()
            .rename(columns=present)
        )
        agg["Scenario"] = sheet

        for _, r in agg.iterrows():
            sex = r["Gender"]
            grp = r["Group"]

            # Match reference rows
            if has_gender and has_group:
                ref_mask = (ref["Gender"] == sex) & (ref["Group"] == grp)
                rref = ref.loc[ref_mask]
                if rref.empty:
                    rref = ref
            elif has_gender:
                rref = ref.loc[ref["Gender"] == sex]
                if rref.empty:
                    rref = ref
            elif has_group:
                rref = ref.loc[ref["Group"] == grp]
                if rref.empty:
                    rref = ref
            else:
                rref = ref

            targets = rref[list(present.values())].mean(numeric_only=True)

            negative_nutrients = {"Cholesterol (mg)", "Salt equivalent (g)"}
            per_nutrient_scores: List[float] = []

            for col in present.values():
                intake = float(r.get(col, np.nan))
                target = float(targets.get(col, np.nan))
                if not (np.isfinite(intake) and np.isfinite(target) and target > 0):
                    continue

                if col in negative_nutrients:
                    score = min(target / max(intake, 1e-9), 1.0) * 100.0
                else:
                    score = min(intake / target, 1.0) * 100.0
                per_nutrient_scores.append(score)

            if per_nutrient_scores:
                nbs = float(np.mean(per_nutrient_scores))
            else:
                nbs = np.nan

            rows.append(
                {
                    "Scenario": sheet,
                    "Gender": sex,
                    "Group": grp,
                    "NBS": nbs,
                }
            )

    if not rows:
        return pd.DataFrame(columns=["Scenario", "NBS"])

    by_group = pd.DataFrame(rows)
    by_scen = by_group.groupby("Scenario", as_index=False)["NBS"].mean()
    by_scen["Scenario"] = by_scen["Scenario"].astype(str).str.strip()
    return by_scen


# =============================================================================
# Scenario-level scoring
# =============================================================================


def build_scenario_scores(cfg: Config,
                          base_weights: Dict[str, float]) -> pd.DataFrame:
    """
    Build dimension scores and dietary transition efficiency for each scenario.

    Dimensions:
      - HealthScore      (0–100, higher = better)
      - NutritionScore   (0–100)
      - EnvironmentScore (0–100)
      - CostScore        (0–100, higher = cheaper)

    Dietary transition efficiency:
      - Weighted geometric mean of the four scores, then rescaled to 0–100.
    """
    health_tbl = load_health_summary(cfg)
    cost_tbl = load_cost_summary(cfg)
    env_tbl = load_env_summary(cfg)
    nbs_tbl = compute_nbs_by_scenario(cfg)

    scen_all = sorted(
        set(health_tbl["Scenario"])
        | set(cost_tbl["Scenario"])
        | set(env_tbl["Scenario"])
        | set(nbs_tbl["Scenario"])
    )
    scored = pd.DataFrame({"Scenario": scen_all})

    for t in (health_tbl, cost_tbl, env_tbl, nbs_tbl):
        scored = scored.merge(t, on="Scenario", how="left")

    # Health: direct rescale of HealthMetric
    scored["HealthScore"] = minmax(scored["HealthMetric"]) * 100.0

    # Nutrition: robust log scaling of NBS
    scored["NutritionScore"] = robust_norm_higher_better(scored["NBS"])

    # Cost: cheaper is better
    scored["CostScore"] = (1.0 - minmax(scored["DailyCost"])) * 100.0

    # Environment: combine all numeric env columns into one benefit score
    env_cols = [
        c
        for c in scored.columns
        if c
        not in {
            "Scenario",
            "HealthMetric",
            "DailyCost",
            "NBS",
            "HealthScore",
            "NutritionScore",
            "CostScore",
        }
        and np.issubdtype(scored[c].dtype, np.number)
    ]

    if env_cols:
        env_benefit = [1.0 - minmax(scored[c]) for c in env_cols]
        scored["EnvironmentScore"] = (
            pd.concat(env_benefit, axis=1).mean(axis=1, skipna=True) * 100.0
        )
    else:
        scored["EnvironmentScore"] = np.nan

    # Dietary transition efficiency
    def row_efficiency(r: pd.Series) -> float:
        vals = {
            "Health": r["HealthScore"],
            "Nutrition": r["NutritionScore"],
            "Environment": r["EnvironmentScore"],
            "Cost": r["CostScore"],
        }
        return weighted_geom_mean(vals, base_weights)

    scored["DietTransitionEfficiency"] = _clip01(
        scored.apply(row_efficiency, axis=1)
    ) * 100.0

    # Ranks (1 = best)
    for col in [
        "HealthScore",
        "NutritionScore",
        "EnvironmentScore",
        "CostScore",
        "DietTransitionEfficiency",
    ]:
        scored[f"Rank_{col}"] = scored[col].rank(ascending=False, method="min")

    # Save to Excel
    out_fp = cfg.data_root / cfg.out_scores_xlsx
    with pd.ExcelWriter(out_fp, engine="xlsxwriter") as w:
        scored.sort_values(
            "DietTransitionEfficiency", ascending=False
        ).to_excel(w, sheet_name="Scores", index=False)

        raw_cols = ["Scenario", "HealthMetric", "DailyCost", "NBS"] + env_cols
        scored[raw_cols].to_excel(w, sheet_name="RawInputs", index=False)

    print(f"[Scores] Saved scenario scores to {out_fp}")
    return scored


# =============================================================================
# Monte Carlo weight sensitivity
# =============================================================================


def run_weight_mc(scored: pd.DataFrame,
                  base_weights: Dict[str, float],
                  cfg: Config,
                  n_draws: int,
                  conc: float,
                  seed: int) -> None:
    """
    Dirichlet Monte Carlo sensitivity on the four dimension weights.

    For each draw:
      1) Sample weights around BASE_WEIGHTS using a Dirichlet distribution.
      2) Compute a new dietary transition efficiency score for all scenarios.
      3) Record the winner, top-3, and ranks.
      4) Compute Spearman rank correlation with the baseline efficiency.

    Outputs:
      - mc_weights_win_prob.csv   (probability each scenario is best)
      - mc_weights_rank_stats.csv (mean rank and P(top-3))
      - mc_weights_rho_summary.csv (distribution of Spearman rho)
      - mc_weights_samples.csv    (sampled weight vectors)
    """
    weights = dirichlet_draws(base_weights, conc, n_draws, seed)
    scen = scored["Scenario"].astype(str).values

    # Dimension scores as arrays (clipped to avoid log(0))
    comps = {
        "Health": np.clip(scored["HealthScore"].to_numpy(), 1e-9, np.inf),
        "Nutrition": np.clip(scored["NutritionScore"].to_numpy(), 1e-9, np.inf),
        "Environment": np.clip(scored["EnvironmentScore"].to_numpy(), 1e-9, np.inf),
        "Cost": np.clip(scored["CostScore"].to_numpy(), 1e-9, np.inf),
    }
    X = np.vstack(
        [comps["Health"], comps["Nutrition"], comps["Environment"], comps["Cost"]]
    ).T

    # Baseline efficiency
    base_eff = scored["DietTransitionEfficiency"].to_numpy()

    wins = pd.Series(0.0, index=scen)
    top3 = pd.Series(0.0, index=scen)
    rank_sum = pd.Series(0.0, index=scen)
    rhos: List[float] = []

    for i in range(n_draws):
        w_vec = weights.iloc[i].to_numpy(dtype=float)
        w_vec = w_vec / w_vec.sum()

        # New efficiency for this weight vector
        eff = np.exp(np.dot(np.log(X), w_vec))
        eff = _clip01(eff) * 100.0

        # Ranking
        order = np.argsort(-eff)  # descending
        ranks = np.empty_like(order, dtype=float)
        ranks[order] = np.arange(1, len(order) + 1, dtype=float)

        wins.iloc[order[0]] += 1.0
        top3.iloc[order[:3]] += 1.0
        rank_sum += pd.Series(ranks, index=scen)

        rho = spearman_rho(base_eff, eff)
        if np.isfinite(rho):
            rhos.append(rho)

    # Summaries
    win_prob = wins.reset_index()
    win_prob.columns = ["Scenario", "win_prob"]
    win_prob["win_prob"] = win_prob["win_prob"] / float(n_draws)

    rank_stats = rank_sum.reset_index()
    rank_stats.columns = ["Scenario", "rank_sum"]
    rank_stats["mean_rank"] = rank_stats["rank_sum"] / float(n_draws)
    rank_stats.drop(columns=["rank_sum"], inplace=True)

    top3_prob = top3.reset_index()
    top3_prob.columns = ["Scenario", "top3_prob"]
    top3_prob["top3_prob"] = top3_prob["top3_prob"] / float(n_draws)

    rank_stats = rank_stats.merge(top3_prob, on="Scenario", how="left")

    rho_summary = pd.DataFrame(
        {
            "rho_mean": [np.mean(rhos) if rhos else np.nan],
            "rho_p05": [np.quantile(rhos, 0.05) if rhos else np.nan],
            "rho_p95": [np.quantile(rhos, 0.95) if rhos else np.nan],
            "draws": [len(rhos)],
        }
    )

    # Save CSVs
    prefix = cfg.data_root / cfg.mc_prefix

    win_prob.to_csv(f"{prefix}win_prob.csv", index=False)
    rank_stats.to_csv(f"{prefix}rank_stats.csv", index=False)
    rho_summary.to_csv(f"{prefix}rho_summary.csv", index=False)
    weights.to_csv(f"{prefix}samples.csv", index=False)

    print(f"[MC] Saved Monte Carlo summaries with prefix {prefix}")

    # Also append to Excel workbook (if it exists)
    out_fp = cfg.data_root / cfg.out_scores_xlsx
    if out_fp.exists():
        with pd.ExcelWriter(out_fp, engine="openpyxl", mode="a", if_sheet_exists="replace") as w:
            win_prob.sort_values("win_prob", ascending=False).to_excel(
                w, sheet_name="MC_WinProb", index=False
            )
            rank_stats.sort_values("mean_rank", ascending=True).to_excel(
                w, sheet_name="MC_RankStats", index=False
            )
            rho_summary.to_excel(w, sheet_name="MC_Rho", index=False)
        print(f"[MC] Appended Monte Carlo results to {out_fp}")


# =============================================================================
# Main entry point
# =============================================================================


def main() -> None:
    cfg = Config(
        data_root=Path("."),  # change this to your data directory if needed
    )

    # 1) Build scenario-level scores and dietary transition efficiency
    scored = build_scenario_scores(cfg, BASE_WEIGHTS)

    # 2) Run Monte Carlo weight sensitivity
    run_weight_mc(
        scored=scored,
        base_weights=BASE_WEIGHTS,
        cfg=cfg,
        n_draws=N_DRAWS,
        conc=DIRICHLET_CONC,
        seed=RANDOM_SEED,
    )


if __name__ == "__main__":
    main()
