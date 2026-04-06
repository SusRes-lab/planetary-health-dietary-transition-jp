"""
Diet scenario generator

This script constructs multiple diet scenarios from a baseline
food-consumption table, including:

- Original
- Flexitarian-like scenario ("Flex")
- Pescatarian / Lacto-ovo vegetarian / Vegan ("PSC", "VGT", "VGN")
- Animal-reduction scenarios ("Ani-25", "Ani-50", "Ani-75", "Ani-100")
- WASHOKU pattern ("WASHOKU")

All scenarios are written to an Excel file, one sheet per scenario.

Requirements:
    - pandas
    - numpy
    - openpyxl
    - xlsxwriter
"""

from pathlib import Path
import re
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from openpyxl import load_workbook

# =============================================================================
# 0. CONFIGURATION
# =============================================================================

# Paths are relative to this script's directory by default.
HERE = Path(__file__).resolve().parent

DATA_COMBINED_XLSX = HERE / "Japan_FoodConsumption_withCookingAdjusted_Nutrients.xlsx"
OUT_SCENARIO_XLSX = HERE / "Detailed_Nutrient_By_Scenario.xlsx"

YEAR = 2015
KCAL_COL = "ENERC_KCAL"

# Plant-based targets for energy redistribution
PLANT_REDIST = ["Whole grains", "Legumes", "All vegetables", "Fruits"]

# PSC fish reference: 80 g fish at 2000 kcal
BASE_REF_KCAL_FOR_FISH = 2000.0
FISH_G_AT_REF = 80.0

# =============================================================================
# 1. FLEX SCENARIO LIMITS
# =============================================================================

FLEX_G_LIMITS = {
    "min_vegetables_g": 250.0,
    "min_fruits_g": 150.0,
    "min_plant_protein_g": 60.0,
    "max_red_meat_g": 14.0,
    "max_processed_meat_g": 0.0,
    "max_poultry_g": 29.0,
    "max_fish_g": 30.0,
    "max_eggs_g": 10.0,
    "max_milk_g": 155.0,
}

FLEX_EN_LIMITS = {
    "max_sugar_share": 0.05,   # Added sugar ≤ 5% of total energy
    "max_starchy_kcal": 860.0  # Starchy foods ≤ 860 kcal (EAT-Lancet style)
}

# =============================================================================
# 2. WASHOKU PARAMETERS
# =============================================================================

BASE_REF_KCAL = 2000.0
KCAL_TOL = 0.5  # kcal tolerance when enforcing isocaloric diets

# Staple “cap” ratio applied to Whole grains only (Tubers fixed to baseline)
STAPLE_OVER_TARGET_CAP = 0.95

# Portion sizes at 2000 kcal for WASHOKU
BASE_STAPLE_G_PER_SV = 150.0     # g/serving, staple
BASE_SIDE_G_PER_SV = 70.0        # g/serving, side vegetable
BASE_MAIN_PROT_G_PER_SV = 6.0    # g protein/serving, main dish
BASE_DAIRY_CA_MG_PER_SV = 70.0   # mg calcium/serving, dairy
BASE_FRUIT_G_PER_SV = 100.0      # g/serving, fruit
BASE_LEGUME_G_PER_SV = 50.0      # g/serving, legume

# Portion counts for WASHOKU
STAPLE_SV, SIDE_SV, MAIN_SV, DAIRY_SV, FRUIT_SV = 4.0, 10.0, 3.5, 2.0, 3.0
LEGUME_SV = 1.5

# Additional “washoku-like” constraints
FISH_MAX_G_AT_2000 = 80.0            # g fish cap at 2000 kcal
MEAT_MAIN_PROT_SHARE_MIN = 0.15      # minimum share of main-dish protein from meat
FISH_MAIN_PROT_SHARE_MIN = 0.35      # minimum share of main-dish protein from fish
BEV_ALC_MAX_SHARE = 0.03             # beverages & alcohol ≤3% kcal
SUGAR_MAX_SHARE = 0.05               # added sugar ≤5% kcal

TUBER_CAT = "Tubers or Starchy Vegetables"

WASHOKU_MAP = {
    "STAPLE": ["Whole grains"],          # only whole grains can be scaled as staple
    "SIDE": ["All vegetables"],
    "MAIN_FISH": ["Fish"],
    "MAIN_KEEP": ["Eggs", "Legumes"],
    "MAIN_MEAT": ["Meat"],
    "DAIRY": ["Dairy foods"],
    "FRUIT": ["Fruits"],
}

# When cutting calories, priority order (higher earlier entries)
SUBTRACT_PRIORITY = [
    "Additives",
    "Beverage & Alcohol",
    "Whole grains",
    "Dairy foods",
    "Meat",
    "Legumes",
    "Eggs",
]

# =============================================================================
# 3. COMMON HELPERS
# =============================================================================

def canon_category(s: str) -> str:
    """Normalize 'Visualization category' labels to a canonical set."""
    if s is None:
        return "Other"
    s = str(s).strip()
    s = re.sub(r"\s+", " ", s)

    alias = {
        "Vegetables": "All vegetables",
        "All Vegetables": "All vegetables",
        "Vegetable": "All vegetables",
        "Fats and Oils": "Additives",
        "Added sugar": "Additives",
        "Sugars": "Additives",
        "Grains": "Whole grains",
        "Cereals": "Whole grains",
        "Starchy vegetables": "Tubers or Starchy Vegetables",
        "Starchy Veg": "Tubers or Starchy Vegetables",
        "Dairy": "Dairy foods",
        "Milk products": "Dairy foods",
        "Fruit": "Fruits",
        "Legume": "Legumes",
        "Meats": "Meat",
        "Fish & Seafood": "Fish",
    }
    return alias.get(s, s)


def detect_col(df: pd.DataFrame, regex: str) -> str:
    """Detect a column name by regex (case-insensitive)."""
    patt = re.compile(regex, re.IGNORECASE)
    for c in df.columns:
        if patt.search(str(c)):
            return c
    return None


def recalc_nutrients(df_block: pd.DataFrame,
                     densities: pd.DataFrame,
                     nut_cols: List[str]) -> pd.DataFrame:
    """Recompute all nutrient columns from densities and updated grams."""
    df_block[nut_cols] = densities.loc[df_block.index].multiply(
        df_block["Consumption_g"], axis=0
    ).fillna(0)
    return df_block


def tag_for_flex(row: pd.Series) -> str:
    """Map each food item to a coarse category used for Flex thresholds."""
    cat = row["Visualization category"]
    food = str(row["Food_orig"])

    if cat == "Meat":
        # processed meat
        if any(k in food for k in ["加工", "ソーセージ", "ハム", "ベーコン", "サラミ"]):
            return "processed_meat"
        # red meat
        if any(x in food for x in ["牛", "羊", "豚"]):
            return "red_meat"
        # other meat → poultry (coarse)
        return "poultry"

    if cat == "Fish":
        return "fish"
    if cat == "Eggs":
        return "eggs"
    if cat == "Dairy foods":
        return "milk"
    if cat == "Legumes":
        return "plant_protein"
    if cat in ["Whole grains", "Tubers or Starchy Vegetables"]:
        return "starchy"
    if cat == "All vegetables":
        return "vegetables"
    if cat == "Fruits":
        return "fruits"
    if cat == "Additives":
        # coarse label; for more precise sugar control you could split further
        return "sugar"
    return "other"


# =============================================================================
# 4. FLEX & PSC/VGT/VGN CORE UTILITIES
# =============================================================================

def _scale_group_by_tag(g: pd.DataFrame,
                        tag_name: str,
                        new_total_g: float) -> pd.DataFrame:
    idx = (g["flex_tag"] == tag_name)
    cur = g.loc[idx, "Consumption_g"].sum()
    if cur <= 0:
        return g
    if new_total_g <= 0:
        g.loc[idx, "Consumption_g"] = 0.0
        return g
    scale = new_total_g / cur
    g.loc[idx, "Consumption_g"] *= scale
    return g


def apply_additive_share_cap(g: pd.DataFrame,
                             share: float,
                             kcal_col: str = KCAL_COL) -> pd.DataFrame:
    """Limit Additives (tag == 'sugar') to a share of total kcal."""
    tot_kcal = g[kcal_col].sum()
    if tot_kcal <= 0:
        return g
    idx = (g["flex_tag"] == "sugar")
    cur_kcal = g.loc[idx, kcal_col].sum()
    cap_kcal = share * tot_kcal
    if cur_kcal > cap_kcal and cur_kcal > 0:
        scale = cap_kcal / cur_kcal
        g.loc[idx, "Consumption_g"] *= scale
    return g


def apply_flex_limits(g: pd.DataFrame) -> pd.DataFrame:
    """Apply Flex gram and energy limits at group level."""
    # gram caps
    gram_caps = [
        ("red_meat", FLEX_G_LIMITS.get("max_red_meat_g")),
        ("processed_meat", FLEX_G_LIMITS.get("max_processed_meat_g")),
        ("poultry", FLEX_G_LIMITS.get("max_poultry_g")),
        ("fish", FLEX_G_LIMITS.get("max_fish_g")),
        ("eggs", FLEX_G_LIMITS.get("max_eggs_g")),
        ("milk", FLEX_G_LIMITS.get("max_milk_g")),
    ]
    for tag, cap in gram_caps:
        if cap is None:
            continue
        idx = (g["flex_tag"] == tag)
        cur = g.loc[idx, "Consumption_g"].sum()
        if cur > cap and cur > 0:
            g = _scale_group_by_tag(g, tag, cap)

    # gram floors (only rescale up if currently >0 but below floor)
    gram_floors = [
        ("vegetables", FLEX_G_LIMITS.get("min_vegetables_g")),
        ("fruits", FLEX_G_LIMITS.get("min_fruits_g")),
        ("plant_protein", FLEX_G_LIMITS.get("min_plant_protein_g")),
    ]
    for tag, floor in gram_floors:
        if floor is None:
            continue
        idx = (g["flex_tag"] == tag)
        cur = g.loc[idx, "Consumption_g"].sum()
        if 0 < cur < floor:
            g = _scale_group_by_tag(g, tag, floor)

    # energy cap for starchy foods
    starchy_cap_kcal = FLEX_EN_LIMITS.get("max_starchy_kcal")
    if starchy_cap_kcal is not None:
        idx = (g["flex_tag"] == "starchy")
        cur_kcal = g.loc[idx, KCAL_COL].sum()
        if cur_kcal > starchy_cap_kcal and cur_kcal > 0:
            scale = starchy_cap_kcal / cur_kcal
            g.loc[idx, "Consumption_g"] *= scale

    # sugar energy share cap
    g = apply_additive_share_cap(g, share=FLEX_EN_LIMITS.get("max_sugar_share", 0.05))
    return g


def _redistribute_even_kcal(g: pd.DataFrame,
                            add_kcal: float,
                            targets: List[str]) -> pd.DataFrame:
    """Redistribute an energy amount evenly across target categories."""
    if abs(add_kcal) < 1e-9:
        return g

    cat_k = {
        t: g.loc[g["Visualization category"] == t, KCAL_COL].sum()
        for t in targets
    }
    nonzero = [t for t, v in cat_k.items() if v > 0]

    if not nonzero:
        # Fallback: any veg/fruit/grain/legume items
        mask_any = g["Visualization category"].str.contains(
            r"veget|fruit|grain|legume", case=False, regex=True, na=False
        )
        total_k = g.loc[mask_any, KCAL_COL].sum()
        if total_k > 0:
            scale = (total_k + add_kcal) / total_k
            if scale > 0:
                g.loc[mask_any, "Consumption_g"] *= scale
        return g

    share = add_kcal / len(nonzero)
    for t in nonzero:
        cur = cat_k[t]
        if cur > 0 and (cur + share) > 0:
            scale = (cur + share) / cur
            idx_t = (g["Visualization category"] == t)
            g.loc[idx_t, "Consumption_g"] *= scale

    return g


def fill_energy_gap_isocaloric(
    g: pd.DataFrame,
    target_kcal: float,
    plant_targets: List[str]
) -> pd.DataFrame:
    """Fill (or reduce) energy gap isocalorically, mostly via plant foods."""
    gap = target_kcal - g[KCAL_COL].sum()
    if abs(gap) < 1e-6:
        return g
    g = _redistribute_even_kcal(g, gap, plant_targets)
    return g


def _add_kcal_to_fish_up_to_cap(
    g: pd.DataFrame,
    densities: pd.DataFrame,
    add_kcal: float,
    cap_g: float,
    kcal_col: str = KCAL_COL,
) -> Tuple[pd.DataFrame, float]:
    """Give energy to Fish category up to cap (grams)."""
    fish_idx = (g["Visualization category"] == "Fish")
    if abs(add_kcal) <= 1e-9 or not fish_idx.any():
        return g, add_kcal

    cur_g = g.loc[fish_idx, "Consumption_g"].sum()
    room_g = max(cap_g - cur_g, 0.0)
    if room_g <= 0:
        return g, add_kcal

    cur_kcal = g.loc[fish_idx, kcal_col].sum()
    if cur_g > 0 and cur_kcal > 0:
        kcal_per_g = cur_kcal / cur_g
    else:
        dens = densities.loc[g.index[fish_idx], kcal_col]
        kcal_per_g = dens.replace(0, np.nan).mean()
        if not np.isfinite(kcal_per_g) or kcal_per_g <= 0:
            return g, add_kcal

    give_kcal = min(add_kcal, room_g * kcal_per_g)
    add_g = give_kcal / kcal_per_g
    if add_g <= 0:
        return g, add_kcal

    if cur_g > 0:
        scale = (cur_g + add_g) / cur_g
        g.loc[fish_idx, "Consumption_g"] *= scale
    else:
        dens = densities.loc[g.index[fish_idx], kcal_col].clip(lower=1e-9)
        w = dens / dens.sum()
        g.loc[fish_idx, "Consumption_g"] += (give_kcal * (w / dens))

    return g, (add_kcal - give_kcal)


def fill_energy_gap_psc(
    g: pd.DataFrame,
    densities: pd.DataFrame,
    target_kcal: float,
    base_ref_kcal: float = BASE_REF_KCAL_FOR_FISH,
    fish_g_at_ref: float = FISH_G_AT_REF,
    plant_targets: List[str] = PLANT_REDIST,
) -> pd.DataFrame:
    """Energy refuelling for PSC: fish first (up to cap), then plants."""
    gap = target_kcal - g[KCAL_COL].sum()
    if abs(gap) < 1e-6:
        return g

    cap_g = fish_g_at_ref * (target_kcal / base_ref_kcal)

    if gap > 0:
        g, gap = _add_kcal_to_fish_up_to_cap(g, densities, gap, cap_g)
        g = recalc_nutrients(g, densities, nut_cols=[])  # no-op if nut_cols handled externally

    if abs(gap) > 1e-6:
        g = _redistribute_even_kcal(g, gap, plant_targets)
        g = recalc_nutrients(g, densities, nut_cols=[])

    return g


# =============================================================================
# 5. DATA LOADING AND BASELINE MAPS
# =============================================================================

def load_data(
    data_path: Path,
    year: int
) -> Tuple[pd.DataFrame, List[str], pd.DataFrame]:
    """Load combined data for a single year, normalize categories, and compute densities."""
    df0 = pd.read_excel(data_path, sheet_name="Combined")
    df0 = df0[df0["Year"] == year].copy()
    df0["Visualization category"] = df0["Visualization category"].map(canon_category)

    meta_cols = [
        "Year", "Gender", "Food_orig", "CleanFood", "Group", "Consumption_g",
        "Food_map", "IDEA製品コード", "食品番号", "Scenario", "Visualization category"
    ]
    nut_cols = [c for c in df0.columns if c not in meta_cols]

    densities = df0[nut_cols].div(
        df0["Consumption_g"].replace(0, np.nan),
        axis=0
    )

    return df0, nut_cols, densities


# =============================================================================
# 6. SCENARIO DEFINITIONS (Original, Flex, PSC, VGT, VGN, Ani-*)
# =============================================================================

SC_RULES = {
    "Original": [],
    "Flex": [],
    "PSC": ["Meat"],                  # pescatarian: no meat; fish/egg/dairy/plant allowed
    "VGT": ["Meat", "Fish"],          # lacto-ovo vegetarian
    "VGN": ["Meat", "Fish", "Eggs", "Dairy foods"],  # vegan
}

ANIMAL_CATS = ["Meat", "Fish", "Eggs", "Dairy foods"]


def build_scenario(
    df_base: pd.DataFrame,
    scen: str,
    baseline_kcal_map: Dict[Tuple[str, str], float],
    densities: pd.DataFrame,
    nut_cols: List[str],
) -> pd.DataFrame:
    """Build scenario (Original/Flex/PSC/VGT/VGN) for all gender-age groups."""
    df = df_base.copy()

    # zero-out forbidden categories
    if SC_RULES[scen]:
        ban = df["Visualization category"].isin(SC_RULES[scen])
        df.loc[ban, "Consumption_g"] = 0.0

    results = []
    for (sex, age), grp in df.groupby(["Gender", "Group"], sort=False):
        g = grp.copy()

        # recompute nutrients after removing banned items
        g = recalc_nutrients(g, densities, nut_cols)

        # Flex thresholds (only for Flex)
        if scen == "Flex":
            g["flex_tag"] = g.apply(tag_for_flex, axis=1)
            g = apply_flex_limits(g)
            g = recalc_nutrients(g, densities, nut_cols)

        # sugar cap for PSC/VGT/VGN
        if scen in {"PSC", "VGT", "VGN"}:
            g["flex_tag"] = g.apply(tag_for_flex, axis=1)
            g = apply_additive_share_cap(g, share=0.05)
            g = recalc_nutrients(g, densities, nut_cols)

        # isocaloric refuelling: PSC uses fish-first, others plant-only
        target_kcal = baseline_kcal_map[(sex, age)]
        if scen == "PSC":
            # Use dedicated PSC refuelling
            gap = target_kcal - g[KCAL_COL].sum()
            if abs(gap) > 1e-6:
                # in this script we reuse the same redistribution logic directly
                cap_g = FISH_G_AT_REF * (target_kcal / BASE_REF_KCAL_FOR_FISH)
                if gap > 0:
                    g, gap = _add_kcal_to_fish_up_to_cap(g, densities, gap, cap_g)
                    g = recalc_nutrients(g, densities, nut_cols)
                if abs(gap) > 1e-6:
                    g = _redistribute_even_kcal(g, gap, PLANT_REDIST)
                    g = recalc_nutrients(g, densities, nut_cols)
        else:
            g = fill_energy_gap_isocaloric(
                g,
                target_kcal,
                plant_targets=PLANT_REDIST
            )
            g = recalc_nutrients(g, densities, nut_cols)

        results.append(g)

    out = pd.concat(results, ignore_index=True)
    out["Scenario"] = scen
    return out


def enforce_grain_cap_and_rebalance(
    g: pd.DataFrame,
    densities: pd.DataFrame,
    nut_cols: List[str],
    sex: str,
    age: str,
    baseline_grain_g_map: Dict[Tuple[str, str], float],
    cap_ratio: float = 1.05,
) -> pd.DataFrame:
    """
    Enforce a cap on Whole grains (baseline_g * cap_ratio).
    Excess energy is redistributed to legumes/vegetables/fruits.
    """
    base_g = baseline_grain_g_map.get((sex, age), 0.0)
    if base_g <= 0:
        return g
    cap_g = cap_ratio * base_g

    idx_gr = (g["Visualization category"] == "Whole grains")
    cur_g = g.loc[idx_gr, "Consumption_g"].sum()
    if cur_g <= cap_g or cur_g <= 0:
        return g

    before_kcal = g.loc[idx_gr, KCAL_COL].sum()

    # scale down whole grains
    scale = cap_g / cur_g
    g.loc[idx_gr, "Consumption_g"] *= scale
    g = recalc_nutrients(g, densities, nut_cols)

    # redistribute freed kcal to legumes / vegetables / fruits
    after_kcal = g.loc[idx_gr, KCAL_COL].sum()
    freed_kcal = max(before_kcal - after_kcal, 0.0)
    if freed_kcal > 0:
        g = _redistribute_even_kcal(
            g,
            freed_kcal,
            ["Legumes", "All vegetables", "Fruits"],
        )
        g = recalc_nutrients(g, densities, nut_cols)
    return g


def build_ani_scenario(
    df_base: pd.DataFrame,
    rate: float,
    scen_name: str,
    baseline_kcal_map: Dict[Tuple[str, str], float],
    baseline_grain_g_map: Dict[Tuple[str, str], float],
    densities: pd.DataFrame,
    nut_cols: List[str],
) -> pd.DataFrame:
    """
    Animal-reduction scenarios (Ani-25, Ani-50, Ani-75, Ani-100).

    Logic:
        1) Reduce all animal categories (Meat, Fish, Eggs, Dairy foods)
           by (1 - rate) in grams.
        2) Compute lost kcal and refuel to PLANT_REDIST.
        3) Match original total energy isocalorically via plant foods.
        4) Enforce cap on Whole grains = 1.10 × baseline_g, and redirect
           excess energy to legumes/vegetables/fruits.
    """
    df = df_base.copy()
    results = []

    for (sex, age), grp in df.groupby(["Gender", "Group"], sort=False):
        g = grp.copy()
        target_kcal = baseline_kcal_map[(sex, age)]

        # baseline nutrients
        g = recalc_nutrients(g, densities, nut_cols)

        # 1) animal reduction
        ani_mask = g["Visualization category"].isin(ANIMAL_CATS)
        ani_kcal_before = g.loc[ani_mask, KCAL_COL].sum()
        g.loc[ani_mask, "Consumption_g"] *= (1.0 - rate)
        g = recalc_nutrients(g, densities, nut_cols)

        # 2) redistribute lost kcal to plants
        ani_kcal_after = g.loc[ani_mask, KCAL_COL].sum()
        lost_kcal = max(ani_kcal_before - ani_kcal_after, 0.0)
        if lost_kcal > 0:
            g = _redistribute_even_kcal(g, lost_kcal, PLANT_REDIST)
            g = recalc_nutrients(g, densities, nut_cols)

        # 2.5) enforce grain cap & rebalance
        g = enforce_grain_cap_and_rebalance(
            g,
            densities,
            nut_cols,
            sex,
            age,
            baseline_grain_g_map,
            cap_ratio=1.10,
        )

        # 3) match total energy isocalorically (plants)
        gap = target_kcal - g[KCAL_COL].sum()
        if abs(gap) > 1e-6:
            g = _redistribute_even_kcal(g, gap, PLANT_REDIST)
            g = recalc_nutrients(g, densities, nut_cols)

        # 3.5) enforce grain cap again for boundary cases
        g = enforce_grain_cap_and_rebalance(
            g,
            densities,
            nut_cols,
            sex,
            age,
            baseline_grain_g_map,
            cap_ratio=1.10,
        )

        results.append(g)

    out = pd.concat(results, ignore_index=True)
    out["Scenario"] = scen_name
    return out


# =============================================================================
# 7. WASHOKU HELPERS
# =============================================================================

def washoku_targets(e_req_kcal: float) -> Dict[str, float]:
    """Compute WASHOKU target grams / calcium at given energy requirement."""
    r = e_req_kcal / BASE_REF_KCAL
    return {
        "staple_target_g": BASE_STAPLE_G_PER_SV * r * STAPLE_SV,
        "side_target_g": BASE_SIDE_G_PER_SV * r * SIDE_SV,
        "main_prot_target_g": BASE_MAIN_PROT_G_PER_SV * r * MAIN_SV,
        "dairy_ca_target_mg": BASE_DAIRY_CA_MG_PER_SV * r * DAIRY_SV,
        "fruit_target_g": BASE_FRUIT_G_PER_SV * r * FRUIT_SV,
        "fish_cap_g": FISH_MAX_G_AT_2000 * r,
        "legume_floor_g": BASE_LEGUME_G_PER_SV * r * LEGUME_SV,
    }


def _protein_density(df_or_dens: pd.DataFrame,
                     idx_rows: pd.Index,
                     prot_col: str) -> Tuple[pd.Series, float]:
    dens = df_or_dens.loc[idx_rows, prot_col].clip(lower=1e-9)
    return dens, dens.mean()


def _scale_to_target_grams(
    df: pd.DataFrame,
    densities: pd.DataFrame,
    nut_cols: List[str],
    cats: List[str],
    target_g: float,
) -> pd.DataFrame:
    mask = df["Visualization category"].isin(cats)
    curr = df.loc[mask, "Consumption_g"].sum()
    if curr <= 0:
        # add grams if target > 0
        if target_g > 0 and mask.any():
            dens = densities.loc[df.index[mask], KCAL_COL].clip(lower=1e-9)
            if dens.sum() > 0:
                # give more grams to lower-density items
                w = (1 / dens) / (1 / dens).sum()
                df.loc[mask, "Consumption_g"] += (target_g * w.fillna(0))
        return recalc_nutrients(df, densities, nut_cols)

    df.loc[mask, "Consumption_g"] *= (target_g / curr)
    return recalc_nutrients(df, densities, nut_cols)


def _scale_to_target_nutrient(
    df: pd.DataFrame,
    densities: pd.DataFrame,
    nut_cols: List[str],
    cats: List[str],
    nutrient_col: str,
    target_val: float,
) -> pd.DataFrame:
    mask = df["Visualization category"].isin(cats)
    curr = df.loc[mask, nutrient_col].sum()
    if curr <= 0:
        if target_val > 0 and mask.any():
            dens = densities.loc[df.index[mask], nutrient_col].clip(lower=1e-9)
            if dens.sum() > 0:
                need_g = target_val / dens.mean()
                w = dens / dens.sum()
                df.loc[mask, "Consumption_g"] += (need_g * w.fillna(0))
        return recalc_nutrients(df, densities, nut_cols)

    df.loc[mask, "Consumption_g"] *= (target_val / curr)
    return recalc_nutrients(df, densities, nut_cols)


def _give_kcal_to_category(
    g: pd.DataFrame,
    densities: pd.DataFrame,
    add_kcal: float,
    cat: str,
    kcal_col: str = KCAL_COL,
) -> Tuple[pd.DataFrame, float]:
    """Add (or subtract if negative) energy to a specific category."""
    if abs(add_kcal) < 1e-12:
        return g, 0.0

    idx = (g["Visualization category"] == cat)
    if not idx.any():
        return g, add_kcal

    cur_g = g.loc[idx, "Consumption_g"].sum()
    cur_kcal = g.loc[idx, kcal_col].sum()

    if cur_g > 0 and cur_kcal > 0:
        target_k = cur_kcal + add_kcal
        if target_k <= 0:
            scale, used = 0.0, -cur_kcal
        else:
            scale, used = target_k / cur_kcal, add_kcal
        g.loc[idx, "Consumption_g"] *= scale
        return g, (add_kcal - used)

    # currently zero grams but need to add
    dens = densities.loc[g.index[idx], kcal_col].clip(lower=1e-9)
    kcal_per_g = dens.mean()
    if (not np.isfinite(kcal_per_g)) or kcal_per_g <= 0 or add_kcal <= 0:
        return g, add_kcal

    add_g = add_kcal / kcal_per_g
    w = dens / dens.sum()
    g.loc[idx, "Consumption_g"] += (add_g * w.fillna(0))
    return g, 0.0


def _add_protein_via_category(
    g: pd.DataFrame,
    densities: pd.DataFrame,
    nut_cols: List[str],
    category: str,
    add_prot_g: float,
    prot_col: str,
) -> Tuple[pd.DataFrame, float]:
    if add_prot_g <= 0:
        return g, 0.0
    idx = (g["Visualization category"] == category)
    if not idx.any():
        return g, add_prot_g
    dens, mean_prot_per_g = _protein_density(densities, g.index[idx], prot_col)
    need_g = add_prot_g / max(mean_prot_per_g, 1e-9)
    w = dens / dens.sum()
    g.loc[idx, "Consumption_g"] += (need_g * w.fillna(0))
    g = recalc_nutrients(g, densities, nut_cols)
    return g, 0.0


def _add_protein_via_fish_with_cap(
    g: pd.DataFrame,
    densities: pd.DataFrame,
    nut_cols: List[str],
    add_prot_g: float,
    prot_col: str,
    fish_cap_g: float,
) -> Tuple[pd.DataFrame, float]:
    """Prioritize filling protein deficit via Fish, not exceeding fish_cap_g."""
    if add_prot_g <= 0:
        return g, 0.0
    idx = (g["Visualization category"] == "Fish")
    if not idx.any():
        return g, add_prot_g

    cur_g = g.loc[idx, "Consumption_g"].sum()
    room_g = max(fish_cap_g - cur_g, 0.0)
    if room_g <= 1e-9:
        return g, add_prot_g

    dens, mean_prot_per_g = _protein_density(densities, g.index[idx], prot_col)
    max_addable_prot = mean_prot_per_g * room_g
    give_prot = min(add_prot_g, max_addable_prot)
    if give_prot <= 0:
        return g, add_prot_g

    need_g = give_prot / max(mean_prot_per_g, 1e-9)
    w = dens / dens.sum()
    g.loc[idx, "Consumption_g"] += (need_g * w.fillna(0))
    g = recalc_nutrients(g, densities, nut_cols)
    return g, (add_prot_g - give_prot)


def _rebalance_to_isocaloric_staple_capped(
    g: pd.DataFrame,
    densities: pd.DataFrame,
    nut_cols: List[str],
    target_kcal: float,
    prot_col: str,
    ca_col: str,
    veg_floor_g: float,
    fruit_floor_g: float,
    meat_prot_floor_g: float,
    dairy_ca_floor_mg: float,
    staple_target_g: float,
    staple_cap_ratio: float = STAPLE_OVER_TARGET_CAP,
    fish_cap_g: float = None,
    bev_floor_k: float = 0.0,
    add_floor_k: float = 0.0,
) -> pd.DataFrame:
    """
    Final isocaloric rebalancing for WASHOKU, with:
      - staple cap (whole grains),
      - beverage/additive lower floors (after halving),
      - protection for vegetables, fruits, dairy calcium, meat protein.
    """
    KCAL = KCAL_COL
    staple_cap_g = staple_target_g * staple_cap_ratio
    if fish_cap_g is None:
        fish_cap_g = FISH_MAX_G_AT_2000 * (target_kcal / BASE_REF_KCAL)

    def clamp_staple_to_cap_and_redirect():
        """If Whole grains exceed cap, scale back and redistribute freed kcal."""
        nonlocal g
        mask_staple = g["Visualization category"].isin(WASHOKU_MAP["STAPLE"])
        cur_g = g.loc[mask_staple, "Consumption_g"].sum()
        if cur_g <= staple_cap_g + 1e-6:
            return
        ratio = max(staple_cap_g, 0.0) / max(cur_g, 1e-9)
        g.loc[mask_staple, "Consumption_g"] *= ratio
        g = recalc_nutrients(g, densities, nut_cols)

        gap = target_kcal - g[KCAL].sum()
        if gap > 1e-6:
            add_order = ["Fish", "Eggs", "Legumes", "All vegetables", "Fruits"]
            per = gap / len(add_order)
            for cat in add_order:
                if cat == "Fish":
                    cur_fish_g = g.loc[
                        g["Visualization category"] == "Fish",
                        "Consumption_g",
                    ].sum()
                    room_g = max(fish_cap_g - cur_fish_g, 0.0)
                    if room_g <= 1e-6:
                        continue
                    kcal_per_g = densities.loc[
                        g.index[g["Visualization category"] == "Fish"], KCAL
                    ].clip(lower=1e-9).mean()
                    give = min(per, gap, room_g * max(kcal_per_g, 1e-9))
                    g, _ = _give_kcal_to_category(g, densities, give, "Fish")
                else:
                    g, _ = _give_kcal_to_category(g, densities, per, cat)
            g = recalc_nutrients(g, densities, nut_cols)

    # First, clamp beverages / additives to upper caps, then ensure floors
    for cat, floor_k, cap_share in [
        ("Beverage & Alcohol", bev_floor_k, BEV_ALC_MAX_SHARE),
        ("Additives", add_floor_k, SUGAR_MAX_SHARE),
    ]:
        cur_k = g.loc[g["Visualization category"] == cat, KCAL].sum()
        cap_k = cap_share * target_kcal
        if cur_k > cap_k and cur_k > 0:
            g, _ = _give_kcal_to_category(g, densities, -(cur_k - cap_k), cat)
            g = recalc_nutrients(g, densities, nut_cols)
            cur_k = g.loc[g["Visualization category"] == cat, KCAL].sum()
        if cur_k < floor_k - 1e-6:
            g, _ = _give_kcal_to_category(g, densities, (floor_k - cur_k), cat)
            g = recalc_nutrients(g, densities, nut_cols)

    # Enforce staple cap first if already exceeded
    clamp_staple_to_cap_and_redirect()

    # Iterate back to isocaloric target
    for _ in range(30):
        cur = g[KCAL].sum()
        gap = target_kcal - cur
        if abs(gap) <= KCAL_TOL:
            break

        if gap > 0:
            # Add energy: Fish → Legumes → Eggs → Vegetables → Fruits → Whole grains
            add_order = ["Fish", "Legumes", "Eggs", "All vegetables", "Fruits", "Whole grains"]
            step = max(gap * 0.7, 30.0)

            for cat in add_order:
                if gap <= KCAL_TOL:
                    break

                if cat == "Fish":
                    cur_fish_g = g.loc[
                        g["Visualization category"] == "Fish",
                        "Consumption_g",
                    ].sum()
                    room_g = max(fish_cap_g - cur_fish_g, 0.0)
                    if room_g <= 1e-6:
                        continue
                    kcal_per_g = densities.loc[
                        g.index[g["Visualization category"] == "Fish"], KCAL
                    ].clip(lower=1e-9).mean()
                    max_k_add = room_g * max(kcal_per_g, 1e-9)
                    if max_k_add <= 1e-6:
                        continue
                    give = min(step, gap, max_k_add)

                elif cat == "Whole grains":
                    cur_staple_g = g.loc[
                        g["Visualization category"] == "Whole grains",
                        "Consumption_g",
                    ].sum()
                    if cur_staple_g >= staple_cap_g - 1e-6:
                        continue
                    kcal_per_g = densities.loc[
                        g.index[g["Visualization category"] == "Whole grains"], KCAL
                    ].clip(lower=1e-9).mean()
                    max_k_add = max(
                        0.0,
                        (staple_cap_g - cur_staple_g) * max(kcal_per_g, 1e-9),
                    )
                    if max_k_add <= 1e-6:
                        continue
                    give = min(step, gap, max_k_add)

                else:
                    give = min(step, gap)

                g, _ = _give_kcal_to_category(g, densities, give, cat)
                g = recalc_nutrients(g, densities, nut_cols)
                gap = target_kcal - g[KCAL].sum()

            clamp_staple_to_cap_and_redirect()
            # ensure fish cap
            cur_fish_g = g.loc[
                g["Visualization category"] == "Fish",
                "Consumption_g",
            ].sum()
            if cur_fish_g > fish_cap_g + 1e-6:
                idx_fish = (g["Visualization category"] == "Fish")
                ratio = max(fish_cap_g, 0.0) / max(cur_fish_g, 1e-9)
                g.loc[idx_fish, "Consumption_g"] *= ratio
                g = recalc_nutrients(g, densities, nut_cols)

        else:
            # Reduce energy according to SUBTRACT_PRIORITY
            need = -gap
            for cat in SUBTRACT_PRIORITY:
                if need <= KCAL_TOL:
                    break
                if cat in ["All vegetables", "Fruits", "Fish", TUBER_CAT]:
                    continue
                if cat == "Dairy foods":
                    if (
                        g.loc[g["Visualization category"] == cat, ca_col].sum()
                        <= dairy_ca_floor_mg
                    ):
                        continue
                if cat == "Meat":
                    if (
                        g.loc[g["Visualization category"] == cat, prot_col].sum()
                        <= meat_prot_floor_g
                    ):
                        continue
                if cat == "Beverage & Alcohol":
                    if (
                        g.loc[g["Visualization category"] == cat, KCAL].sum()
                        <= bev_floor_k + 1e-6
                    ):
                        continue
                if cat == "Additives":
                    if (
                        g.loc[g["Visualization category"] == cat, KCAL].sum()
                        <= add_floor_k + 1e-6
                    ):
                        continue

                avail = g.loc[g["Visualization category"] == cat, KCAL].sum()
                if avail <= 0:
                    continue
                take = min(need, avail, max(need * 0.7, 30.0))
                g, _ = _give_kcal_to_category(g, densities, -take, cat)
                g = recalc_nutrients(g, densities, nut_cols)
                need -= take

            clamp_staple_to_cap_and_redirect()

    # ensure beverage/additive floors after rebalancing
    for cat, floor_k in [
        ("Beverage & Alcohol", bev_floor_k),
        ("Additives", add_floor_k),
    ]:
        cur_k = g.loc[g["Visualization category"] == cat, KCAL].sum()
        if cur_k < floor_k - 1e-6:
            g, _ = _give_kcal_to_category(g, densities, (floor_k - cur_k), cat)
            g = recalc_nutrients(g, densities, nut_cols)

    return g


def build_washoku(
    df_base: pd.DataFrame,
    name: str,
    base_kcal_map: Dict[Tuple[str, str], float],
    baseline_veg_map: Dict[Tuple[str, str], float],
    baseline_fruit_map: Dict[Tuple[str, str], float],
    baseline_legume_map: Dict[Tuple[str, str], float],
    baseline_tuber_map: Dict[Tuple[str, str], float],
    baseline_bev_share: Dict[Tuple[str, str], float],
    baseline_add_share: Dict[Tuple[str, str], float],
    densities: pd.DataFrame,
    nut_cols: List[str],
    prot_col: str,
    ca_col: str,
) -> pd.DataFrame:
    """Construct WASHOKU scenario for all gender-age groups."""
    out = []

    for (sex, age), grp in df_base.groupby(["Gender", "Group"], sort=False):
        g = grp.copy()
        e_req = base_kcal_map[(sex, age)]
        tgt = washoku_targets(e_req)
        g = recalc_nutrients(g, densities, nut_cols)

        # (0) Fix Tubers to baseline grams
        tuber_floor = baseline_tuber_map.get((sex, age), 0.0)
        g = _scale_to_target_grams(g, densities, nut_cols, [TUBER_CAT], tuber_floor)

        # (0.1) Set beverages/additives to half of baseline kcal (with caps)
        bev_half_k = 0.5 * baseline_bev_share.get((sex, age), 0.0) * e_req
        add_half_k = 0.5 * baseline_add_share.get((sex, age), 0.0) * e_req

        bev_half_k = min(bev_half_k, BEV_ALC_MAX_SHARE * e_req)
        add_half_k = min(add_half_k, SUGAR_MAX_SHARE * e_req)

        cur_bev_k = g.loc[
            g["Visualization category"] == "Beverage & Alcohol",
            KCAL_COL,
        ].sum()
        cur_add_k = g.loc[
            g["Visualization category"] == "Additives",
            KCAL_COL,
        ].sum()

        if abs(cur_bev_k - bev_half_k) > 1e-6:
            g, _ = _give_kcal_to_category(
                g, densities, bev_half_k - cur_bev_k, "Beverage & Alcohol"
            )
            g = recalc_nutrients(g, densities, nut_cols)
        if abs(cur_add_k - add_half_k) > 1e-6:
            g, _ = _give_kcal_to_category(
                g, densities, add_half_k - cur_add_k, "Additives"
            )
            g = recalc_nutrients(g, densities, nut_cols)

        # (A) Vegetables / Fruits: max(WASHOKU target, baseline grams)
        veg_floor = baseline_veg_map.get((sex, age), 0.0)
        fruit_floor = baseline_fruit_map.get((sex, age), 0.0)

        g = _scale_to_target_grams(
            g,
            densities,
            nut_cols,
            WASHOKU_MAP["SIDE"],
            max(tgt["side_target_g"], veg_floor),
        )
        g = _scale_to_target_grams(
            g,
            densities,
            nut_cols,
            WASHOKU_MAP["FRUIT"],
            max(tgt["fruit_target_g"], fruit_floor),
        )

        # (A.5) Legumes: max(WASHOKU legume floor, baseline grams)
        g = _scale_to_target_grams(
            g,
            densities,
            nut_cols,
            ["Legumes"],
            max(tgt["legume_floor_g"], baseline_legume_map.get((sex, age), 0.0)),
        )

        # (B) Main-dish protein: fish priority → legumes → eggs
        main_target = tgt["main_prot_target_g"]
        fish_cap_g = tgt["fish_cap_g"]

        def prot_sum(cats: List[str]) -> float:
            return g.loc[g["Visualization category"].isin(cats), prot_col].sum()

        prot_fish = prot_sum(["Fish"])
        prot_egg = prot_sum(["Eggs"])
        prot_leg = prot_sum(["Legumes"])
        prot_meat = prot_sum(["Meat"])
        prot_total_now = prot_fish + prot_egg + prot_leg + prot_meat

        # Fill deficit via fish (up to cap) → legumes → eggs
        deficit = max(main_target - prot_total_now, 0.0)
        if deficit > 0:
            g, deficit = _add_protein_via_fish_with_cap(
                g, densities, nut_cols, deficit, prot_col, fish_cap_g
            )
        if deficit > 1e-9:
            g, deficit = _add_protein_via_category(
                g, densities, nut_cols, "Legumes", deficit, prot_col
            )
        if deficit > 1e-9:
            g, deficit = _add_protein_via_category(
                g, densities, nut_cols, "Eggs", deficit, prot_col
            )

        # If excess main protein: reduce above floor from meat → eggs → legumes
        g = recalc_nutrients(g, densities, nut_cols)
        prot_fish = prot_sum(["Fish"])
        prot_egg = prot_sum(["Eggs"])
        prot_leg = prot_sum(["Legumes"])
        prot_meat = prot_sum(["Meat"])
        excess = prot_fish + prot_egg + prot_leg + prot_meat - main_target
        if excess > 1e-9:
            for cat in ["Meat", "Eggs", "Legumes"]:
                if excess <= 1e-6:
                    break
                idx = (g["Visualization category"] == cat)
                if not idx.any():
                    continue
                cur_prot = g.loc[idx, prot_col].sum()
                if cat == "Meat":
                    meat_floor = MEAT_MAIN_PROT_SHARE_MIN * main_target
                    cur_prot = max(cur_prot - meat_floor, 0.0)
                if cur_prot <= 1e-9:
                    continue
                take_prot = min(excess, cur_prot)
                dens = densities.loc[g.index[idx], prot_col].clip(lower=1e-9)
                mean_prot_per_g = dens.mean()
                take_g = take_prot / max(mean_prot_per_g, 1e-9)
                total_g = g.loc[idx, "Consumption_g"].sum()
                if total_g > 0:
                    scale = max((total_g - take_g) / total_g, 0.0)
                    g.loc[idx, "Consumption_g"] *= scale
                    g = recalc_nutrients(g, densities, nut_cols)
                    excess -= take_prot

        # Meat minimum share
        meat_floor = MEAT_MAIN_PROT_SHARE_MIN * main_target
        cur_meat_prot = prot_sum(["Meat"])
        if cur_meat_prot < meat_floor - 1e-9:
            add_prot = meat_floor - cur_meat_prot
            g, _ = _add_protein_via_category(
                g, densities, nut_cols, "Meat", add_prot, prot_col
            )

        # Fish minimum share (≥35% main protein, limited by fish_cap_g)
        fish_floor = FISH_MAIN_PROT_SHARE_MIN * main_target
        cur_fish_prot = prot_sum(["Fish"])
        if cur_fish_prot < fish_floor - 1e-9:
            add_prot = fish_floor - cur_fish_prot
            g, _ = _add_protein_via_fish_with_cap(
                g, densities, nut_cols, add_prot, prot_col, fish_cap_g
            )
            g = recalc_nutrients(g, densities, nut_cols)
            # If now over main_target, trim from eggs → legumes (not meat/fish)
            prot_fish = prot_sum(["Fish"])
            prot_egg = prot_sum(["Eggs"])
            prot_leg = prot_sum(["Legumes"])
            prot_meat = prot_sum(["Meat"])
            excess2 = prot_fish + prot_egg + prot_leg + prot_meat - main_target
            for cat in ["Eggs", "Legumes"]:
                if excess2 <= 1e-9:
                    break
                idx = (g["Visualization category"] == cat)
                if not idx.any():
                    continue
                dens = densities.loc[g.index[idx], prot_col].clip(lower=1e-9)
                mean_prot_per_g = dens.mean()
                take_g = min(
                    g.loc[idx, "Consumption_g"].sum(),
                    excess2 / max(mean_prot_per_g, 1e-9),
                )
                if take_g > 1e-9:
                    total_g = g.loc[idx, "Consumption_g"].sum()
                    scale = max((total_g - take_g) / total_g, 0.0)
                    g.loc[idx, "Consumption_g"] *= scale
                    g = recalc_nutrients(g, densities, nut_cols)
                    prot_fish = prot_sum(["Fish"])
                    prot_egg = prot_sum(["Eggs"])
                    prot_leg = prot_sum(["Legumes"])
                    prot_meat = prot_sum(["Meat"])
                    excess2 = prot_fish + prot_egg + prot_leg + prot_meat - main_target

        # (C) Dairy: match calcium target
        g = _scale_to_target_nutrient(
            g,
            densities,
            nut_cols,
            WASHOKU_MAP["DAIRY"],
            ca_col,
            tgt["dairy_ca_target_mg"],
        )

        # (D) Staple (whole grains only; tubers fixed)
        g = _scale_to_target_grams(
            g, densities, nut_cols, WASHOKU_MAP["STAPLE"], tgt["staple_target_g"]
        )

        # (E) Isocaloric rebalancing with staple cap, floors, etc.
        g = _rebalance_to_isocaloric_staple_capped(
            g,
            densities,
            nut_cols,
            e_req,
            prot_col=prot_col,
            ca_col=ca_col,
            veg_floor_g=max(
                tgt["side_target_g"],
                baseline_veg_map.get((sex, age), 0.0),
            ),
            fruit_floor_g=max(
                tgt["fruit_target_g"],
                baseline_fruit_map.get((sex, age), 0.0),
            ),
            meat_prot_floor_g=MEAT_MAIN_PROT_SHARE_MIN * main_target,
            dairy_ca_floor_mg=tgt["dairy_ca_target_mg"],
            staple_target_g=tgt["staple_target_g"],
            staple_cap_ratio=STAPLE_OVER_TARGET_CAP,
            fish_cap_g=tgt["fish_cap_g"],
            bev_floor_k=bev_half_k,
            add_floor_k=add_half_k,
        )
        g = recalc_nutrients(g, densities, nut_cols)

        # (F) Fix Tubers to baseline again (and re-tune isocaloric)
        g = _scale_to_target_grams(
            g, densities, nut_cols, [TUBER_CAT], tuber_floor
        )
        g = _rebalance_to_isocaloric_staple_capped(
            g,
            densities,
            nut_cols,
            e_req,
            prot_col=prot_col,
            ca_col=ca_col,
            veg_floor_g=max(
                tgt["side_target_g"],
                baseline_veg_map.get((sex, age), 0.0),
            ),
            fruit_floor_g=max(
                tgt["fruit_target_g"],
                baseline_fruit_map.get((sex, age), 0.0),
            ),
            meat_prot_floor_g=MEAT_MAIN_PROT_SHARE_MIN * main_target,
            dairy_ca_floor_mg=tgt["dairy_ca_target_mg"],
            staple_target_g=tgt["staple_target_g"],
            staple_cap_ratio=STAPLE_OVER_TARGET_CAP,
            fish_cap_g=tgt["fish_cap_g"],
            bev_floor_k=bev_half_k,
            add_floor_k=add_half_k,
        )
        g = recalc_nutrients(g, densities, nut_cols)

        g["Scenario"] = name
        out.append(g)

    return pd.concat(out, ignore_index=True)


# =============================================================================
# 8. MAIN PIPELINE
# =============================================================================

def main():
    # --- load baseline data ---
    df0, nut_cols, densities = load_data(DATA_COMBINED_XLSX, YEAR)

    # Flex tags for df0 (used by Flex and sugar cap)
    df0["flex_tag"] = df0.apply(tag_for_flex, axis=1)

    # baseline kcal per gender-age (Original)
    baseline_kcal_map = (
        df0.groupby(["Gender", "Group"])[KCAL_COL].sum().to_dict()
    )

    # baseline Whole grains grams for grain caps in Ani
    baseline_grain_g_map = (
        df0[df0["Visualization category"] == "Whole grains"]
        .groupby(["Gender", "Group"])["Consumption_g"]
        .sum()
        .to_dict()
    )

    # --- build non-WASHOKU scenarios ---
    scenarios = ["Original", "Flex", "PSC", "VGT", "VGN"]
    frames = [
        build_scenario(df0, s, baseline_kcal_map, densities, nut_cols)
        for s in scenarios
    ]

    ani_specs = {
        "Ani-25": 0.25,
        "Ani-50": 0.50,
        "Ani-75": 0.75,
        "Ani-100": 1.00,
    }
    frames_ani = [
        build_ani_scenario(
            df0,
            rate,
            name,
            baseline_kcal_map,
            baseline_grain_g_map,
            densities,
            nut_cols,
        )
        for name, rate in ani_specs.items()
    ]

    frames_all = frames + frames_ani

    OUT_SCENARIO_XLSX.parent.mkdir(parents=True, exist_ok=True)

    # overwrite the scenario file first
    with pd.ExcelWriter(OUT_SCENARIO_XLSX, engine="xlsxwriter") as writer:
        for df_s in frames_all:
            sheet = df_s["Scenario"].iloc[0]
            df_s.to_excel(writer, sheet_name=sheet, index=False)

    print(
        f"[INFO] Base scenarios (Original, Flex, PSC, VGT, VGN, Ani-*) "
        f"written to {OUT_SCENARIO_XLSX}"
    )

    # --- WASHOKU: use Original sheet in scenario file if present; otherwise df0 ---
    try:
        xls_exist = pd.ExcelFile(OUT_SCENARIO_XLSX)
        has_original = "Original" in xls_exist.sheet_names
    except Exception:
        has_original = False

    base = (
        pd.read_excel(OUT_SCENARIO_XLSX, sheet_name="Original")
        if has_original
        else df0.copy()
    )
    base["Visualization category"] = base["Visualization category"].map(
        canon_category
    )

    base_kcal_map = (
        base.groupby(["Gender", "Group"])[KCAL_COL].sum().to_dict()
    )
    baseline_veg_map = (
        base[base["Visualization category"] == "All vegetables"]
        .groupby(["Gender", "Group"])["Consumption_g"]
        .sum()
        .to_dict()
    )
    baseline_fruit_map = (
        base[base["Visualization category"] == "Fruits"]
        .groupby(["Gender", "Group"])["Consumption_g"]
        .sum()
        .to_dict()
    )
    baseline_legume_map = (
        base[base["Visualization category"] == "Legumes"]
        .groupby(["Gender", "Group"])["Consumption_g"]
        .sum()
        .to_dict()
    )
    baseline_tuber_map = (
        base[base["Visualization category"] == TUBER_CAT]
        .groupby(["Gender", "Group"])["Consumption_g"]
        .sum()
        .to_dict()
    )

    def _kshare_map(df: pd.DataFrame, cat: str) -> Dict[Tuple[str, str], float]:
        k = (
            df[df["Visualization category"] == cat]
            .groupby(["Gender", "Group"])[KCAL_COL]
            .sum()
        )
        tot = df.groupby(["Gender", "Group"])[KCAL_COL].sum()
        return (k / tot).fillna(0.0).to_dict()

    baseline_bev_share = _kshare_map(base, "Beverage & Alcohol")
    baseline_add_share = _kshare_map(base, "Additives")

    # detect protein and calcium columns
    PROT_COL = detect_col(base, r"(?:^|\b)(protein|prot|たんぱく)")
    CA_COL = detect_col(base, r"(?:^calcium\b)|(?:^ca$)|カルシウム")
    if PROT_COL is None or CA_COL is None:
        raise ValueError("Protein or Calcium column not found in input data.")

    # recompute densities for base (after canonical mapping)
    meta_cols = [
        "Year", "Gender", "Food_orig", "CleanFood", "Group", "Consumption_g",
        "Food_map", "IDEA製品コード", "食品番号", "Scenario", "Visualization category"
    ]
    nut_cols_base = [c for c in base.columns if c not in meta_cols]
    densities_base = base[nut_cols_base].div(
        base["Consumption_g"].replace(0, np.nan),
        axis=0
    )

    df_washoku = build_washoku(
        base,
        name="WASHOKU",
        base_kcal_map=base_kcal_map,
        baseline_veg_map=baseline_veg_map,
        baseline_fruit_map=baseline_fruit_map,
        baseline_legume_map=baseline_legume_map,
        baseline_tuber_map=baseline_tuber_map,
        baseline_bev_share=baseline_bev_share,
        baseline_add_share=baseline_add_share,
        densities=densities_base,
        nut_cols=nut_cols_base,
        prot_col=PROT_COL,
        ca_col=CA_COL,
    )

    # append/replace WASHOKU sheet
    try:
        with pd.ExcelWriter(
            OUT_SCENARIO_XLSX,
            engine="openpyxl",
            mode="a",
            if_sheet_exists="replace",
        ) as writer:
            df_washoku.to_excel(writer, sheet_name="WASHOKU", index=False)
        print(f"[INFO] WASHOKU sheet written to {OUT_SCENARIO_XLSX}.")
    except TypeError:
        # Older pandas: manual sheet removal if necessary
        if OUT_SCENARIO_XLSX.exists():
            wb = load_workbook(OUT_SCENARIO_XLSX)
            if "WASHOKU" in wb.sheetnames:
                del wb["WASHOKU"]
            wb.save(OUT_SCENARIO_XLSX)
        with pd.ExcelWriter(
            OUT_SCENARIO_XLSX, engine="openpyxl", mode="a"
        ) as writer:
            df_washoku.to_excel(writer, sheet_name="WASHOKU", index=False)
        print(
            f"[INFO] WASHOKU sheet written (compat mode) to {OUT_SCENARIO_XLSX}."
        )


if __name__ == "__main__":
    main()
