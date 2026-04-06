"""
Dietary three-color classification and QI–DI plotting utilities.

This script contains the following functional blocks:
1) Common configuration and mappings
2) Build Food_map → big-group → three-color mapping
3) Aggregate three-color food intake by Food_map, year, gender, age group
4) Compute 2011–2019 average intake per Food_map within each three-color group
5) Compute 2011–2019 average intake per coarse subgroup (e.g. meat, fish, rice)
6) Plot QI vs reversed DI (2 − DI) scatter with confidence ellipses
"""

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse
from matplotlib.lines import Line2D

# =============================================================================
# 1. COMMON CONFIGURATION
# =============================================================================

# These paths are placeholders – update them according to your project structure.
DATA_DIR = Path("data")
OUTPUT_DIR = Path("outputs")
FIG_DIR = Path("figures")

CONSUMPTION_FILE = DATA_DIR / "Japan_FoodConsumption_withCookingAdjusted_Nutrients.xlsx"
CONSUMPTION_SHEET = "Combined"

FOOD_MAP_WITH_GROUPS_FILE = DATA_DIR / "Food_map_with_groups.xlsx"

THREECOLOR_TIMESERIES_FILE = OUTPUT_DIR / "ThreeColor_FoodIntake_2011_2019_byFoodMap.xlsx"
THREECOLOR_FOODMAP_AVG_FILE = OUTPUT_DIR / "ThreeColor_FoodMap_Avg_2011_2019.xlsx"
THREECOLOR_SUBGROUP_AVG_FILE = OUTPUT_DIR / "ThreeColor_Subgroups_Avg_2011_2019.xlsx"

NBS_QI_DI_FILE = DATA_DIR / "NBS_QI_DI_from_Annual_all.xlsx"
QI_DI_SHEET = "Subscores"
QI_DI_FIG_FILE = FIG_DIR / "QI_DIrev_scatter_border.svg"

AGE_ORDER = ["20-29", "30-39", "40-49", "50-59", "60-69", "Over 70"]
GENDER_ORDER = ["Male", "Female"]
COLOR_ORDER = ["Red", "Yellow", "Green"]
YEAR_MIN, YEAR_MAX = 2011, 2019

# Mapping: visualization category → 8 broad groups
CATEGORY_MAP = {
    "Meat": "Meat",
    "Fish": "Meat",
    "Eggs": "Egg_Dairy",
    "Dairy foods": "Egg_Dairy",
    "All vegetables": "Vegetables",
    "Tubers or Starchy Vegetables": "Vegetables",
    "Whole grains": "Grains",
    "Additives": "Additives",
    "Fruits": "Fruits",
    "Legumes": "Legumes",
    "Beverage & Alcohol": "Beverage & Alcohol",
}

# Mapping: 8 broad groups → three-color groups
THREE_COLOR_MAP = {
    "Meat": "Red",
    "Egg_Dairy": "Red",
    "Legumes": "Red",
    "Grains": "Yellow",
    "Additives": "Yellow",
    "Beverage & Alcohol": "Yellow",
    "Vegetables": "Green",
    "Fruits": "Green",
}

# Manual three-color overrides for selected Food_map entries (Japanese labels)
MANUAL_THREECOLOR = {
    "その他の小麦加工品": "Yellow",
    "その他の豆・加工品": "Red",
    "その他の鳥肉": "Red",
    "たくあん・その他の漬け物": "Green",
    "でんぷん・加工品": "Yellow",
    "とうもろこし・加工品": "Yellow",
    "大豆(全粒)・加工品": "Red",
    "種実類": "Red",
    "米加工品": "Yellow",
    "肉類(内臓)": "Red",
    "葉類漬け物": "Green",
    "鯨肉": "Red",
}


# =============================================================================
# 2. BUILD Food_map → BigGroup → ThreeColorGroup MAPPING
# =============================================================================

def build_three_color_mapping(df: pd.DataFrame,
                              use_manual_overrides: bool = True) -> pd.DataFrame:
    """
    Build a mapping from Food_map to big groups and three-color groups.

    Parameters
    ----------
    df : DataFrame
        Input data with columns ["Food_map", "Visualization category"].
    use_manual_overrides : bool
        If True, apply MANUAL_THREECOLOR to override three-color groups
        for specific Food_map entries.

    Returns
    -------
    mapping_df : DataFrame
        Columns: ["Food_map", "Visualization category", "BigGroup", "ThreeColorGroup"]
        with duplicates dropped.
    """
    mapping_df = (
        df[["Food_map", "Visualization category"]]
        .dropna(subset=["Food_map"])
        .drop_duplicates()
        .copy()
    )

    mapping_df["BigGroup"] = mapping_df["Visualization category"].map(CATEGORY_MAP)
    mapping_df["ThreeColorGroup"] = mapping_df["BigGroup"].map(THREE_COLOR_MAP)

    if use_manual_overrides:
        mask_manual = mapping_df["Food_map"].isin(MANUAL_THREECOLOR.keys())
        mapping_df.loc[mask_manual, "ThreeColorGroup"] = (
            mapping_df.loc[mask_manual, "Food_map"].map(MANUAL_THREECOLOR)
        )

    mapping_df = mapping_df.sort_values(
        by=["ThreeColorGroup", "BigGroup", "Food_map"],
        na_position="last"
    ).reset_index(drop=True)

    # Add index column for inspection
    mapping_df.insert(0, "No", np.arange(1, len(mapping_df) + 1, dtype=int))

    return mapping_df


def export_food_map_with_groups():
    """
    Read the consumption file, build Food_map → group mapping,
    and export to FOOD_MAP_WITH_GROUPS_FILE.
    """
    df = pd.read_excel(CONSUMPTION_FILE, sheet_name=CONSUMPTION_SHEET)
    df = df[df["Group"].isin(AGE_ORDER)].copy()

    mapping_df = build_three_color_mapping(df, use_manual_overrides=True)

    FOOD_MAP_WITH_GROUPS_FILE.parent.mkdir(parents=True, exist_ok=True)
    mapping_df.to_excel(FOOD_MAP_WITH_GROUPS_FILE, index=False)

    print(f"Exported {len(mapping_df)} records to {FOOD_MAP_WITH_GROUPS_FILE.resolve()}")
    print(mapping_df.head(10))


# =============================================================================
# 3. THREE-COLOR INTAKE BY Food_map × YEAR × GENDER × AGE GROUP
# =============================================================================

def load_threecolor_mapping(df_raw: pd.DataFrame) -> pd.DataFrame:
    """
    Load Food_map → ThreeColorGroup mapping from FOOD_MAP_WITH_GROUPS_FILE.
    If the file is missing or invalid, build the mapping from rules.

    Returns
    -------
    map_clean : DataFrame
        Columns: ["Food_map", "ThreeColorGroup"] (unique, non-null).
    """
    try:
        mapping = pd.read_excel(FOOD_MAP_WITH_GROUPS_FILE)
        if not {"Food_map", "ThreeColorGroup"}.issubset(mapping.columns):
            raise ValueError("Mapping file does not contain required columns.")
        map_clean = (
            mapping[["Food_map", "ThreeColorGroup"]]
            .dropna(subset=["Food_map", "ThreeColorGroup"])
            .drop_duplicates()
        )
    except Exception as exc:
        print(f"Could not reliably read mapping file ({exc}). "
              f"Building mapping from rules instead.")
        mapping_full = build_three_color_mapping(df_raw, use_manual_overrides=True)
        map_clean = (
            mapping_full[["Food_map", "ThreeColorGroup"]]
            .dropna(subset=["Food_map", "ThreeColorGroup"])
            .drop_duplicates()
        )
    return map_clean


def export_threecolor_timeseries_by_foodmap():
    """
    Aggregate consumption by ThreeColorGroup × Food_map × Year × Gender × Group,
    and export per-color sheets (Red/Yellow/Green) with complete grids.

    Output: THREECOLOR_TIMESERIES_FILE
    """
    df = pd.read_excel(CONSUMPTION_FILE, sheet_name=CONSUMPTION_SHEET)
    df = df[df["Group"].isin(AGE_ORDER)].copy()
    df = df[(df["Year"] >= YEAR_MIN) & (df["Year"] <= YEAR_MAX)].copy()

    mapping = load_threecolor_mapping(df)

    merged = df.merge(mapping, on="Food_map", how="left")

    # Check unmapped entries for manual inspection (does not stop execution)
    unmapped = (
        merged[merged["ThreeColorGroup"].isna()]["Food_map"]
        .dropna()
        .unique()
    )
    if len(unmapped) > 0:
        print("The following Food_map entries are not assigned to a ThreeColorGroup:")
        for x in unmapped:
            print("  -", x)

    merged = merged.dropna(subset=["ThreeColorGroup"]).copy()

    grouped = (
        merged.groupby(
            ["ThreeColorGroup", "Food_map", "Year", "Gender", "Group"],
            as_index=False
        )["Consumption_g"].sum()
    )

    genders = sorted(merged["Gender"].dropna().unique())
    years = list(range(YEAR_MIN, YEAR_MAX + 1))

    color_foods = (
        merged[["Food_map", "ThreeColorGroup"]]
        .dropna()
        .drop_duplicates()
        .groupby("ThreeColorGroup")["Food_map"]
        .unique()
        .to_dict()
    )

    sheets = {}
    for color in COLOR_ORDER:
        foods = color_foods.get(color, [])
        if len(foods) == 0:
            continue

        idx = pd.MultiIndex.from_product(
            [foods, years, genders, AGE_ORDER],
            names=["Food_map", "Year", "Gender", "Group"]
        )

        sub = (
            grouped[grouped["ThreeColorGroup"] == color]
            .drop(columns=["ThreeColorGroup"])
            .set_index(["Food_map", "Year", "Gender", "Group"])
            .reindex(idx, fill_value=0)
            .reset_index()
        )
        sub.insert(0, "ThreeColorGroup", color)
        sheets[color] = sub

    THREECOLOR_TIMESERIES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(THREECOLOR_TIMESERIES_FILE) as writer:
        for color, sub in sheets.items():
            sub.to_excel(writer, sheet_name=color, index=False)

    print(f"Exported three-color time series to {THREECOLOR_TIMESERIES_FILE.resolve()}")
    for color, sub in sheets.items():
        print(color, "rows:", len(sub))


# =============================================================================
# 4. 2011–2019 AVERAGE INTAKE BY Food_map WITHIN EACH THREE-COLOR GROUP
# =============================================================================

def export_threecolor_foodmap_average():
    """
    Compute 2011–2019 average consumption per Food_map within each
    ThreeColorGroup, by age group and gender.

    Output: THREECOLOR_FOODMAP_AVG_FILE (sheets: Red, Yellow, Green)
    """
    df = pd.read_excel(CONSUMPTION_FILE, sheet_name=CONSUMPTION_SHEET)
    df = df[(df["Year"] >= YEAR_MIN) & (df["Year"] <= YEAR_MAX)].copy()
    df = df[df["Group"].isin(AGE_ORDER)].copy()

    mapping = pd.read_excel(FOOD_MAP_WITH_GROUPS_FILE)
    if not {"Food_map", "ThreeColorGroup"}.issubset(mapping.columns):
        raise ValueError("Mapping file must contain 'Food_map' and 'ThreeColorGroup' columns.")

    map_clean = (
        mapping[["Food_map", "ThreeColorGroup"]]
        .dropna(subset=["Food_map", "ThreeColorGroup"])
        .drop_duplicates()
    )

    merged = df.merge(map_clean, on="Food_map", how="left")

    unmapped = (
        merged[merged["ThreeColorGroup"].isna()]["Food_map"]
        .dropna()
        .drop_duplicates()
        .tolist()
    )
    if unmapped:
        print("The following Food_map entries are not assigned to a ThreeColorGroup:")
        for x in unmapped:
            print("  -", x)

    merged = merged.dropna(subset=["ThreeColorGroup"]).copy()

    avg = (
        merged.groupby(
            ["ThreeColorGroup", "Food_map", "Gender", "Group"],
            as_index=False
        )["Consumption_g"]
        .mean()
        .rename(columns={"Consumption_g": "Avg_2011_2019"})
    )

    tables = {}
    for color in COLOR_ORDER:
        sub = avg[avg["ThreeColorGroup"] == color].copy()
        if sub.empty:
            continue

        pivot = sub.pivot_table(
            index=["Group", "Gender"],
            columns="Food_map",
            values="Avg_2011_2019",
            fill_value=0
        )

        idx = pd.MultiIndex.from_product(
            [AGE_ORDER, GENDER_ORDER],
            names=["Group", "Gender"]
        )
        pivot = pivot.reindex(idx)

        tidy = pivot.reset_index()
        tables[color] = tidy

    THREECOLOR_FOODMAP_AVG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(THREECOLOR_FOODMAP_AVG_FILE) as writer:
        for color, df_out in tables.items():
            df_out.to_excel(writer, sheet_name=color, index=False)

    print(f"Exported three-color averages by Food_map to {THREECOLOR_FOODMAP_AVG_FILE.resolve()}")
    for color, df_out in tables.items():
        print(color, "sheet shape:", df_out.shape)


# =============================================================================
# 5. 2011–2019 AVERAGE INTAKE BY COARSE SUBGROUPS WITHIN EACH THREE-COLOR GROUP
# =============================================================================

def assign_red_subgroup(food: str) -> str | None:
    """
    Assign a coarse subgroup label for Red group items
    (meat, fish, eggs, soy products, dairy products, seaweed).
    """
    s = str(food)

    # Seaweed
    if any(k in s for k in ["かいそう", "海藻"]):
        return "かいそう"

    # Fish and seafood (check fish-related patterns first)
    if any(k in s for k in [
        "さけ", "ます", "まぐろ", "かじき", "たい", "かれい",
        "いか", "たこ", "えび", "かに", "貝", "鯨",
        "魚介", "生魚", "いわし", "あじ",
        "佃煮", "練り製品", "缶詰"
    ]) or "魚" in s:
        return "魚"

    # Eggs
    if "卵" in s:
        return "卵"

    # Soy products
    if any(k in s for k in ["大豆", "豆腐", "納豆", "油揚げ", "豆・加工品", "大豆加工品"]):
        return "大豆製品"

    # Milk and dairy products
    if any(k in s for k in ["牛乳", "乳製品", "発酵乳", "チーズ", "ヨーグルト", "乳酸菌飲料", "その他の乳類"]):
        return "牛乳・乳製品"

    # Meat and processed meat
    if any(k in s for k in ["肉", "ハム", "ソーセージ", "畜肉"]):
        return "肉"

    return None


YELLOW_EXPLICIT = {
    "うどん、中華めん類": "めん",
    "その他の小麦加工品": "ごはん",
    "その他の油脂": "あぶら",
    "その他の穀類": "ごはん",
    "そば・加工品": "めん",
    "でんぷん・加工品": "いも",
    "とうもろこし・加工品": "ごはん",
    "キャンディー類": "さとう",
    "バター": "あぶら",
    "パスタ類": "めん",
    "パン類(菓子パンを除く)": "パン",
    "マヨネーズ": "あぶら",
    "マーガリン": "あぶら",
    "動物性油脂": "あぶら",
    "即席中華めん": "めん",
    "小麦粉類": "ごはん",
    "植物性油脂": "あぶら",
    "砂糖・甘味料類": "さとう",
    "米": "ごはん",
    "米加工品": "ごはん",
    "菓子パン類": "パン",
}


def assign_yellow_subgroup(food: str) -> str | None:
    """
    Assign a coarse subgroup label for Yellow group items
    (rice, bread, noodles, potatoes, oils, sugar/sweets).
    """
    s = str(food)

    if s in YELLOW_EXPLICIT:
        return YELLOW_EXPLICIT[s]

    if "パン" in s:
        return "パン"
    if any(k in s for k in ["めん", "麺", "うどん", "そば"]):
        return "めん"
    if any(k in s for k in ["いも", "芋", "でんぷん"]):
        return "いも"
    if any(k in s for k in ["油", "あぶら", "オイル", "マーガリン", "マヨネーズ", "バター"]):
        return "あぶら"
    if any(k in s for k in ["砂糖", "さとう", "菓子", "キャンディ", "ケーキ", "ビスケット", "ジャム"]):
        return "さとう"
    if any(k in s for k in ["米", "ごはん", "精米", "穀類"]):
        return "ごはん"

    return None


GREEN_EXPLICIT = {
    "いちご": "くだもの",
    "きのこ類": "きのこ",
    "きゅうり": "やさい",
    "さつまいも・加工品": "やさい",
    "じゃがいも・加工品": "やさい",
    "その他のいも・加工品": "やさい",
    "その他の淡色野菜": "やさい",
    "その他の生果": "くだもの",
    "その他の緑黄色野菜": "やさい",
    "たくあん・その他の漬け物": "やさい",
    "たまねぎ": "やさい",
    "にんじん": "やさい",
    "はくさい": "やさい",
    "ほうれん草": "やさい",
    "りんご": "くだもの",
    "キャベツ": "やさい",
    "トマト": "やさい",
    "バナナ": "くだもの",
    "ピーマン": "やさい",
    "大根": "やさい",
    "柑橘類": "くだもの",
    "葉類漬け物": "やさい",
    "藻類": "やさい",
}


def assign_green_subgroup(food: str) -> str:
    """
    Assign a coarse subgroup label for Green group items
    (vegetables, mushrooms, fruits).
    """
    s = str(food)

    if s in GREEN_EXPLICIT:
        return GREEN_EXPLICIT[s]

    if "きのこ" in s:
        return "きのこ"
    if any(k in s for k in ["いちご", "りんご", "バナナ", "柑橘", "果", "フルーツ"]):
        return "くだもの"

    # Default: vegetables
    return "やさい"


COLOR_CONFIG = {
    "Red": {
        "sub_col": "Red_Subgroup",
        "labels": ["肉", "魚", "卵", "大豆製品", "牛乳・乳製品", "かいそう"],
        "assign_func": assign_red_subgroup,
    },
    "Yellow": {
        "sub_col": "Yellow_Subgroup",
        "labels": ["ごはん", "パン", "めん", "いも", "あぶら", "さとう"],
        "assign_func": assign_yellow_subgroup,
    },
    "Green": {
        "sub_col": "Green_Subgroup",
        "labels": ["やさい", "きのこ", "くだもの"],
        "assign_func": assign_green_subgroup,
    },
}


def export_threecolor_subgroup_average():
    """
    For each three-color group, aggregate all Food_map entries into coarse
    subgroups (e.g. meat, fish, rice, vegetables), then compute the average
    consumption over 2011–2019 by age group and gender.

    Output: THREECOLOR_SUBGROUP_AVG_FILE (sheets: Red, Yellow, Green)
    """
    df = pd.read_excel(CONSUMPTION_FILE, sheet_name=CONSUMPTION_SHEET)
    df = df[(df["Year"] >= YEAR_MIN) & (df["Year"] <= YEAR_MAX)].copy()
    df = df[df["Group"].isin(AGE_ORDER)].copy()

    mapping = pd.read_excel(FOOD_MAP_WITH_GROUPS_FILE)
    if not {"Food_map", "ThreeColorGroup"}.issubset(mapping.columns):
        raise ValueError("Mapping file must contain 'Food_map' and 'ThreeColorGroup' columns.")

    map_clean = (
        mapping[["Food_map", "ThreeColorGroup"]]
        .dropna(subset=["Food_map", "ThreeColorGroup"])
        .drop_duplicates()
    )

    merged = df.merge(map_clean, on="Food_map", how="left")

    unmapped = (
        merged[merged["ThreeColorGroup"].isna()]["Food_map"]
        .dropna()
        .drop_duplicates()
        .tolist()
    )
    if unmapped:
        print("The following Food_map entries are not assigned to a ThreeColorGroup:")
        for x in unmapped:
            print("  -", x)

    merged = merged.dropna(subset=["ThreeColorGroup"]).copy()

    sheets = {}
    for color, cfg in COLOR_CONFIG.items():
        sub = merged[merged["ThreeColorGroup"] == color].copy()
        if sub.empty:
            continue

        sub[cfg["sub_col"]] = sub["Food_map"].apply(cfg["assign_func"])
        sub = sub.dropna(subset=[cfg["sub_col"]])

        yearly = (
            sub.groupby(
                ["Year", "Group", "Gender", cfg["sub_col"]],
                as_index=False
            )["Consumption_g"]
            .sum()
        )

        avg = (
            yearly.groupby(
                ["Group", "Gender", cfg["sub_col"]],
                as_index=False
            )["Consumption_g"]
            .mean()
            .rename(columns={"Consumption_g": "Avg_2011_2019"})
        )

        pivot = avg.pivot_table(
            index=["Group", "Gender"],
            columns=cfg["sub_col"],
            values="Avg_2011_2019",
            fill_value=0
        )

        idx = pd.MultiIndex.from_product(
            [AGE_ORDER, GENDER_ORDER],
            names=["Group", "Gender"]
        )
        pivot = pivot.reindex(idx)

        cols = [c for c in cfg["labels"] if c in pivot.columns]
        pivot = pivot[cols]

        tidy = pivot.reset_index()
        sheets[color] = tidy

    THREECOLOR_SUBGROUP_AVG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(THREECOLOR_SUBGROUP_AVG_FILE) as writer:
        for color, df_out in sheets.items():
            df_out.to_excel(writer, sheet_name=color, index=False)

    print(f"Exported three-color subgroup averages to {THREECOLOR_SUBGROUP_AVG_FILE.resolve()}")
    for color, df_out in sheets.items():
        print(color, "sheet shape:", df_out.shape)


# =============================================================================
# 6. QI vs REVERSED DI (2 − DI) SCATTER WITH CONFIDENCE ELLIPSES
# =============================================================================

def _agg_mean(row: pd.Series, cols: list[str]) -> float:
    v = row[cols].astype(float)
    v = v[v.notna()]
    return float(v.mean()) if len(v) > 0 else np.nan


def confidence_ellipse(points: np.ndarray,
                       ax: plt.Axes,
                       conf: float = 0.95,
                       edgecolor: str = "k",
                       linestyle: str = "-",
                       linewidth: float = 2.0):
    """
    Draw a confidence ellipse for 2D data points.

    Parameters
    ----------
    points : array-like, shape (n_samples, 2)
        Input points.
    ax : matplotlib Axes
        Axes on which to draw the ellipse.
    conf : float
        Confidence level (default 0.95).
    edgecolor : str
        Ellipse edge color.
    linestyle : str
        Ellipse line style.
    linewidth : float
        Ellipse line width.
    """
    pts = np.asarray(points, float)
    pts = pts[np.isfinite(pts).all(1)]
    if pts.shape[0] < 2:
        return None, None

    mean = pts.mean(axis=0)
    cov = np.cov(pts, rowvar=False)

    # 95% quantile of chi-square distribution with 2 degrees of freedom
    chi2 = 5.991
    evals, evecs = np.linalg.eigh(cov)
    width = 2 * np.sqrt(chi2 * evals[1])
    height = 2 * np.sqrt(chi2 * evals[0])
    angle = np.degrees(np.arctan2(evecs[1, 1], evecs[0, 1]))

    ell = Ellipse(
        xy=mean,
        width=width,
        height=height,
        angle=angle,
        edgecolor=edgecolor,
        facecolor="none",
        linewidth=linewidth,
        linestyle=linestyle,
        alpha=0.95,
        zorder=3,
    )
    ax.add_patch(ell)
    return ell, mean


def plot_qi_vs_reversed_di():
    """
    Read QI and DI subscores, compute aggregated QI and reversed DI (2 − DI),
    and generate a scatter plot with confidence ellipses for each age × gender group.

    Output: QI_DI_FIG_FILE
    """
    plt.rcParams.update({
        "font.family": "Arial",
        "font.size": 20,
        "text.color": "black",
        "axes.labelcolor": "black",
        "xtick.color": "black",
        "ytick.color": "black",
        "axes.edgecolor": "black",
        "svg.fonttype": "none",  # keep text as text objects for vector editors
    })

    df = pd.read_excel(NBS_QI_DI_FILE, sheet_name=QI_DI_SHEET).rename(columns={"Group": "AgeBin"})
    df = df[df["AgeBin"].isin(AGE_ORDER)].copy()
    df["Year"] = pd.to_numeric(df["Year"], errors="coerce")

    qi_cols = ["qi::Protein", "qi::Carbohydrate", "qi::Total fiber", "qi::Vitamin C", "qi::Calcium"]
    di_cols = ["di::Fat", "di::Cholesterol", "di::Salt equivalent"]

    df["QI_total"] = df.apply(lambda r: _agg_mean(r, qi_cols), axis=1)
    df["DI_total"] = df.apply(lambda r: _agg_mean(r, di_cols), axis=1)

    df["DI_rev"] = 2 - df["DI_total"]
    df = df.dropna(subset=["QI_total", "DI_rev", "Gender", "AgeBin"])

    gender_order = ["Female", "Male"]
    age_color = {
        "20-29": "#F3A66B",
        "30-39": "#F3DE74",
        "40-49": "#C43A3A",
        "50-59": "#E7A7D6",
        "60-69": "#8CC6E3",
        "Over 70": "#4B86C5",
    }
    gender_mark = {"Female": "o", "Male": "s"}

    fig, ax = plt.subplots(figsize=(10, 8))

    x_min, x_max = 0.95, 1.5
    y_min, y_max = 0.0, max(df["DI_rev"].max(), 1.5)
    ax.set_xlim(x_min, x_max)
    ax.set_ylim(y_min, y_max + 0.05)

    # Preferred quadrant (upper right) with light shading
    ax.fill_between([1.0, x_max], 1.0, y_max + 0.05, alpha=0.10, zorder=0)

    # Reference lines at 1.0
    ax.axvline(1.0, color="black", linestyle="--", linewidth=1.2, zorder=1)
    ax.axhline(1.0, color="black", linestyle="--", linewidth=1.2, zorder=1)

    for age in AGE_ORDER:
        for gender in gender_order:
            gi = df[(df["AgeBin"] == age) & (df["Gender"] == gender)]
            if gi.empty:
                continue

            pts = gi[["QI_total", "DI_rev"]].to_numpy(float)
            ax.scatter(
                gi["QI_total"],
                gi["DI_rev"],
                s=40,
                marker=gender_mark[gender],
                facecolor=age_color[age],
                edgecolor="white",
                linewidth=0.9,
                alpha=0.85,
                zorder=2,
            )
            linestyle = "--" if gender == "Male" else "-"
            _, mean = confidence_ellipse(
                pts,
                ax,
                conf=0.95,
                edgecolor=age_color[age],
                linestyle=linestyle,
                linewidth=2.2,
            )
            if mean is not None:
                ax.scatter(
                    [mean[0]],
                    [mean[1]],
                    s=120,
                    marker=gender_mark[gender],
                    facecolor="none",
                    edgecolor=age_color[age],
                    linewidth=2.0,
                    zorder=4,
                )

    # Thicker outer border
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_color("black")
        spine.set_linewidth(2.0)

    ax.tick_params(axis="both", direction="in", length=5, width=1)
    ax.set_xlabel("Qualifying Index (QI, higher is better)", labelpad=10)
    ax.set_ylabel("Reversed DI (2 − DI, higher is better)", labelpad=10)

    # Legends
    age_handles = [
        Line2D(
            [0], [0],
            marker="o",
            color="none",
            markerfacecolor=c,
            markeredgecolor="white",
            markersize=8,
            label=a,
        )
        for a, c in age_color.items()
    ]
    gender_handles = [
        Line2D(
            [0], [0],
            marker=mk,
            color="black",
            markerfacecolor="none",
            markersize=8,
            label=g,
        )
        for g, mk in gender_mark.items()
    ]

    leg1 = ax.legend(handles=age_handles, title="Age group", frameon=False, loc="upper left")
    ax.add_artist(leg1)
    ax.legend(handles=gender_handles, title="Gender", frameon=False, loc="lower right")

    plt.tight_layout()

    QI_DI_FIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(QI_DI_FIG_FILE, format="svg", bbox_inches="tight")
    plt.show()

    print("Saved QI–DI figure to:", QI_DI_FIG_FILE.resolve())


# =============================================================================
# 7. EXAMPLE MAIN (OPTIONAL)
# =============================================================================

if __name__ == "__main__":
    # Uncomment the blocks you want to run.

    # 1) Build Food_map mapping table
    # export_food_map_with_groups()

    # 2) Three-color time series by Food_map
    # export_threecolor_timeseries_by_foodmap()

    # 3) Three-color averages by Food_map
    # export_threecolor_foodmap_average()

    # 4) Three-color averages by coarse subgroups
    # export_threecolor_subgroup_average()

    # 5) Plot QI vs reversed DI
    # plot_qi_vs_reversed_di()