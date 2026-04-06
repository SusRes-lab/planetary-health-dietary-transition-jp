# -*- coding: utf-8 -*-
"""
End-to-end pipeline for:
1) Enumerating recipe-based menus with nutrient constraints， covering data from MC robustness + environmental footprints + price.
2) Building animal-reduction and "simple washoku" scenarios, summarizing env/price and computing health PIF.
3) Plotting scenario percentile bands (GHG, eutrophication, water, land, price, PIF).

"""

import time
import math
import re
import ast
from glob import glob
from pathlib import Path
from typing import Dict, List, Tuple, Optional

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb

# =============================================================================
# Global configuration
# =============================================================================

# --- Input data paths (edit if needed) ---
RECIPES_XLSX = Path("/Users/liqiao/Desktop/UTokyo/Food/2024_recipes/388Recipes/classification_recipe.xlsx")
POP_DRI_CSV  = Path("/Users/liqiao/Desktop/UTokyo/Food/【2025】government_data/Population-weighted_DRI.csv")
ENV_CSV      = Path("/Users/liqiao/Desktop/UTokyo/Food/【2025】government_data/out_env_fixed/recipe_environment_footprints_percap.csv")

# Base output directory (used by all stages)
BASE_DIR     = Path("/Users/liqiao/Desktop/UTokyo/Food/【2025】government_data/Part 4/menus_out_1020")
BASE_DIR.mkdir(parents=True, exist_ok=True)

# Stage-1 output directory (same as BASE_DIR; you can change if needed)
OUT_DIR      = BASE_DIR

# CRA / external baseline
EXTERNAL_BASELINE_CSV = Path("/Users/liqiao/Desktop/UTokyo/Food/【2025】government_data/Part 4/original_baseline_baskets.csv")
POP_WEIGHTS_CSV       = BASE_DIR / "pop_weights.csv"
CRA_PARAMS_CSV        = Path("/Users/liqiao/Desktop/UTokyo/Food/【2025】government_data/Part 3/cra_params_recommended.csv")

# =============================================================================
# Shared constants
# =============================================================================

# Planetary boundaries per person per day
PB = {
    'GHG (kg CO2e)': 1.76,
    'Land (m2*yr)': 3.4,
    'Blue water (m3)': 1.32,
    'Eutrophication (kg P-PO4eq)': 2.0e-2
}

# Recipe sheets and base columns
RECIPE_SHEETS = ['Main_dish', 'Staple_dish', 'Side_dish', 'Soup', 'Dessert', 'Staple_food']
RECIPE_COLS_BASE = [
    'recipe_id', 'recipe_name', 'servings',
    'Energy (kcal)', 'Protein (g)', 'Total fiber (g)', 'Calcium (mg)', 'Magnesium (mg)',
    'Potassium (mg)', 'Vitamin A (μg)', 'Vitamin C (mg)', 'Salt equivalent (g)', 'Cholesterol (mg)',
    'ingredients_category'
]

ENV_COLS = ['GHG (kg CO2e)', 'Land (m2*yr)', 'Blue water (m3)', 'Eutrophication (kg P-PO4eq)']

# Energy and nutrient constraint parameters
C_BENEFIT     = 0.80
C_ENERGY_MIN  = 0.75
C_ENERGY_MAX  = 0.85
C_HARM        = 1.1
CORE_SHARE_MODE = True

# Enumeration scale / structural constraints
MAX_ITEMS     = 9
LIMIT_PER_CAT = 12
MAX_SOLUTIONS = 500000
TIME_LIMIT_S  = 900

MIN_PER_CAT  = {'Staple_food': 1, 'Main_dish': 1, 'Side_dish': 1, 'Soup': 0, 'Dessert': 0, 'Staple_dish': 0}
MAX_PER_CAT  = {'Staple_food': 3, 'Main_dish': 4, 'Side_dish': 6, 'Soup': 3, 'Dessert': 3, 'Staple_dish': 3}
EXPAND_MULTIPLIERS = {'Staple_food': [1, 2]}

# Robustness and Monte Carlo
ALPHA       = 0.90
BETA        = 1.10
MC_CONF     = 0.95
MC_THRESH   = 0.95
MC_BATCH    = 200
MC_MAX_N    = 3000
MC_MU       = 1.0
MC_SIGMA    = 0.15
MC_LOW      = 0.9
MC_HIGH     = 1.1

# 14-category grams (for diet-structure labels and animal-reduction scenarios)
SOURCE_CATS_14 = [
    "野菜類", "きのこ類", "豆類", "穀類", "果実類", "藻類",
    "牛肉", "豚肉", "加工肉", "ひき肉", "鶏肉", "魚介類", "卵類", "乳類"
]
EXTRA_MEAT_KEYS = set()

# Shared RNG
_rng = np.random.default_rng(0)

# =============================================================================
# Small utility helpers (shared by stages)
# =============================================================================

def safe_num(s):
    return pd.to_numeric(s, errors="coerce")

def z_for_conf(conf=0.95):
    table = {0.90: 1.645, 0.95: 1.960, 0.99: 2.576}
    return table.get(round(conf, 2), 1.960)

def wilson_ci(s, n, conf=0.95):
    if n == 0:
        return (0.0, 1.0)
    z = z_for_conf(conf)
    ph = s / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    r = z * math.sqrt((ph * (1 - ph) + z * z / (4 * n)) / n) / d
    return max(0.0, c - r), min(1.0, c + r)

def random_multipliers(n_items, n_draws, mu=1.0, sigma=0.15, low=0.9, high=1.1):
    X = _rng.normal(mu, sigma, size=(n_draws, n_items))
    return np.clip(X, low, high)

def parse_multiplier(name: str) -> int:
    m = re.search(r"[×xX]\s*(\d+)$", str(name) if pd.notna(name) else "")
    return int(m.group(1)) if m else 1

def strip_multiplier_suffix(name: str) -> str:
    return re.sub(r"[×xX]\s*\d+$", "", str(name)).strip()

def safe_literal_eval(x):
    if isinstance(x, dict):
        return x
    if pd.isna(x):
        return {}
    s = str(x).strip()
    if not s:
        return {}
    try:
        return ast.literal_eval(s)
    except Exception:
        s2 = s.replace("None", "0")
        try:
            return ast.literal_eval(s2)
        except Exception:
            return {}

def write_csv_chunked(df: pd.DataFrame, base_path: Path, rows_per_file: int = 50000, index: bool = False, encoding: str = "utf-8-sig"):
    base_path = Path(base_path)
    stem, suffix = base_path.stem, base_path.suffix
    n_rows = len(df)
    if n_rows <= rows_per_file:
        df.to_csv(base_path, index=index, encoding=encoding)
        print(f"[save] {base_path} ({n_rows} rows)")
        return
    n_parts = int(np.ceil(n_rows / rows_per_file))
    for i in range(n_parts):
        sub = df.iloc[i * rows_per_file:(i + 1) * rows_per_file]
        fp = base_path.with_name(f"{stem}_part{(i + 1):03d}{suffix}")
        sub.to_csv(fp, index=index, encoding=encoding)
        print(f"[save] {fp} ({len(sub)} rows)")
    print(f"[save] total {n_rows} rows into {n_parts} parts for {stem}{suffix}")

def safe_left_merge(left: pd.DataFrame, right: pd.DataFrame, on: str) -> pd.DataFrame:
    lcols = set(left.columns)
    rcols = [c for c in right.columns if c != on]
    keep_r = [c for c in rcols if c not in lcols]
    if not keep_r:
        return left.merge(right[[on]], on=on, how="left")
    return left.merge(right[[on] + keep_r], on=on, how="left")

def ensure_numeric_cols(df: pd.DataFrame, cols):
    df = df.copy()
    for c in cols:
        if c not in df.columns:
            df[c] = 0.0
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    return df

def read_concat(glob_pat: str, usecols=None):
    files = sorted(glob(glob_pat))
    if not files:
        return None
    parts = []
    for f in files:
        parts.append(pd.read_csv(f, usecols=usecols, low_memory=False))
    return pd.concat(parts, ignore_index=True)

# =============================================================================
# STAGE 1: Recipe enumeration → MC/robust → env + grams14 + labels + price
# =============================================================================

USED_COLS: List[str] = []
NUTRIENTS_MIN: List[str] = []

def load_recipes_with_env_and_grams(xlsx_path: Path, env_csv: Path) -> pd.DataFrame:
    xls = pd.ExcelFile(xlsx_path)
    frames = []
    grams_weight_cols = set(SOURCE_CATS_14) | EXTRA_MEAT_KEYS | {"調味料類", "菓子類", "調理食品類", "嗜好飲料類", "水"}

    for sheet in RECIPE_SHEETS:
        if sheet not in xls.sheet_names:
            continue
        df = pd.read_excel(xlsx_path, sheet_name=sheet)

        # Ensure base columns
        for c in RECIPE_COLS_BASE:
            if c not in df.columns:
                df[c] = "" if c == "ingredients_category" else 0.0

        sub = df[[c for c in RECIPE_COLS_BASE if c in df.columns]].copy()
        sub["Category"] = sheet
        sub["source_category"] = df["category"] if "category" in df.columns else np.nan

        price_col = next((c for c in ["price", "Price", "価格", "単価", "一人前価格"] if c in df.columns), None)
        sub["price"] = pd.to_numeric(df[price_col], errors="coerce") if price_col else np.nan

        grams_dicts = df["ingredients_category"].apply(safe_literal_eval)
        for k in grams_weight_cols:
            if k not in sub.columns:
                sub[k] = 0.0

        for i, g in grams_dicts.items():
            if isinstance(g, dict):
                for k, v in g.items():
                    if k in grams_weight_cols:
                        sub.at[i, k] = pd.to_numeric(v, errors="coerce") if v is not None else 0.0

        # Scale ingredient grams by servings → per-person
        sub["servings"] = pd.to_numeric(sub["servings"], errors="coerce")
        sub["servings"] = sub["servings"].where(sub["servings"] > 0, 1.0)
        cols_to_scale = [c for c in grams_weight_cols if c in sub.columns]
        sub.loc[:, cols_to_scale] = sub.loc[:, cols_to_scale].div(sub["servings"], axis=0)

        frames.append(sub)

    rec = pd.concat(frames, ignore_index=True)

    # Convert numeric columns
    for c in rec.columns:
        if c not in ["recipe_id", "recipe_name", "Category", "source_category", "ingredients_category"]:
            rec[c] = pd.to_numeric(rec[c], errors="coerce")
    rec["Salt (g)"] = rec.get("Salt (g)", rec["Salt equivalent (g)"]).astype(float)

    # Merge environment per serving
    env = pd.read_csv(env_csv)
    env_std = env.rename(columns={
        "GHG": "GHG (kg CO2e)",
        "percap_富栄養化": "Eutrophication (kg P-PO4eq)",
        "percap_土地利用(維持)": "Land (m2*yr)",
        "percap_水資源": "Blue water (m3)",
    })
    keep = ["recipe_id", "recipe_name"] + ENV_COLS
    env_std = env_std[[c for c in keep if c in env_std.columns]].copy()
    for c in ENV_COLS:
        env_std[c] = pd.to_numeric(env_std[c], errors="coerce").fillna(0.0)

    key = "recipe_id" if "recipe_id" in rec.columns and "recipe_id" in env_std.columns else "recipe_name"
    rec = rec.merge(
        env_std.drop(columns=[k for k in ["recipe_name"] if k != key], errors="ignore"),
        on=key, how="left"
    )
    return rec

def select_representatives(recipes_raw: pd.DataFrame, limit_per_cat: int) -> pd.DataFrame:
    parts = []
    for cat, g in recipes_raw.groupby("Category"):
        gg = g.copy()
        gg["_score"] = gg.get("Total fiber (g)", 0).fillna(0) - 0.2 * gg.get("Salt (g)", 0).fillna(0)
        parts.append(gg.sort_values("_score", ascending=False).head(limit_per_cat).drop(columns=["_score"]))
    return pd.concat(parts, ignore_index=True)

def expand_multipliers(recipes_small: pd.DataFrame, expand: dict) -> pd.DataFrame:
    num_cols = [
        c for c in recipes_small.columns
        if c not in ["recipe_id", "recipe_name", "Category", "source_category", "ingredients_category"]
    ]
    rows = []
    for _, r in recipes_small.iterrows():
        for m in expand.get(r["Category"], [1]):
            rr = r.copy()
            if m != 1:
                rr["recipe_name"] = f"{rr['recipe_name']} ×{m}"
                for c in num_cols:
                    if c in rr and pd.notna(rr[c]):
                        try:
                            rr[c] = float(rr[c]) * m
                        except Exception:
                            pass
            rows.append(rr)
    return pd.DataFrame(rows).reset_index(drop=True)

def read_population_weighted_dri_csv(csv_path: Path) -> pd.Series:
    df = pd.read_csv(csv_path)
    df.columns = [c.strip() for c in df.columns]
    if "Nutrient" not in df.columns or "Population-weighted DRI (per day)" not in df.columns:
        raise ValueError("Population-weighted DRI CSV must contain 'Nutrient' and 'Population-weighted DRI (per day)'.")

    src2std = {
        "Energy": "Energy (kcal)",
        "Protein": "Protein (g)",
        "Fat": "Fat (g)",
        "Carbohydrate": "Carbohydrate (g)",
        "Total fiber": "Total fiber (g)",
        "Cholesterol": "Cholesterol (mg)",
        "Vitamin A": "Vitamin A (μg)",
        "Vitamin D": "Vitamin D (μg)",
        "Vitamin E": "Vitamin E (mg)",
        "Vitamin K": "Vitamin K (μg)",
        "Vitamin B1": "Vitamin B1 (mg)",
        "Vitamin B2": "Vitamin B2 (mg)",
        "Niacin": "Niacin (mg)",
        "Vitamin B6": "Vitamin B6 (mg)",
        "Vitamin B12": "Vitamin B12 (μg)",
        "Folic acid": "Folic acid (μg)",
        "Pantothenic acid": "Pantothenic acid (mg)",
        "Biotin": "Biotin (μg)",
        "Vitamin C": "Vitamin C (mg)",
        "Potassium": "Potassium (mg)",
        "Calcium": "Calcium (mg)",
        "Magnesium": "Magnesium (mg)",
        "Phosphorus": "Phosphorus (mg)",
        "Iron": "Iron (mg)",
        "Zinc": "Zinc (mg)",
        "Copper": "Copper (mg)",
        "Manganese": "Manganese (mg)",
        "Iodine": "Iodine (μg)",
        "Selenium": "Selenium (μg)",
        "Chromium": "Chromium (μg)",
        "Molybdenum": "Molybdenum (μg)",
        "Salt equivalent": "Salt equivalent (g)",
    }

    vals = {}
    for _, r in df.iterrows():
        n = str(r["Nutrient"]).strip()
        v = pd.to_numeric(r["Population-weighted DRI (per day)"], errors="coerce")
        if n in src2std and pd.notna(v):
            vals[src2std[n]] = float(v)
    for k in ["Energy (kcal)", "Protein (g)", "Total fiber (g)", "Salt equivalent (g)", "Cholesterol (mg)"]:
        vals.setdefault(k, np.nan)
    return pd.Series(vals, name="Both sexes (pop-weighted)")

def build_targets_from_series_dynamic(s: pd.Series):
    tmin, tmax = {}, {}
    E = float(s.get("Energy (kcal)", np.nan))
    if CORE_SHARE_MODE and not np.isnan(E):
        tmin["Energy (kcal)"] = E * C_ENERGY_MIN
        tmax["Energy (kcal)"] = E * C_ENERGY_MAX

    v_salt = float(s.get("Salt equivalent (g)", np.nan))
    v_chol = float(s.get("Cholesterol (mg)", np.nan))
    if not np.isnan(v_salt):
        tmax["Salt (g)"] = v_salt * C_HARM
    if not np.isnan(v_chol):
        tmax["Cholesterol (mg)"] = v_chol * C_HARM

    skip = {"Energy (kcal)", "Salt equivalent (g)", "Cholesterol (mg)"}
    for name, val in s.items():
        if name in skip:
            continue
        if pd.notna(val):
            tmin[name] = float(val) * C_BENEFIT
    return tmin, tmax

def enumerate_one_group(rec_exp: pd.DataFrame, tmin: dict, tmax: dict):
    global USED_COLS

    cols = USED_COLS
    A = rec_exp[cols].to_numpy(dtype=float)
    names = rec_exp["recipe_name"].tolist()
    cats = rec_exp["Category"].tolist()
    mins = np.array([tmin.get(k, -np.inf) for k in cols], dtype=float)
    maxs = np.array([tmax.get(k, np.inf) for k in cols], dtype=float)

    def feasible(tot):
        return not np.any(tot > maxs + 1e-9)

    def meets_min(tot):
        return np.all(tot + 1e-9 >= mins)

    def meets_min_cats(counts):
        return all(counts.get(c, 0) >= MIN_PER_CAT.get(c, 0) for c in MIN_PER_CAT)

    start = time.time()
    sols, det = [], []
    order = np.arange(len(rec_exp))
    stop_flag = False

    def time_up():
        return (time.time() - start) > TIME_LIMIT_S

    def dfs(i, chosen, tot, counts):
        nonlocal stop_flag
        if stop_flag:
            return
        if len(sols) >= MAX_SOLUTIONS or time_up():
            stop_flag = True
            return

        if chosen and len(chosen) <= MAX_ITEMS and meets_min(tot) and meets_min_cats(counts):
            sid = len(sols) + 1
            rec = {"solution_id": sid, "items": len(chosen)}
            for c in MAX_PER_CAT:
                rec[f"n_{c}"] = counts.get(c, 0)
            for j, k in enumerate(cols):
                rec[k] = float(tot[j])
                rec[f"{k}_min"] = float(tmin.get(k, np.nan))
                rec[f"{k}_max"] = float(tmax.get(k, np.nan))
            sols.append(rec)
            for idx in chosen:
                det.append({"solution_id": sid, "recipe_name": names[idx], "Category": cats[idx]})
            if len(sols) >= MAX_SOLUTIONS or time_up():
                stop_flag = True
                return

        if len(chosen) >= MAX_ITEMS:
            return

        for j in range(i, len(order)):
            if stop_flag:
                return
            idx = order[j]
            c = cats[idx]
            if counts.get(c, 0) >= MAX_PER_CAT.get(c, 0):
                continue
            ntot = tot + A[idx]
            if not feasible(ntot):
                continue
            nc = counts.copy()
            nc[c] = nc.get(c, 0) + 1
            dfs(j + 1, chosen + [idx], ntot, nc)
            if stop_flag:
                return

    dfs(0, [], np.zeros(len(cols), dtype=float), {c: 0 for c in MAX_PER_CAT})
    return pd.DataFrame(sols), pd.DataFrame(det)

def eval_robust_and_mc(sum_df: pd.DataFrame, det_df: pd.DataFrame, rec_exp: pd.DataFrame):
    global USED_COLS, NUTRIENTS_MIN
    df = sum_df.copy()
    ok_flags = []

    # Interval robustness check
    for _, r in df.iterrows():
        ok_lower = True
        for k in NUTRIENTS_MIN:
            need = r.get(f"{k}_min", np.nan)
            tot = r.get(k, np.nan)
            if pd.notna(need) and pd.notna(tot) and ALPHA * tot + 1e-9 < need:
                ok_lower = False
                break

        ok_upper = True
        for k in ["Salt (g)", "Cholesterol (mg)", "Energy (kcal)"]:
            cap = r.get(f"{k}_max", np.nan)
            tot = r.get(k, np.nan)
            if pd.notna(cap) and pd.notna(tot) and BETA * tot - 1e-9 > cap:
                ok_upper = False
                break

        ok_flags.append(ok_lower and ok_upper)

    df["robust_interval_ok"] = ok_flags

    # MC pass rate
    vec_map = {r["recipe_name"]: r[USED_COLS].to_numpy(dtype=float) for _, r in rec_exp.iterrows()}
    mc_rates, mc_pass_flags = [], []

    for _, row in df.iterrows():
        sid = row["solution_id"]
        items = det_df[det_df["solution_id"] == sid]["recipe_name"].tolist()
        if not items:
            mc_rates.append(np.nan)
            mc_pass_flags.append(False)
            continue
        try:
            M = np.stack([vec_map[n] for n in items], axis=0)
        except Exception:
            mc_rates.append(np.nan)
            mc_pass_flags.append(False)
            continue

        mins = np.array([row.get(f"{k}_min", np.nan) for k in USED_COLS])
        maxs = np.array([row.get(f"{k}_max", np.nan) for k in USED_COLS])

        idx_ge = [USED_COLS.index(k) for k in NUTRIENTS_MIN if k in USED_COLS]
        idx_le = [i for i, k in enumerate(USED_COLS) if k in {"Energy (kcal)", "Salt (g)", "Cholesterol (mg)"}]

        s = 0
        n = 0
        ok_pass = None
        while n < MC_MAX_N:
            draws = random_multipliers(M.shape[0], MC_BATCH, MC_MU, MC_SIGMA, MC_LOW, MC_HIGH)
            sims = draws @ M

            ge_ok = np.ones(len(sims), dtype=bool)
            if idx_ge:
                ge_ok = np.all(sims[:, idx_ge] + 1e-9 >= mins[idx_ge], axis=1)

            le_ok = np.ones(len(sims), dtype=bool)
            if idx_le:
                le_ok = np.all(sims[:, idx_le] - 1e-9 <= maxs[idx_le], axis=1)

            ok_vec = ge_ok & le_ok
            s += int(ok_vec.sum())
            n += ok_vec.size
            lo, hi = wilson_ci(s, n, conf=MC_CONF)
            if lo >= MC_THRESH:
                ok_pass = True
                break
            if hi < MC_THRESH:
                ok_pass = False
                break

        rate = s / n if n > 0 else np.nan
        mc_rates.append(rate)
        mc_pass_flags.append(bool(ok_pass if ok_pass is not None else (rate >= MC_THRESH if not np.isnan(rate) else False)))

    df["mc_pass_rate"] = mc_rates
    df["mc_pass"] = mc_pass_flags
    return df

def attach_env_and_rank(sum_df: pd.DataFrame, det_df: pd.DataFrame, rec_exp: pd.DataFrame):
    env_per_item = rec_exp[["recipe_name"] + ENV_COLS].copy()
    env_menu = det_df.merge(env_per_item, on="recipe_name", how="left")
    env_agg = env_menu.groupby("solution_id", as_index=False)[ENV_COLS].sum()

    out = sum_df.merge(env_agg, on="solution_id", how="left")
    for k, v in PB.items():
        out[f"{k}_ratio"] = out[k] / v
        out[f"{k}_ok"] = out[k] <= v + 1e-12

    ratios = out[[f"{k}_ratio" for k in PB]].to_numpy(float)
    out["env_max_ratio"] = np.nanmax(ratios, axis=1)
    env_ok_mask = out[[f"{k}_ok" for k in PB]].all(axis=1)
    env_feasible = out[env_ok_mask].sort_values(
        ["env_max_ratio", "mc_pass", "mc_pass_rate"],
        ascending=[True, False, False],
    )
    ranked = out.sort_values(
        ["env_max_ratio", "mc_pass", "mc_pass_rate"],
        ascending=[True, False, False],
    )
    return out, env_feasible, ranked

# Diet-structure labels by grams14

EPS_ZERO = 1e-6
FLEX_ABS_MAX_G = 238.0
FLEX_SHARE_MAX = 0.30
FLEX_PLANT_SHARE_MIN = 0.55

PLANT_KEYS = {"野菜類", "きのこ類", "豆類", "穀類", "果実類", "藻類"}
MEAT_KEYS = {"牛肉", "豚肉", "加工肉", "ひき肉", "鶏肉"}
FISH_KEYS = {"魚介類"}
EGG_KEYS  = {"卵類"}
DAIRY_KEYS = {"乳類"}

def _sum_cols_row(row, keys):
    return float(sum(float(row.get(k, 0.0)) for k in keys))

def build_labels_from_grams14_df(g: pd.DataFrame) -> pd.DataFrame:
    if "solution_id" not in g.columns:
        raise ValueError("grams14 DataFrame must contain solution_id.")
    g = g.copy()
    need_cols = list(PLANT_KEYS | MEAT_KEYS | FISH_KEYS | EGG_KEYS | DAIRY_KEYS)
    for c in need_cols:
        if c not in g.columns:
            g[c] = 0.0
        g[c] = pd.to_numeric(g[c], errors="coerce").fillna(0.0)

    g["g_meat"]   = g.apply(lambda r: _sum_cols_row(r, MEAT_KEYS), axis=1)
    g["g_fish"]   = g.apply(lambda r: _sum_cols_row(r, FISH_KEYS), axis=1)
    g["g_egg"]    = g.apply(lambda r: _sum_cols_row(r, EGG_KEYS), axis=1)
    g["g_dairy"]  = g.apply(lambda r: _sum_cols_row(r, DAIRY_KEYS), axis=1)
    g["g_animal"] = g["g_meat"] + g["g_fish"] + g["g_egg"] + g["g_dairy"]
    g["g_plant"]  = g.apply(lambda r: _sum_cols_row(r, PLANT_KEYS), axis=1)
    g["g_total_known"] = g["g_animal"] + g["g_plant"]

    g["share_animal_total"] = np.where(g["g_total_known"] > 0, g["g_animal"] / g["g_total_known"], np.nan)
    g["share_plant_total"]  = np.where(g["g_total_known"] > 0, g["g_plant"]  / g["g_total_known"], np.nan)

    def classify_row(r):
        g_an = r["g_animal"]
        g_meat = r["g_meat"]
        g_fish = r["g_fish"]
        s_an = r["share_animal_total"]
        s_pl = r["share_plant_total"]

        if g_an <= EPS_ZERO:
            return "vegan"
        if g_meat <= EPS_ZERO and g_fish <= EPS_ZERO:
            return "vegetarian"
        if g_fish > EPS_ZERO and g_meat <= EPS_ZERO:
            return "pescetarian"
        if (
            g_an <= FLEX_ABS_MAX_G
            and (not np.isnan(s_an) and s_an <= FLEX_SHARE_MAX)
            and (not np.isnan(s_pl) and s_pl >= FLEX_PLANT_SHARE_MIN)
        ):
            return "flexitarian"
        return "mixed"

    g["diet_structure"] = g.apply(classify_row, axis=1)
    keep = [
        "solution_id", "diet_structure",
        "g_animal", "g_meat", "g_fish", "g_egg", "g_dairy", "g_plant",
        "g_total_known", "share_animal_total", "share_plant_total",
    ]
    return g[keep].copy()

def read_all_recipe_price(xlsx_path: Path) -> pd.DataFrame:
    xls = pd.ExcelFile(xlsx_path)
    parts = []
    for sh in xls.sheet_names:
        df = pd.read_excel(xlsx_path, sheet_name=sh)
        if "recipe_name" not in df.columns:
            continue
        price_col = next((c for c in ["price", "Price", "価格", "単価", "一人前価格"] if c in df.columns), None)
        if not price_col:
            continue
        sub = df[["recipe_name", price_col]].rename(columns={price_col: "price"}).copy()
        parts.append(sub)
    if not parts:
        return pd.DataFrame(columns=["recipe_name", "price"])
    rp = pd.concat(parts, ignore_index=True)
    rp["price"] = pd.to_numeric(rp["price"], errors="coerce")
    rp["_has_price"] = rp["price"].notna().astype(int)
    rp = (
        rp.sort_values(["recipe_name", "_has_price"], ascending=[True, False])
        .drop_duplicates("recipe_name", keep="first")
        .drop(columns=["_has_price"])
    )
    return rp[["recipe_name", "price"]]

def compute_menu_price(det_df: pd.DataFrame, summary_df: pd.DataFrame, price_map: pd.DataFrame) -> pd.DataFrame:
    det = det_df.copy()
    det["multiplier"] = det["recipe_name"].map(parse_multiplier)
    det["base_name"] = det["recipe_name"].map(strip_multiplier_suffix)
    det = det.merge(price_map.rename(columns={"recipe_name": "base_name"}), on="base_name", how="left")
    det["unit_price"] = det["price"]
    det["item_price"] = det["unit_price"] * det["multiplier"]
    det["price_missing"] = det["unit_price"].isna().astype(int)

    mp = (
        det.groupby("solution_id", as_index=False)
        .agg(
            menu_items=("recipe_name", "count"),
            total_price_jpy=("item_price", "sum"),
            any_price_missing=("price_missing", "max"),
        )
    )
    if "Energy (kcal)" in summary_df.columns:
        mp = mp.merge(summary_df[["solution_id", "Energy (kcal)"]], on="solution_id", how="left")
        mp["price_per_1000kcal"] = mp["total_price_jpy"] / (mp["Energy (kcal)"] / 1000.0)
    else:
        mp["price_per_1000kcal"] = np.nan
    mp["avg_price_per_item"] = mp["total_price_jpy"] / mp["menu_items"]
    return mp

def aggregate_menu_grams_from_recipes(det_df: pd.DataFrame, rec_exp: pd.DataFrame) -> pd.DataFrame:
    grams_cols = SOURCE_CATS_14 + list(EXTRA_MEAT_KEYS)
    per_item = rec_exp[["recipe_name", "Category"] + [c for c in grams_cols if c in rec_exp.columns]].copy()
    g_all = det_df.merge(per_item.drop(columns=["Category"]), on="recipe_name", how="left")
    grams14_all = g_all.groupby("solution_id", as_index=False)[SOURCE_CATS_14].sum(numeric_only=True)
    return grams14_all

def run_stage1_enumeration():
    """Stage 1: enumerate menus, evaluate MC & env, build grams14 + diet labels + price."""
    global USED_COLS, NUTRIENTS_MIN

    # 1. recipes + env + grams14 (per serving)
    recipes_all = load_recipes_with_env_and_grams(RECIPES_XLSX, ENV_CSV)

    # 2. representative recipes + multiplier expansion
    rep = select_representatives(recipes_all, LIMIT_PER_CAT)
    exp = expand_multipliers(rep, EXPAND_MULTIPLIERS)

    # 3. DRI → targets
    dri_series = read_population_weighted_dri_csv(POP_DRI_CSV)
    tmin_all, tmax = build_targets_from_series_dynamic(dri_series)

    # 4. dynamic USED_COLS / NUTRIENTS_MIN
    min_candidates = [k for k in tmin_all.keys() if k in exp.columns]
    if "Energy (kcal)" in exp.columns and "Energy (kcal)" in tmin_all and "Energy (kcal)" not in min_candidates:
        min_candidates = ["Energy (kcal)"] + min_candidates
    NUTRIENTS_MIN = list(dict.fromkeys(min_candidates))
    tail_max = [c for c in ["Salt (g)", "Cholesterol (mg)"] if c in exp.columns]
    USED_COLS = list(dict.fromkeys(NUTRIENTS_MIN + tail_max))
    tmin = {k: v for k, v in tmin_all.items() if k in USED_COLS}

    # 5. enumeration + robust/MC + env ranking
    sum_df, det_df = enumerate_one_group(exp, tmin, tmax)
    if sum_df.empty:
        print("[Stage1] No feasible menus found.")
        return

    scored = eval_robust_and_mc(sum_df, det_df, exp)
    with_env, env_ok, ranked = attach_env_and_rank(scored, det_df, exp)

    write_csv_chunked(with_env, OUT_DIR / "overall_solutions_with_MC.csv", rows_per_file=50000)
    write_csv_chunked(det_df, OUT_DIR / "overall_details.csv", rows_per_file=50000)
    write_csv_chunked(env_ok, OUT_DIR / "overall_solutions_env_feasible.csv", rows_per_file=50000)
    write_csv_chunked(ranked.head(200000), OUT_DIR / "overall_solutions_env_top.csv", rows_per_file=50000)

    # 6. grams14 + labels
    grams14_all = aggregate_menu_grams_from_recipes(det_df, exp)
    grams14_all.to_csv(OUT_DIR / "overall_solution_grams14.csv", index=False)
    labels = build_labels_from_grams14_df(grams14_all)
    labels.to_csv(OUT_DIR / "overall_solution_labels_from_grams14.csv", index=False)

    summary = safe_left_merge(with_env, labels, on="solution_id")
    write_csv_chunked(summary, OUT_DIR / "overall_solutions_with_MC_and_labels.csv", rows_per_file=50000)

    # 7. price
    price_map = read_all_recipe_price(RECIPES_XLSX)
    menu_price = compute_menu_price(det_df, summary, price_map)
    write_csv_chunked(menu_price, OUT_DIR / "overall_menu_price.csv", rows_per_file=50000)

    summary_w_price = safe_left_merge(summary, menu_price, on="solution_id")
    write_csv_chunked(summary_w_price, OUT_DIR / "overall_solutions_with_MC_labels_price.csv", rows_per_file=50000)

    ok_cnt = int((with_env[[f"{k}_ok" for k in PB]].all(axis=1)).sum())
    print(f"[Stage1] found {len(sum_df)} menus; MC pass: {int(scored['mc_pass'].sum())}; Env-in-bound: {ok_cnt}")
    print(f"[Stage1] USED_COLS({len(USED_COLS)}): {USED_COLS}")
    print(f"[Stage1] NUTRIENTS_MIN({len(NUTRIENTS_MIN)}): {NUTRIENTS_MIN}")

# =============================================================================
# STAGE 2: Scenario construction, env/price summaries, PIF
# =============================================================================

# Stage-2 paths relative to BASE_DIR
OUT_AR    = BASE_DIR / "scenarios_animal_reduction"
OUT_ANALY = BASE_DIR / "analysis_out"
OUT_SCEN  = BASE_DIR / "scenario_views"
OUT_AR.mkdir(parents=True, exist_ok=True)
OUT_ANALY.mkdir(parents=True, exist_ok=True)
OUT_SCEN.mkdir(parents=True, exist_ok=True)

MASTER_GLOB   = str(BASE_DIR / "overall_solutions_with_MC_labels_price_part*.csv")
WITH_ENV_GLOB = str(BASE_DIR / "overall_solutions_with_MC_part*.csv")
LABELS_GLOB   = str(BASE_DIR / "overall_solutions_with_MC_and_labels_part*.csv")
LABELS_SINGLE = BASE_DIR / "overall_solutions_with_MC_and_labels.csv"
G14_LABELS_CSV = BASE_DIR / "overall_solution_labels_from_grams14.csv"
PRICE_GLOB    = str(BASE_DIR / "overall_menu_price_part*.csv")
GRAMS14_CSV   = BASE_DIR / "overall_solution_grams14.csv"
DETAILS_GLOB  = str(BASE_DIR / "overall_details_part*.csv")
BASELINE_IDS_CSV = BASE_DIR / "baseline_solution_ids.csv"

# Health CRA risk baskets (8 buckets)
RISK_ORDER = [
    "fish", "fruits", "legumes", "nuts and seeds",
    "processed meat", "red meat", "vegetables", "whole grains",
]

RISK_ORDER_MAP = {
    "fish":           ["魚介類"],
    "fruits":         ["果実類"],
    "legumes":        ["豆類"],
    "nuts and seeds": [],
    "processed meat": ["加工肉"],
    "red meat":       ["牛肉", "豚肉", "ひき肉"],
    "vegetables":     ["野菜類", "きのこ類", "藻類"],
    "whole grains":   ["穀類"],
}

# Animal-intake baseline (g/day) for main meal (≈ 80% of day)
BASELINE_ANIMAL_G = 327.7 * 0.80

# Simple washoku thresholds (all in grams per day)
FISH_MIN_GT   = 50.0
MEAT_MAX_LT   = 200.0
DAIRY_MAX_LT  = 300.0
WHOLEG_MIN_GE = 100.0
WHOLEG_MAX_LE = 600.0

COL_FISH   = "魚介類"
COL_DAIRY  = "乳類"
COL_WHOLEG = "穀類"
MEAT_COLS  = ["牛肉", "豚肉", "加工肉", "ひき肉", "鶏肉"]

# Order columns for env+price ranking
ORDER_COLS = ["GHG (kg CO2e)", "Eutrophication (kg P-PO4eq)", "total_price_jpy"]

USE_EXTERNAL_BASELINE = True

def add_env_helpers(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c, cap in PB.items():
        if c in df.columns and f"{c}_ratio" not in df.columns:
            df[f"{c}_ratio"] = pd.to_numeric(df[c], errors="coerce") / cap
        if c in df.columns and f"{c}_ok" not in df.columns:
            df[f"{c}_ok"] = pd.to_numeric(df[c], errors="coerce") <= cap + 1e-12
    ratio_cols = [c for c in df.columns if c.endswith("_ratio")]
    if ratio_cols:
        df["env_max_ratio"] = df[ratio_cols].to_numpy(float).max(axis=1)
    ok_cols = [c for c in df.columns if c.endswith("_ok")]
    if ok_cols:
        df["env_ok_all"] = df[ok_cols].all(axis=1)
    return df

def ensure_price_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in ["total_price_jpy", "menu_items", "avg_price_per_item", "price_per_1000kcal", "Energy (kcal)", "any_price_missing"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ["total_price_jpy", "menu_items", "avg_price_per_item", "price_per_1000kcal"]:
        if c not in df.columns:
            df[c] = np.nan

    need_fill = df["total_price_jpy"].isna().all()
    if need_fill and {"avg_price_per_item", "menu_items"} <= set(df.columns):
        df["total_price_jpy"] = df["avg_price_per_item"] * df["menu_items"]

    if "total_price_jpy" in df.columns and df["total_price_jpy"].isna().any():
        mask = df["total_price_jpy"].isna()
        if {"price_per_1000kcal", "Energy (kcal)"} <= set(df.columns):
            df.loc[mask, "total_price_jpy"] = df.loc[mask, "price_per_1000kcal"] * (df.loc[mask, "Energy (kcal)"] / 1000.0)

    if "avg_price_per_item" in df.columns and df["avg_price_per_item"].isna().all():
        if {"total_price_jpy", "menu_items"} <= set(df.columns):
            df["avg_price_per_item"] = df["total_price_jpy"] / df["menu_items"].replace(0, np.nan)
    if "price_per_1000kcal" in df.columns and df["price_per_1000kcal"].isna().all():
        if {"total_price_jpy", "Energy (kcal)"} <= set(df.columns):
            df["price_per_1000kcal"] = df["total_price_jpy"] / (df["Energy (kcal)"] / 1000.0).replace(0, np.nan)
    if "any_price_missing" in df.columns and "price_coverage" not in df.columns:
        df["price_coverage"] = np.where(df["any_price_missing"].fillna(0).astype(int) == 0, 1.0, np.nan)
    return df

def add_price_helpers(df: pd.DataFrame) -> pd.DataFrame:
    df = ensure_price_columns(df)
    if "avg_price_per_item" not in df.columns and {"total_price_jpy", "menu_items"} <= set(df.columns):
        df["avg_price_per_item"] = pd.to_numeric(df["total_price_jpy"], errors="coerce") / \
                                   pd.to_numeric(df["menu_items"], errors="coerce").replace(0, np.nan)
    if "price_per_1000kcal" not in df.columns and {"total_price_jpy", "Energy (kcal)"} <= set(df.columns):
        df["price_per_1000kcal"] = pd.to_numeric(df["total_price_jpy"], errors="coerce") / \
                                   (pd.to_numeric(df["Energy (kcal)"], errors="coerce") / 1000.0).replace(0, np.nan)
    if "any_price_missing" in df.columns and "price_coverage" not in df.columns:
        df["any_price_missing"] = pd.to_numeric(df["any_price_missing"], errors="coerce")
        df["price_coverage"] = np.where(df["any_price_missing"].fillna(0).astype(int) == 0, 1.0, np.nan)
    return df

def long_summary(df: pd.DataFrame, group_cols, metrics, quantiles=(0.25, 0.5, 0.75)) -> pd.DataFrame:
    g = df.groupby(group_cols, dropna=False)
    rows = []
    for key, sub in g:
        row = {"group_kind": key[0], "group_name": key[1], "n": len(sub)}
        for m in metrics:
            v = pd.to_numeric(sub[m], errors="coerce")
            qs = v.quantile(list(quantiles))
            row[f"{m}__mean"] = v.mean()
            row[f"{m}__p25"]  = qs.get(quantiles[0], np.nan)
            row[f"{m}__p50"]  = qs.get(quantiles[1], np.nan)
            row[f"{m}__p75"]  = qs.get(quantiles[2], np.nan)
        rows.append(row)
    return pd.DataFrame(rows).sort_values(["group_kind", "group_name"]).reset_index(drop=True)

def write_big_details(ids: pd.DataFrame, out_path: Path):
    files = sorted(glob(DETAILS_GLOB))
    if not files:
        print("[warn] No overall_details_* found; skip details export.")
        return
    ids = ids[["solution_id"]].drop_duplicates()
    ids["solution_id"] = safe_num(ids["solution_id"]).astype("Int64")
    ids = ids.dropna(subset=["solution_id"]).astype({"solution_id": "int64"})
    key = set(ids["solution_id"].tolist())
    wrote_header = False
    out_path = Path(out_path)
    for f in files:
        for ch in pd.read_csv(f, chunksize=200_000, low_memory=False):
            ch["solution_id"] = safe_num(ch["solution_id"]).astype("Int64")
            ch = ch.dropna(subset=["solution_id"]).astype({"solution_id": "int64"})
            sub = ch[ch["solution_id"].isin(key)]
            if sub.empty:
                continue
            sub.to_csv(out_path, mode="a", index=False, encoding="utf-8-sig", header=(not wrote_header))
            wrote_header = True
    print(f"[save] {out_path}")

def pick_baseline_mask(df: pd.DataFrame) -> pd.Series:
    if BASELINE_IDS_CSV.exists():
        base_ids = pd.read_csv(BASELINE_IDS_CSV, usecols=["solution_id"])
        base_ids["solution_id"] = pd.to_numeric(base_ids["solution_id"], errors="coerce").astype("Int64")
        base_ids = base_ids.dropna(subset=["solution_id"]).astype({"solution_id": "int64"})
        key = set(base_ids["solution_id"].tolist())
        return df["solution_id"].isin(key)
    if "diet_structure_norm" in df.columns:
        return df["diet_structure_norm"].eq("flexitarian")
    return pd.Series(True, index=df.index)

def add_fip_columns(summary_df: pd.DataFrame, metric_cols: list, baseline_name: str = "baseline") -> pd.DataFrame:
    if summary_df.empty or "group_name" not in summary_df.columns:
        return summary_df
    out = summary_df.copy()
    base = out[out["group_name"].eq(baseline_name)]
    if base.empty:
        return out
    base_row = base.iloc[0]
    for mc in metric_cols:
        b = pd.to_numeric(pd.Series([base_row.get(mc)]), errors="coerce").iloc[0]
        if pd.notna(b) and b != 0:
            out[f"{mc}__FIP_pct"] = (b - pd.to_numeric(out[mc], errors="coerce")) / b * 100.0
        else:
            out[f"{mc}__FIP_pct"] = np.nan
    return out

def animal_reduction_labels(grams14: pd.DataFrame, baseline_g: float) -> pd.DataFrame:
    need = ["魚介類", "牛肉", "豚肉", "加工肉", "ひき肉", "鶏肉", "卵類", "乳類"]
    g = grams14[["solution_id"] + [c for c in need if c in grams14.columns]].copy()
    for c in need:
        if c in g.columns:
            g[c] = pd.to_numeric(g[c], errors="coerce").fillna(0.0)
        else:
            g[c] = 0.0
    g["g_meat"]  = g[["牛肉", "豚肉", "加工肉", "ひき肉", "鶏肉"]].sum(axis=1)
    g["g_fish"]  = g["魚介類"]
    g["g_egg"]   = g["卵類"]
    g["g_dairy"] = g["乳類"]
    g["g_animal"] = g["g_meat"] + g["g_fish"] + g["g_egg"] + g["g_dairy"]

    b = float(baseline_g)
    g["animal_g_baseline"]   = b
    g["animal_g_target_25"]  = b * 0.75
    g["animal_g_target50"]   = b * 0.50
    g["animal_g_target75"]   = b * 0.25
    g["animal_g_target100"]  = 0.0

    g["animal_reduction_achieved"] = np.where(
        b > 0, np.clip(1.0 - g["g_animal"] / b, -np.inf, 1.0), np.nan
    )
    g["hit_minus25"]  = g["g_animal"] <= g["animal_g_target_25"] + 1e-12
    g["hit_minus50"]  = g["g_animal"] <= g["animal_g_target50"] + 1e-12
    g["hit_minus75"]  = g["g_animal"] <= g["animal_g_target75"] + 1e-12
    g["hit_minus100"] = g["g_animal"] <= 1e-12

    def bucket_row(r):
        if r["hit_minus100"]:
            return "-100%"
        if r["hit_minus75"]:
            return "-75%"
        if r["hit_minus50"]:
            return "-50%"
        if r["hit_minus25"]:
            return "-25%"
        if r["g_animal"] > b + 1e-12:
            return "increase"
        return "<25%"

    g["animal_reduction_bucket"] = g.apply(bucket_row, axis=1)
    return g

def washoku_simple_from_grams14(grams14: pd.DataFrame) -> pd.DataFrame:
    if "solution_id" not in grams14.columns:
        raise ValueError("grams14 must contain solution_id.")
    need_cols = [COL_FISH, COL_DAIRY, COL_WHOLEG] + MEAT_COLS
    df = grams14.copy()
    df = ensure_numeric_cols(df, [c for c in need_cols if c != "solution_id"])
    df["_Meat_sum_g"] = df[MEAT_COLS].sum(axis=1)
    cond_fish   = df[COL_FISH]  >  FISH_MIN_GT - 1e-9
    cond_meat   = df["_Meat_sum_g"] < MEAT_MAX_LT + 1e-9
    cond_dairy  = df[COL_DAIRY] <  DAIRY_MAX_LT + 1e-9
    cond_wholeg = (df[COL_WHOLEG] >= WHOLEG_MIN_GE - 1e-9) & (df[COL_WHOLEG] <= WHOLEG_MAX_LE + 1e-9)
    df["washoku_simple"] = cond_fish & cond_meat & cond_dairy & cond_wholeg
    return df[["solution_id", "washoku_simple"]]

def save_washoku_simple_outputs(grams14: pd.DataFrame, w_simple: pd.DataFrame):
    out_all = OUT_AR / "overall_solution_grams14_with_washoku_simple.csv"
    grams14.merge(w_simple, on="solution_id", how="left").to_csv(out_all, index=False, encoding="utf-8-sig")
    print(f"[save] {out_all}")
    hit_ids = w_simple[w_simple["washoku_simple"]][["solution_id"]]
    out_ids = OUT_AR / "scenario_washoku_simple.csv"
    hit_ids.to_csv(out_ids, index=False, encoding="utf-8-sig")
    print(f"[save] {out_ids} ({len(hit_ids)} rows)")
    return set(hit_ids["solution_id"].tolist())

def sort_by_env_price(sub: pd.DataFrame) -> pd.DataFrame:
    sub2 = sub.copy()
    for c in ORDER_COLS:
        if c not in sub2.columns:
            sub2[c] = np.nan
        sub2[c] = pd.to_numeric(sub2[c], errors="coerce")
    return sub2.sort_values(ORDER_COLS, ascending=True, na_position="last")

def pick_best_decile_by_env_and_price(sub: pd.DataFrame) -> pd.DataFrame:
    if sub.empty:
        return sub
    sub2 = sort_by_env_price(sub)
    k = max(1, math.floor(0.10 * len(sub2)))
    return sub2.head(k)

def pick_best_topk_by_env_and_price(sub: pd.DataFrame, k: int = 50) -> pd.DataFrame:
    if sub.empty:
        return sub
    sub2 = sort_by_env_price(sub)
    return sub2.head(min(k, len(sub2)))

# CRA helpers

def load_cra_params(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Missing CRA parameter file: {path}")
    params_df = pd.read_csv(path)
    params_df.columns = [c.strip().lower() for c in params_df.columns]
    need = {"risk", "disease", "direction", "tmrel", "delta", "rr_per_delta"}
    miss = need - set(params_df.columns)
    if miss:
        raise ValueError(f"CRA parameter file missing columns: {sorted(miss)}")
    params_df["risk"] = params_df["risk"].astype(str).str.strip().lower()
    params_df["disease"] = params_df["disease"].astype(str).str.strip()
    return params_df

def build_risk_baskets_from_grams14(grams14: pd.DataFrame) -> pd.DataFrame:
    need_cols = set(["solution_id"] + [c for cols in RISK_ORDER_MAP.values() for c in cols])
    missing = [c for c in need_cols if c not in grams14.columns]
    if missing:
        print(f"[PIF warn] grams14 missing columns: {missing}; these will be treated as 0.")
    df = grams14.copy()
    df["solution_id"] = pd.to_numeric(df["solution_id"], errors="coerce").astype("Int64")
    df = df.dropna(subset=["solution_id"]).astype({"solution_id": "int64"})
    for cols in RISK_ORDER_MAP.values():
        for c in cols:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    out = df[["solution_id"]].drop_duplicates().copy()
    nuts_warned = False
    for risk in RISK_ORDER:
        src = RISK_ORDER_MAP.get(risk, [])
        if not src:
            out[risk] = 0.0
            if risk == "nuts and seeds" and not nuts_warned:
                print("[PIF warn] No nuts/seeds column; exposure for 'nuts and seeds' is set to 0.")
                nuts_warned = True
        else:
            exist_src = [c for c in src if c in df.columns]
            if not exist_src:
                out[risk] = 0.0
            else:
                tmp = df.groupby("solution_id")[exist_src].sum().sum(axis=1)
                out[risk] = tmp.reindex(out["solution_id"]).fillna(0.0).values
    print("[PIF note] 'whole grains' is approximated by '穀類'.")
    return out

def _norm_demo(x):
    return str(x).strip()

def load_external_baseline_baskets(baseline_csv: Path, pop_weights_csv: Optional[Path]):
    df = pd.read_csv(baseline_csv)
    need = ["Scenario", "Gender", "Group"] + RISK_ORDER
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise ValueError(f"External baseline file missing columns: {miss}")
    df = df[df["Scenario"].astype(str).str.strip().str.lower().eq("original")].copy()
    if df.empty:
        raise ValueError("External baseline file has no rows with Scenario=Original.")
    df["Gender"] = df["Gender"].apply(_norm_demo)
    df["Group"]  = df["Group"].apply(_norm_demo)

    if pop_weights_csv is not None and pop_weights_csv.exists():
        w = pd.read_csv(pop_weights_csv)
        if {"Gender", "Group", "weight"} <= set(w.columns):
            w["Gender"] = w["Gender"].apply(_norm_demo)
            w["Group"]  = w["Group"].apply(_norm_demo)
            df = df.merge(w[["Gender", "Group", "weight"]], on=["Gender", "Group"], how="left")
        else:
            print("[baseline warn] pop_weights missing columns; using equal weights.")
            df["weight"] = np.nan
    else:
        df["weight"] = np.nan

    if df["weight"].isna().any():
        n = len(df)
        df.loc[df["weight"].isna(), "weight"] = 1.0 / n if n > 0 else 0.0
    s = df["weight"].sum()
    df["weight"] = df["weight"] / (s if s > 0 else 1.0)
    return df[["Gender", "Group", "weight"] + RISK_ORDER].copy()

def _rr_for_exposure_row(expo_row: pd.Series, params_df: pd.DataFrame) -> Dict[str, float]:
    out = {}
    expo = {r: float(expo_row.get(r, 0) or 0) for r in RISK_ORDER}
    for disease in params_df["disease"].unique():
        sub = params_df[params_df["disease"].eq(disease)]
        rrs = []
        for _, pr in sub.iterrows():
            risk = pr["risk"]
            direction = str(pr["direction"]).lower()
            tmrel = float(pr["tmrel"])
            delta = float(pr["delta"])
            rrdel = float(pr["rr_per_delta"])
            cap_lo = pr.get("cap_lower", None)
            cap_hi = pr.get("cap_upper", None)
            cap_lo = None if (pd.isna(cap_lo) or cap_lo == "") else float(cap_lo)
            cap_hi = None if (pd.isna(cap_hi) or cap_hi == "") else float(cap_hi)
            x = float(expo.get(risk, 0))
            if cap_lo is not None:
                x = max(x, cap_lo)
            if cap_hi is not None:
                x = min(x, cap_hi)
            if delta <= 0 or rrdel <= 0:
                rr = 1.0
            else:
                if direction == "protective":
                    beta = np.log(1.0 / rrdel) / delta
                    x_eff = max(0.0, tmrel - x)
                else:
                    beta = np.log(rrdel) / delta
                    x_eff = max(0.0, x - tmrel)
                rr = float(np.exp(beta * x_eff))
                if not np.isfinite(rr) or rr <= 0:
                    rr = 1.0
            rrs.append(rr)
        out[disease] = float(np.prod(rrs)) if rrs else 1.0
    return out

def build_external_rr_base(params_df: pd.DataFrame, baseline_df: pd.DataFrame) -> Dict[str, float]:
    rows = []
    for _, r in baseline_df.iterrows():
        rr_map = _rr_for_exposure_row(r, params_df)
        w = float(r.get("weight", 0.0))
        for d, rr in rr_map.items():
            rows.append({"Disease": d, "RR": float(rr), "weight": w})
    tmp = pd.DataFrame(rows)
    if tmp.empty:
        return {}
    base_df = (
        tmp.groupby("Disease", as_index=False)
        .apply(lambda g: pd.Series({"RR_base": float((g["RR"] * g["weight"]).sum())}))
        .reset_index(drop=True)
    )
    return dict(zip(base_df["Disease"], base_df["RR_base"]))

def compute_solution_rr(baskets: pd.DataFrame, params_df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, r in baskets.iterrows():
        sid = int(r["solution_id"])
        rr_map = _rr_for_exposure_row(r, params_df)
        for d, rr in rr_map.items():
            rows.append({"solution_id": sid, "Disease": d, "RR_combined": rr})
    return pd.DataFrame(rows)

def compute_solution_pif(
    baskets: pd.DataFrame,
    params_df: pd.DataFrame,
    baseline_ids=None,
    rr_base_override: Optional[Dict[str, float]] = None,
):
    combined = compute_solution_rr(baskets, params_df)
    if rr_base_override is not None:
        base_df = pd.DataFrame({"Disease": list(rr_base_override.keys()),
                                "RR_base": [rr_base_override[k] for k in rr_base_override.keys()]})
        print(f"[PIF] Using external baseline, #diseases={len(base_df)}")
    else:
        if not baseline_ids:
            print("[PIF warn] baseline_ids is empty; PIF will be NaN.")
            base_df = pd.DataFrame({"Disease": combined["Disease"].unique(), "RR_base": np.nan})
        else:
            base_part = combined[combined["solution_id"].isin(set(baseline_ids))].copy()
            if base_part.empty:
                print("[PIF warn] baseline subset is empty; PIF will be NaN.")
                base_df = pd.DataFrame({"Disease": combined["Disease"].unique(), "RR_base": np.nan})
            else:
                base_df = (
                    base_part.groupby("Disease", as_index=False)["RR_combined"]
                    .median()
                    .rename(columns={"RR_combined": "RR_base"})
                )
        print(f"[PIF] Using solution-set baseline, #diseases={len(base_df)}")

    per_sd = combined.merge(base_df, on="Disease", how="left")
    per_sd["PIF"] = (per_sd["RR_base"] - per_sd["RR_combined"]) / per_sd["RR_base"]
    per_sol = per_sd.groupby("solution_id", as_index=False)["PIF"].mean().rename(columns={"PIF": "PIF_mean"})
    return per_sd, per_sol

def run_stage2_scenarios():
    """Stage 2: animal-reduction scenarios, simple washoku, env/price summary, Top10%/Top50 and PIF."""
    # grams14
    if not GRAMS14_CSV.exists():
        raise FileNotFoundError(f"Missing grams14 file: {GRAMS14_CSV}")
    grams14 = pd.read_csv(GRAMS14_CSV, low_memory=False)
    grams14["solution_id"] = safe_num(grams14["solution_id"]).astype("Int64")
    grams14 = grams14.dropna(subset=["solution_id"]).astype({"solution_id": "int64"})

    # Animal reduction scenarios
    ar = animal_reduction_labels(grams14, BASELINE_ANIMAL_G)
    ar.to_csv(OUT_AR / "animal_reduction_all.csv", index=False, encoding="utf-8-sig")
    print(f"[save] {OUT_AR / 'animal_reduction_all.csv'}")

    scen_map = {
        "minus25":  ar[ar["hit_minus25"]][["solution_id"]],
        "minus50":  ar[ar["hit_minus50"]][["solution_id"]],
        "minus75":  ar[ar["hit_minus75"]][["solution_id"]],
        "minus100": ar[ar["hit_minus100"]][["solution_id"]],
    }
    for name, sub in scen_map.items():
        p = OUT_AR / f"scenario_{name}.csv"
        sub.to_csv(p, index=False, encoding="utf-8-sig")
        print(f"[save] {p} ({len(sub)} rows)")

    # Simple washoku scenario
    w_simple = washoku_simple_from_grams14(grams14)
    washoku_set = save_washoku_simple_outputs(grams14, w_simple)

    # Merge master (env+price+diet_structure)
    def read_master_with_diet_labels():
        price_df = read_concat(PRICE_GLOB)
        if price_df is not None:
            keep_price = [
                c for c in [
                    "solution_id", "total_price_jpy", "menu_items", "any_price_missing",
                    "price_per_1000kcal", "avg_price_per_item", "Energy (kcal)"
                ]
                if c in price_df.columns
            ]
            price_df = price_df[keep_price].copy()

        master = read_concat(MASTER_GLOB)
        if master is not None:
            if price_df is not None and "total_price_jpy" not in master.columns:
                master = master.merge(price_df, on="solution_id", how="left")
            return add_price_helpers(master)

        with_env = read_concat(WITH_ENV_GLOB)
        if with_env is None:
            raise FileNotFoundError("Missing env table: overall_solutions_with_MC_part*.csv")

        labels = read_concat(LABELS_GLOB, usecols=None)
        if labels is not None and "diet_structure" in labels.columns:
            out = with_env.merge(labels[["solution_id", "diet_structure"]], on="solution_id", how="left")
        else:
            out = with_env

        if "diet_structure" not in out.columns and LABELS_SINGLE.exists():
            lab_single = pd.read_csv(LABELS_SINGLE, usecols=["solution_id", "diet_structure"], low_memory=False)
            out = out.merge(lab_single, on="solution_id", how="left")

        if "diet_structure" not in out.columns and G14_LABELS_CSV.exists():
            lab_g14 = pd.read_csv(G14_LABELS_CSV, usecols=["solution_id", "diet_structure"], low_memory=False)
            out = out.merge(lab_g14, on="solution_id", how="left")

        if price_df is not None:
            out = out.merge(price_df, on="solution_id", how="left")

        return add_price_helpers(out)

    master = read_master_with_diet_labels()
    master["solution_id"] = safe_num(master["solution_id"]).astype("Int64")
    master = master.dropna(subset=["solution_id"]).astype({"solution_id": "int64"})
    master = add_env_helpers(master)
    master = add_price_helpers(master)
    merged_path = OUT_ANALY / "merged_all.csv"
    master.to_csv(merged_path, index=False, encoding="utf-8-sig")
    print(f"[save] {merged_path} ({len(master)} rows)")

    df = master.merge(ar, on="solution_id", how="left")
    df["washoku_simple"] = df["solution_id"].isin(washoku_set)

    # Long table (scenario + diet_structure)
    scen_cols = {
        "minus25": "hit_minus25",
        "minus50": "hit_minus50",
        "minus75": "hit_minus75",
        "minus100": "hit_minus100",
        "washoku_simple": "washoku_simple",
    }

    scen_long_parts = []
    for scen, col in scen_cols.items():
        if col not in df.columns:
            continue
        sub = df[df[col] == True].copy()
        if sub.empty:
            continue
        sub["group_kind"] = "scenario"
        sub["group_name"] = scen
        scen_long_parts.append(sub)
    scen_long = (
        pd.concat(scen_long_parts, ignore_index=True)
        if scen_long_parts
        else pd.DataFrame(columns=list(df.columns) + ["group_kind", "group_name"])
    )

    diet_long = pd.DataFrame(columns=list(df.columns) + ["group_kind", "group_name"])
    if "diet_structure" in df.columns:
        diet_norm = df["diet_structure"].astype(str).str.strip().str.lower()
        df["diet_structure_norm"] = diet_norm.where(
            diet_norm.isin(["vegan", "vegetarian", "pescetarian", "flexitarian"]),
            np.nan,
        )
        dparts = []
        for dname in ["vegan", "vegetarian", "pescetarian", "flexitarian"]:
            sub = df[df["diet_structure_norm"].eq(dname)].copy()
            if sub.empty:
                continue
            sub["group_kind"] = "diet_structure"
            sub["group_name"] = dname
            dparts.append(sub)
        if dparts:
            diet_long = pd.concat(dparts, ignore_index=True)

    groups_long = pd.concat([scen_long, diet_long], ignore_index=True) if (
        not scen_long.empty or not diet_long.empty
    ) else pd.DataFrame(columns=list(df.columns) + ["group_kind", "group_name"])

    # Baseline group
    if "diet_structure" in df.columns and "diet_structure_norm" not in df.columns:
        diet_norm = df["diet_structure"].astype(str).str.strip().str.lower()
        df["diet_structure_norm"] = diet_norm.where(
            diet_norm.isin(["vegan", "vegetarian", "pescetarian", "flexitarian"]),
            np.nan,
        )
    baseline_mask = pick_baseline_mask(df)
    baseline_sub = df[baseline_mask].copy()
    if not baseline_sub.empty:
        baseline_sub["group_kind"] = "scenario"
        baseline_sub["group_name"] = "baseline"
        groups_long = pd.concat([groups_long, baseline_sub], ignore_index=True)
        print(f"[info] baseline group size: {len(baseline_sub)}")
    else:
        print("[warn] baseline is empty; FIP will not be computed.")

    # Summary distribution (env + price + core)
    metrics_env = [
        c
        for c in ["GHG (kg CO2e)", "Eutrophication (kg P-PO4eq)", "Land (m2*yr)", "Blue water (m3)", "env_max_ratio"]
        if c in df.columns
    ]
    metrics_price = [c for c in ["total_price_jpy", "avg_price_per_item", "price_per_1000kcal"] if c in df.columns]
    metrics_core = [c for c in ["Energy (kcal)", "menu_items"] if c in df.columns]
    metrics_all = metrics_env + metrics_price + metrics_core

    if not groups_long.empty and metrics_all:
        summary_groups = long_summary(groups_long, ["group_kind", "group_name"], metrics_all)
        summary_groups.to_csv(OUT_ANALY / "summary_groups_env_price.csv", index=False, encoding="utf-8-sig")
        print(f"[save] {OUT_ANALY / 'summary_groups_env_price.csv'} ({len(summary_groups)} rows)")
    else:
        print("[info] no groups or metrics to summarize.")

    # Counts per group
    count_rows = []
    for scen, col in scen_cols.items():
        n = int((df[col] == True).sum()) if col in df.columns else 0
        count_rows.append({"group_kind": "scenario", "group_name": scen, "n": n})
    if "diet_structure" in df.columns:
        for dname in ["vegan", "vegetarian", "pescetarian", "flexitarian"]:
            n = int((df.get("diet_structure_norm", "").eq(dname)).sum())
            count_rows.append({"group_kind": "diet_structure", "group_name": dname, "n": n})
    counts_df = pd.DataFrame(count_rows).sort_values(["group_kind", "group_name"])
    counts_df.to_csv(OUT_ANALY / "counts_per_group.csv", index=False, encoding="utf-8-sig")
    print(f"[save] {OUT_ANALY / 'counts_per_group.csv'}")

    # Top10% & Top50 selections (per group)
    best10_rows, best50_rows = [], []
    top10_id_map, top50_id_map = {}, {}

    def export_group_best(group_kind, group_name, sub_df):
        if sub_df.empty:
            return

        # Top 10%
        best10 = pick_best_decile_by_env_and_price(sub_df)
        name10 = f"{group_kind}_{group_name}_best_decile".replace("/", "-")
        best10.to_csv(OUT_SCEN / f"{name10}.csv", index=False, encoding="utf-8-sig")
        write_big_details(best10[["solution_id"]].drop_duplicates(), OUT_SCEN / f"{name10}_details.csv")
        top10_id_map[(group_kind, group_name)] = set(
            pd.to_numeric(best10["solution_id"], errors="coerce").dropna().astype(int).tolist()
        )
        row10 = {
            "group_kind": group_kind,
            "group_name": group_name,
            "n_total": len(sub_df),
            "n_top": len(best10),
            "GHG__median_top": pd.to_numeric(best10.get("GHG (kg CO2e)"), errors="coerce").median(),
            "Eutrophication__median_top": pd.to_numeric(best10.get("Eutrophication (kg P-PO4eq)"), errors="coerce").median(),
            "Land__median_top": pd.to_numeric(best10.get("Land (m2*yr)"), errors="coerce").median(),
            "Land__mean_top": pd.to_numeric(best10.get("Land (m2*yr)"), errors="coerce").mean(),
            "Land__p25_top": pd.to_numeric(best10.get("Land (m2*yr)"), errors="coerce").quantile(0.25),
            "Land__p75_top": pd.to_numeric(best10.get("Land (m2*yr)"), errors="coerce").quantile(0.75),
            "Blue_water__median_top": pd.to_numeric(best10.get("Blue water (m3)"), errors="coerce").median(),
            "Blue_water__mean_top": pd.to_numeric(best10.get("Blue water (m3)"), errors="coerce").mean(),
            "Blue_water__p25_top": pd.to_numeric(best10.get("Blue water (m3)"), errors="coerce").quantile(0.25),
            "Blue_water__p75_top": pd.to_numeric(best10.get("Blue water (m3)"), errors="coerce").quantile(0.75),
            "total_price_jpy__median_top": pd.to_numeric(best10.get("total_price_jpy"), errors="coerce").median(),
        }
        best10_rows.append(row10)

        # Top 50
        best50 = pick_best_topk_by_env_and_price(sub_df, k=50)
        name50 = f"{group_kind}_{group_name}_best_top50".replace("/", "-")
        best50.to_csv(OUT_SCEN / f"{name50}.csv", index=False, encoding="utf-8-sig")
        write_big_details(best50[["solution_id"]].drop_duplicates(), OUT_SCEN / f"{name50}_details.csv")
        top50_id_map[(group_kind, group_name)] = set(
            pd.to_numeric(best50["solution_id"], errors="coerce").dropna().astype(int).tolist()
        )
        row50 = {
            "group_kind": group_kind,
            "group_name": group_name,
            "n_total": len(sub_df),
            "n_top": len(best50),
            "GHG__median_top": pd.to_numeric(best50.get("GHG (kg CO2e)"), errors="coerce").median(),
            "Eutrophication__median_top": pd.to_numeric(best50.get("Eutrophication (kg P-PO4eq)"), errors="coerce").median(),
            "Land__median_top": pd.to_numeric(best50.get("Land (m2*yr)"), errors="coerce").median(),
            "Land__mean_top": pd.to_numeric(best50.get("Land (m2*yr)"), errors="coerce").mean(),
            "Land__p25_top": pd.to_numeric(best50.get("Land (m2*yr)"), errors="coerce").quantile(0.25),
            "Land__p75_top": pd.to_numeric(best50.get("Land (m2*yr)"), errors="coerce").quantile(0.75),
            "Blue_water__median_top": pd.to_numeric(best50.get("Blue water (m3)"), errors="coerce").median(),
            "Blue_water__mean_top": pd.to_numeric(best50.get("Blue water (m3)"), errors="coerce").mean(),
            "Blue_water__p25_top": pd.to_numeric(best50.get("Blue water (m3)"), errors="coerce").quantile(0.25),
            "Blue_water__p75_top": pd.to_numeric(best50.get("Blue water (m3)"), errors="coerce").quantile(0.75),
            "total_price_jpy__median_top": pd.to_numeric(best50.get("total_price_jpy"), errors="coerce").median(),
        }
        best50_rows.append(row50)

    if not groups_long.empty:
        for (k, n), sub in groups_long.groupby(["group_kind", "group_name"], dropna=False):
            export_group_best(k, n, sub)

    # Health PIF
    baskets_all = build_risk_baskets_from_grams14(grams14)
    baskets = baskets_all[baskets_all["solution_id"].isin(df["solution_id"].unique())].reset_index(drop=True)
    params_df = load_cra_params(CRA_PARAMS_CSV)

    rr_base_override: Optional[Dict[str, float]] = None
    if USE_EXTERNAL_BASELINE:
        if not EXTERNAL_BASELINE_CSV.exists():
            raise FileNotFoundError(f"Missing external baseline: {EXTERNAL_BASELINE_CSV}")
        base_df = load_external_baseline_baskets(
            EXTERNAL_BASELINE_CSV,
            POP_WEIGHTS_CSV if (POP_WEIGHTS_CSV and POP_WEIGHTS_CSV.exists()) else None,
        )
        rr_base_override = build_external_rr_base(params_df, base_df)

    baseline_ids = set(df.loc[baseline_mask, "solution_id"].astype(int).tolist())
    per_sd_pif, per_sol_pif = compute_solution_pif(
        baskets=baskets,
        params_df=params_df,
        baseline_ids=(None if USE_EXTERNAL_BASELINE else baseline_ids),
        rr_base_override=rr_base_override,
    )
    per_sd_pif.to_csv(OUT_ANALY / "health_pif_per_solution_disease.csv", index=False, encoding="utf-8-sig")
    per_sol_pif.to_csv(OUT_ANALY / "health_pif_per_solution.csv", index=False, encoding="utf-8-sig")
    print(f"[save] {OUT_ANALY / 'health_pif_per_solution_disease.csv'} ({len(per_sd_pif)} rows)")
    print(f"[save] {OUT_ANALY / 'health_pif_per_solution.csv'} ({len(per_sol_pif)} rows)")

    def attach_pif_stats(summary_rows, id_map):
        out_rows = []
        pif_map = dict(zip(per_sol_pif["solution_id"].astype(int), per_sol_pif["PIF_mean"]))
        for r in summary_rows:
            key = (r["group_kind"], r["group_name"])
            sids = id_map.get(key, set())
            vals = [pif_map[s] for s in sids if s in pif_map]
            if len(vals) == 0:
                r["PIF_mean__median_top"] = np.nan
                r["PIF_mean__mean_top"]   = np.nan
                r["PIF_mean__p25_top"]    = np.nan
                r["PIF_mean__p75_top"]    = np.nan
            else:
                v = pd.Series(vals, dtype=float)
                r["PIF_mean__median_top"] = float(v.median())
                r["PIF_mean__mean_top"]   = float(v.mean())
                r["PIF_mean__p25_top"]    = float(v.quantile(0.25))
                r["PIF_mean__p75_top"]    = float(v.quantile(0.75))
            out_rows.append(r)
        return out_rows

    best10_rows = attach_pif_stats(best10_rows, top10_id_map)
    best50_rows = attach_pif_stats(best50_rows, top50_id_map)

    fip_cols = [
        "GHG__median_top",
        "Eutrophication__median_top",
        "Land__median_top", "Land__mean_top", "Land__p25_top", "Land__p75_top",
        "Blue_water__median_top", "Blue_water__mean_top", "Blue_water__p25_top", "Blue_water__p75_top",
        "total_price_jpy__median_top",
    ]
    if best10_rows:
        best10_summary = pd.DataFrame(best10_rows).sort_values(["group_kind", "group_name"])
        best10_summary = add_fip_columns(best10_summary, fip_cols, baseline_name="baseline")
        best10_summary.to_csv(OUT_ANALY / "best_decile_per_group.csv", index=False, encoding="utf-8-sig")
        print(f"[save] {OUT_ANALY / 'best_decile_per_group.csv'} ({len(best10_summary)} rows)")
    else:
        print("[info] no Top10% groups produced.")

    if best50_rows:
        best50_summary = pd.DataFrame(best50_rows).sort_values(["group_kind", "group_name"])
        best50_summary = add_fip_columns(best50_summary, fip_cols, baseline_name="baseline")
        best50_summary.to_csv(OUT_ANALY / "best_top50_per_group.csv", index=False, encoding="utf-8-sig")
        print(f"[save] {OUT_ANALY / 'best_top50_per_group.csv'} ({len(best50_summary)} rows)")
    else:
        print("[info] no Top50 groups produced.")

    print("\n[Stage2 done] Scenario/env/price Top10%/Top50 and health PIF have been exported.")

# =============================================================================
# STAGE 3: Scenario percentile-band plots (GHG/Eutro/Water/Land/PIF/Price)
# =============================================================================

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 15,
    "text.color": "black",
    "axes.labelcolor": "black",
    "xtick.color": "black",
    "ytick.color": "black",
    "axes.edgecolor": "black",
    "axes.grid": False,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
})

p_topdir = OUT_SCEN
p_health = OUT_ANALY / "health_pif_per_solution.csv"
p_master = OUT_ANALY / "merged_all.csv"

SCENARIOS: List[Tuple[str, str]] = [
    ("minus25",        "scenario_minus25_best_decile.csv"),
    ("minus50",        "scenario_minus50_best_decile.csv"),
    ("minus75",        "scenario_minus75_best_decile.csv"),
    ("minus100",       "scenario_minus100_best_decile.csv"),
    ("washoku_simple", "scenario_washoku_simple_best_decile.csv"),
    ("vegan",          "diet_structure_vegan_best_decile.csv"),
    ("vegetarian",     "diet_structure_vegetarian_best_decile.csv"),
    ("pescetarian",    "diet_structure_pescetarian_best_decile.csv"),
    ("flexitarian",    "diet_structure_flexitarian_best_decile.csv"),
]

ENV4_CANDIDATES = {
    "GHG":              ["GHG (kg CO2e)", "Total GHG (kg CO2e)", "GHG_kgCO2e", "GHG"],
    "Eutrophication":   ["Eutrophication (kg P-PO4eq)", "EUTRO_kgPPO4eq", "Eutrophication"],
    "Water":            ["Blue water (m3)", "Blue water (L)", "Water use (L)", "Water (L)", "WaterUse"],
    "Land":             ["Land (m2*yr)", "Land use (m2a crop eq)", "Land (m2a)", "Land use", "LandUse"],
}
PRICE_CANDIDATES = ["total_price_jpy", "price_jpy", "Price"]

PRICE_SCALE = 2.0

BASE_COLORS = {
    "GHG": "#CE5B56",
    "Eutrophication": "#F19957",
    "Water": "#92D1F2",
    "Land": "#80AF7C",
    "PIF": "#604A7B",
    "Price": "#AA7942",
}

SCENARIO_DISPLAY_MAP = {
    "washoku_simple": "WSK",
    "flexitarian": "Flex",
    "minus25": "Ani-25",
    "minus50": "Ani-50",
    "minus75": "Ani-75",
    "vegetarian": "VGT",
    "pescetarian": "PSC",
}

def _find_first(df_or_cols, candidates):
    cols = df_or_cols.columns if hasattr(df_or_cols, "columns") else df_or_cols
    for c in candidates:
        if c in cols:
            return c
    norm = {str(x).lower().replace(" ", ""): x for x in cols}
    for c in candidates:
        k = c.lower().replace(" ", "")
        if k in norm:
            return norm[k]
    for c in candidates:
        needle = c.lower().replace(" ", "")
        for k, v in norm.items():
            if needle in k:
                return v
    return None

def infer_unit_from_colname(colname):
    if not isinstance(colname, str):
        return ""
    m = re.search(r"\(([^)]+)\)", colname)
    return m.group(1).strip() if m else ""

def _filter_top10_if_possible(df: pd.DataFrame) -> pd.DataFrame:
    cols = {c.lower(): c for c in df.columns}
    for key in ["is_top_decile", "top_decile", "in_best_decile", "top10", "best_decile"]:
        if key in cols:
            m = df[cols[key]].astype(str).str.lower().isin(["1", "true", "yes", "y", "t"])
            if m.any():
                return df[m]
    for key in ["rank_pct", "percentile", "quantile"]:
        if key in cols:
            s = pd.to_numeric(df[cols[key]], errors="coerce")
            if (s <= 0.10).any():
                return df[s <= 0.10]
    return df

def load_membership(topdir: Path, scenarios: List[Tuple[str, str]]) -> pd.DataFrame:
    rows = []
    for key, fname in scenarios:
        p = topdir / fname
        if not p.exists():
            continue
        df = pd.read_csv(p)
        if "solution_id" not in df.columns:
            continue
        df = _filter_top10_if_possible(df)
        sub = df[["solution_id"]].copy()
        sub["ScenarioKey"] = key
        rows.append(sub)
    return (
        pd.concat(rows, ignore_index=True).drop_duplicates()
        if rows
        else pd.DataFrame(columns=["solution_id", "ScenarioKey"])
    )

def build_env_price_from_scenarios(
    topdir: Path,
    scenarios: List[Tuple[str, str]],
    env_candidates: Dict[str, List[str]],
    price_candidates: List[str],
) -> pd.DataFrame:
    rows = []
    for _, fname in scenarios:
        p = topdir / fname
        if not p.exists():
            continue
        df = pd.read_csv(p)
        if "solution_id" not in df.columns:
            continue
        keep = ["solution_id"]
        for k, cands in env_candidates.items():
            col = _find_first(df, cands)
            if col and col not in keep:
                keep.append(col)
        pc = _find_first(df, price_candidates)
        if pc and pc not in keep:
            keep.append(pc)
        rows.append(df[keep].copy())
    return (
        pd.concat(rows, ignore_index=True).drop_duplicates(subset=["solution_id"])
        if rows
        else pd.DataFrame()
    )

def score_min3(master_path: Path, pif_path: Path, topdir: Path, scenarios: List[Tuple[str, str]]):
    master = pd.read_csv(master_path)
    master["solution_id"] = pd.to_numeric(master["solution_id"], errors="coerce").astype("Int64")
    master = master.dropna(subset=["solution_id"]).astype({"solution_id": "int64"})
    pif = pd.read_csv(pif_path) if pif_path.exists() else pd.DataFrame(columns=["solution_id", "PIF_mean"])
    if not pif.empty:
        pif["solution_id"] = pd.to_numeric(pif["solution_id"], errors="coerce").astype("Int64")
    df = master.merge(pif, on="solution_id", how="left")

    env_found = {k: _find_first(df, c) for k, c in ENV4_CANDIDATES.items()}
    price_col = _find_first(df, PRICE_CANDIDATES)
    if not all(env_found.values()) or not price_col:
        envp = build_env_price_from_scenarios(topdir, scenarios, ENV4_CANDIDATES, PRICE_CANDIDATES)
        if not envp.empty:
            df = df.merge(envp, on="solution_id", how="left")
            for k, c in ENV4_CANDIDATES.items():
                env_found[k] = env_found[k] or _find_first(df, c)
            price_col = price_col or _find_first(df, PRICE_CANDIDATES)

    env_info: Dict[str, Dict[str, str]] = {}
    df["PIF_raw"] = pd.to_numeric(df.get("PIF_mean"), errors="coerce")
    for k, col in env_found.items():
        if col:
            df[f"{k}_raw"] = pd.to_numeric(df[col], errors="coerce")
            env_info[k] = {"col": col, "unit": infer_unit_from_colname(col)}
        else:
            df[f"{k}_raw"] = np.nan
            env_info[k] = {"col": None, "unit": ""}
    if price_col:
        df["Price"] = pd.to_numeric(df[price_col], errors="coerce") * PRICE_SCALE
        env_info["Price"] = {"col": price_col, "unit": "JPY"}
    else:
        df["Price"] = np.nan
        env_info["Price"] = {"col": None, "unit": "JPY"}

    keep = ["solution_id", "PIF_raw", "Price"] + [f"{k}_raw" for k in ENV4_CANDIDATES.keys()]
    return df[keep].copy(), env_info

def _lighten(hexcolor: str, toward_white: float = 0.85):
    r, g, b = to_rgb(hexcolor)
    w = np.clip(toward_white, 0.0, 1.0)
    return (r * (1 - w) + 1 * w, g * (1 - w) + 1 * w, b * (1 - w) + 1 * w)

def _percentile_band(
    ax,
    y,
    values,
    color_base="#69b3a2",
    height=0.6,
    jitter=0.08,
    show_points=True,
    max_points=200,
    point_fill_towhite=0.88,
    point_edge_towhite=0.65,
    point_linewidth=0.7,
    point_alpha=1.0,
    point_size=20,
):
    vals = np.asarray(values)
    vals = vals[~np.isnan(vals)]
    if vals.size == 0:
        return

    p10, p25, p50, p75, p90 = np.percentile(vals, [10, 25, 50, 75, 90])
    mean = np.nanmean(vals)

    def _shade(hexcolor, alpha):
        return (*to_rgb(hexcolor), alpha)

    ax.add_patch(
        plt.Rectangle(
            (p10, y - height / 2),
            p90 - p10,
            height,
            facecolor=_shade(color_base, 0.25),
            edgecolor="none",
            zorder=1,
        )
    )
    ax.add_patch(
        plt.Rectangle(
            (p25, y - height / 3),
            p75 - p25,
            2 * height / 3,
            facecolor=_shade(color_base, 0.55),
            edgecolor="none",
            zorder=2,
        )
    )
    ax.plot([p50, p50], [y - height / 2, y + height / 2],
            color=_shade(color_base, 0.95), linewidth=2.2, zorder=3)
    ax.plot([mean], [y], marker="D", markersize=7, markerfacecolor="none",
            markeredgecolor=_shade(color_base, 0.9), zorder=3.5)

    if show_points:
        sample = vals
        if vals.size > max_points:
            sample = np.random.choice(vals, size=max_points, replace=False)
        yy = y + (np.random.rand(sample.size) - 0.5) * jitter
        face_rgb = _lighten(color_base, toward_white=point_fill_towhite)
        edge_rgb = _lighten(color_base, toward_white=point_edge_towhite)
        ax.scatter(
            sample,
            yy,
            s=point_size,
            marker="o",
            facecolors=[face_rgb],
            edgecolors=[edge_rgb],
            linewidths=point_linewidth,
            alpha=point_alpha,
            zorder=1.8,
        )

def plot_six_percentile_panels(
    scored_all,
    membership,
    env_info,
    scenario_display_map,
    price_unit="JPY",
    ref_lines: Optional[Dict[str, float]] = None,
    show_ref_label=False,
    row_step=0.68,
    band_height=0.52,
    save_svg_path: Optional[Path] = None,
):
    df = scored_all.merge(membership, on="solution_id", how="inner")
    if df.empty:
        print("[warn] No data to plot after merging scored_all with membership.")
        return
    df["ScenarioDisplay"] = df["ScenarioKey"].map(lambda k: scenario_display_map.get(k, k))
    scen_order = sorted(df["ScenarioDisplay"].unique())
    n = len(scen_order)

    panels = [
        ("GHG_raw", "GHG"),
        ("Eutrophication_raw", "Eutrophication"),
        ("Water_raw", "Water"),
        ("Land_raw", "Land"),
        ("PIF_raw", "PIF"),
        ("Price", "Price"),
    ]

    fig, axes = plt.subplots(3, 2, figsize=(12, 8.4), sharey=False)
    axes = axes.ravel()

    y_pos = np.arange(n)[::-1] * row_step
    y_min, y_max = y_pos.min(), y_pos.max()

    for i, (col, key) in enumerate(panels):
        ax = axes[i]
        if col not in df.columns or df[col].dropna().empty:
            ax.set_visible(False)
            continue

        spine_w = 0.8
        for sp in ax.spines.values():
            sp.set_linewidth(spine_w)

        y_ticks, y_labels = [], []
        for r, scen in enumerate(scen_order[::-1]):
            vals = df.loc[df["ScenarioDisplay"] == scen, col].dropna().values
            _percentile_band(
                ax,
                y=y_pos[r],
                values=vals,
                color_base=BASE_COLORS.get(key, "#69b3a2"),
                height=band_height,
                jitter=row_step * 0.12,
                show_points=True,
                max_points=200,
                point_fill_towhite=0.88,
                point_edge_towhite=0.65,
                point_linewidth=0.7,
                point_alpha=1.0,
                point_size=20,
            )
            y_ticks.append(y_pos[r])
            y_labels.append(scen)

        ax.set_yticks(y_ticks)
        if i % 2 == 0:
            ax.set_yticklabels(y_labels)
            ax.tick_params(axis="y", length=3)
        else:
            ax.set_yticklabels([])
            ax.tick_params(axis="y", length=0)

        unit = env_info.get(key, {}).get("unit", "")
        if key == "Price":
            unit = price_unit or unit
        ax.set_xlabel(f"{key} ({unit})" if unit else key)

        if ref_lines and (key in ref_lines) and pd.notnull(ref_lines[key]):
            raw_xref = float(ref_lines[key])
            xref = raw_xref * PRICE_SCALE if key == "Price" else raw_xref
            ax.axvline(xref, color="#666666", linestyle="-", linewidth=spine_w, zorder=10)
            if show_ref_label:
                ax.text(
                    0.99,
                    0.95,
                    f"current = {raw_xref}",
                    color="#444444",
                    ha="right",
                    va="top",
                    transform=ax.transAxes,
                    fontsize=12,
                )

        if key == "PIF":
            ax.axvline(0.0, color="black", linewidth=1.2, linestyle="-", zorder=9)
            ax.set_xlim(-0.15, 0.3)
        else:
            xmin, xmax = ax.get_xlim()
            if ref_lines and (key in ref_lines) and pd.notnull(ref_lines[key]):
                if key == "Price":
                    xmax = max(xmax, float(ref_lines[key]) * PRICE_SCALE)
                else:
                    xmax = max(xmax, float(ref_lines[key]))
            ax.set_xlim(xmin, xmax * 1.4)

        ax.grid(False)
        pad = row_step * 0.6
        ax.set_ylim(y_min - pad, y_max + pad)

    fig.tight_layout()
    if save_svg_path is not None:
        save_svg_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(save_svg_path), format="svg")
        print(f"[ok] figure saved to: {save_svg_path}")
    plt.show()

def export_csvs(
    scored_all: pd.DataFrame,
    membership: pd.DataFrame,
    scenario_display_map: Dict[str, str],
    panels: List[Tuple[str, str]],
    out_stats_csv: Path,
    out_long_csv: Path,
):
    df = scored_all.merge(membership, on="solution_id", how="inner").copy()
    if df.empty:
        print("[warn] nothing to export: merged is empty.")
        return
    df["ScenarioDisplay"] = df["ScenarioKey"].map(lambda k: scenario_display_map.get(k, k))

    long_rows = []
    for col, key in panels:
        if col not in df.columns:
            continue
        sub = df[["solution_id", "ScenarioDisplay", col]].dropna().copy()
        sub.columns = ["solution_id", "scenario", "value"]
        sub["metric"] = key
        long_rows.append(sub[["solution_id", "scenario", "metric", "value"]])
    long_df = (
        pd.concat(long_rows, ignore_index=True)
        if long_rows
        else pd.DataFrame(columns=["solution_id", "scenario", "metric", "value"])
    )
    out_long_csv.parent.mkdir(parents=True, exist_ok=True)
    long_df.to_csv(out_long_csv, index=False)

    stats_rows = []
    for col, key in panels:
        if col not in df.columns:
            continue
        for scen, grp in df.groupby("ScenarioDisplay"):
            vals = pd.to_numeric(grp[col], errors="coerce").dropna().values
            if vals.size == 0:
                continue
            p10, p25, p50, p75, p90 = np.percentile(vals, [10, 25, 50, 75, 90])
            stats_rows.append(
                {
                    "scenario": scen,
                    "metric": key,
                    "n": int(vals.size),
                    "min": float(np.min(vals)),
                    "p10": float(p10),
                    "p25": float(p25),
                    "median": float(p50),
                    "mean": float(np.mean(vals)),
                    "p75": float(p75),
                    "p90": float(p90),
                    "max": float(np.max(vals)),
                }
            )
    stats_df = pd.DataFrame(stats_rows).sort_values(["metric", "scenario"]).reset_index(drop=True)
    out_stats_csv.parent.mkdir(parents=True, exist_ok=True)
    stats_df.to_csv(out_stats_csv, index=False)

    print(f"[ok] saved summary to: {out_stats_csv}")
    print(f"[ok] saved long table to: {out_long_csv}")

def run_stage3_plots():
    """Stage 3: percentile-band plots and CSV exports for scenario bands."""
    if not p_master.exists():
        print(f"[Stage3] merged_all.csv not found: {p_master}; skip plotting.")
        return
    scored_all, env_info = score_min3(p_master, p_health, p_topdir, SCENARIOS)
    membership = load_membership(p_topdir, SCENARIOS)
    if membership.empty:
        print("[Stage3] No labeled solutions found in top-decile files.")
        return

    ref_lines = {
        "GHG": 2.34,
        "Water": 0.79,
        "Land": 1.78,
        "Eutrophication": 0.065,
        "PIF": 0.0,
        "Price": 727.6,
    }

    out_svg = OUT_ANALY / "scenario_percentile_panels_pricex2.svg"
    plot_six_percentile_panels(
        scored_all,
        membership,
        env_info,
        SCENARIO_DISPLAY_MAP,
        price_unit="JPY",
        ref_lines=ref_lines,
        save_svg_path=out_svg,
    )

    panels = [
        ("GHG_raw", "GHG"),
        ("Eutrophication_raw", "Eutrophication"),
        ("Water_raw", "Water"),
        ("Land_raw", "Land"),
        ("PIF_raw", "PIF"),
        ("Price", "Price"),
    ]
    out_dir = OUT_ANALY
    export_csvs(
        scored_all,
        membership,
        SCENARIO_DISPLAY_MAP,
        panels,
        out_stats_csv=out_dir / "percentile_bands_summary_pricex2.csv",
        out_long_csv=out_dir / "metric_values_long_pricex2.csv",
    )

# =============================================================================
# Main entry
# =============================================================================

if __name__ == "__main__":
    # Comment out stages you do not want to run in a given call.
    run_stage1_enumeration()
    run_stage2_scenarios()
    run_stage3_plots()