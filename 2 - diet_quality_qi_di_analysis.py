"""
Diet-quality metrics and demographic contrasts based on QI/DI subscores.

This module derives composite indicators (NBS, QI_Energy, DI_Fat, DI_Salt),
fits simple regression models linking overall nutrient balance to risk
nutrients, and summarises age-stratified differences in diet quality
(Young / Mid-age / Elderly vs Others). It also provides publication-ready
figures to visualise these relationships.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.gridspec import GridSpec

# =============================================================================
# CONFIG
# =============================================================================

DATA_DIR = Path("data")
FIG_DIR = Path("figures")

IN_QI_DI_XLSX = DATA_DIR / "NBS_QI_DI_from_Annual_all.xlsx"
SHEET_SUBSCORES = "Subscores"

PANEL3_PNG = FIG_DIR / "NBS_x3_Energy_Fat_Salt.png"
PANEL3_SVG = FIG_DIR / "NBS_x3_Energy_Fat_Salt.svg"

COMBINED_PNG = FIG_DIR / "Young_Elderly_QI_DI_combined.png"
COMBINED_SVG = FIG_DIR / "Young_Elderly_QI_DI_combined.svg"

AGE_ORDER = ["20-29", "30-39", "40-49", "50-59", "60-69", "Over 70"]
GENDER_ORDER = ["Female", "Male"]

AGE_COLOR = {
    "20-29": "#F3A66B",
    "30-39": "#F3DE74",
    "40-49": "#C43A3A",
    "50-59": "#E7A7D6",
    "60-69": "#8CC6E3",
    "Over 70": "#4B86C5",
}
GENDER_MARK = {"Female": "o", "Male": "s"}

SCATTER_EDGE = "white"
LINE_COLOR = "#E67E22"
BAND_COLOR = "#CFE8FF"
GRID_COLOR = "#D9D9D9"


# =============================================================================
# COMMON HELPERS
# =============================================================================

def ols_stats(x, y):
    """Simple OLS on x, y. Returns intercept, slope, R², cleaned x, y."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    m = np.isfinite(x) & np.isfinite(y)
    x = x[m]
    y = y[m]
    if len(x) < 2:
        return np.nan, np.nan, np.nan, x, y

    xb, yb = x.mean(), y.mean()
    Sxx = np.sum((x - xb) ** 2)
    Sxy = np.sum((x - xb) * (y - yb))
    Syy = np.sum((y - yb) ** 2)
    if Sxx == 0:
        return np.nan, np.nan, np.nan, x, y

    b = Sxy / Sxx
    a = yb - b * xb
    yhat = a + b * x
    RSS = np.sum((y - yhat) ** 2)
    R2 = 1 - RSS / Syy if Syy > 0 else np.nan
    return a, b, R2, x, y


def bootstrap_band(x, y, B=2000, seed=0):
    """Bootstrap slopes and intercepts for simple linear regression."""
    rng = np.random.default_rng(seed)
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    m = np.isfinite(x) & np.isfinite(y)
    x = x[m]
    y = y[m]
    n = len(x)
    if n < 2:
        return np.array([np.nan]), np.array([np.nan])

    slopes, inters = [], []
    for _ in range(B):
        idx = rng.integers(0, n, n)
        xb = x[idx]
        yb = y[idx]
        xbb, ybb = xb.mean(), yb.mean()
        Sxx = np.sum((xb - xbb) ** 2)
        if Sxx == 0:
            continue
        Sxy = np.sum((xb - xbb) * (yb - ybb))
        b = Sxy / Sxx
        a = ybb - b * xbb
        slopes.append(b)
        inters.append(a)
    return np.array(inters), np.array(slopes)


# =============================================================================
# 1) 3-PANEL FIGURE: NBS vs QI_Energy / DI_Fat / DI_Salt
# =============================================================================

def _plot_panel_nbs_vs_metric(ax, df, y_col, base_fs=22, title=""):
    """Plot one panel: NBS vs y_col with OLS and bootstrap band."""
    x = df["NBS"].astype(float).to_numpy()
    y = df[y_col].astype(float).to_numpy()
    x_f = x[np.isfinite(x)]
    y_f = y[np.isfinite(y)]

    if len(x_f) == 0 or len(y_f) == 0:
        return

    x_min, x_max = np.nanpercentile(x_f, [2, 98])
    y_min, y_max = np.nanpercentile(y_f, [2, 98])
    x_pad = 0.05 * (x_max - x_min if x_max > x_min else 0.1)
    y_pad = 0.08 * (y_max - y_min if y_max > y_min else 0.1)
    ax.set_xlim(x_min - x_pad, x_max + x_pad)
    ax.set_ylim(y_min - y_pad, y_max + y_pad)

    ax.grid(True, color=GRID_COLOR, linewidth=1, linestyle=":", alpha=0.6)

    for age in AGE_ORDER:
        for gender in GENDER_ORDER:
            sub = df[(df["AgeBin"] == age) & (df["Gender"] == gender)]
            if sub.empty:
                continue
            ax.scatter(
                sub["NBS"],
                sub[y_col],
                s=55,
                marker=GENDER_MARK[gender],
                facecolor=AGE_COLOR[age],
                edgecolor=SCATTER_EDGE,
                linewidth=0.8,
                alpha=0.9,
                zorder=2,
            )

    a, b, R2, xx, yy = ols_stats(df["NBS"], df[y_col])
    inters, slopes = bootstrap_band(xx, yy, B=2000, seed=0)
    xgrid = np.linspace(ax.get_xlim()[0], ax.get_xlim()[1], 200)

    if np.isfinite(inters).any() and np.isfinite(slopes).any():
        y_preds = np.array([aa + bb * xgrid for aa, bb in zip(inters, slopes)])
        y_lo, y_hi = np.nanpercentile(y_preds, [2.5, 97.5], axis=0)
        ax.fill_between(xgrid, y_lo, y_hi, color=BAND_COLOR, alpha=0.55, zorder=1)

    if np.isfinite(a) and np.isfinite(b):
        y_fit = a + b * xgrid
        ax.plot(xgrid, y_fit, linewidth=3.0, color=LINE_COLOR, zorder=3)

    ax.axvline(1.0, ls="--", lw=1.6, color="black", alpha=0.85)
    ax.axhline(1.0, ls="--", lw=1.6, color="black", alpha=0.85)

    ax.set_xlabel("NBS", fontsize=base_fs)
    ax.set_ylabel(y_col, fontsize=base_fs)
    if title:
        ax.set_title(title, pad=6, fontsize=base_fs)

    if np.isfinite(R2) and np.isfinite(b):
        ax.text(
            0.02,
            0.98,
            f"R²={R2:.2f}\nslope={b:.3f}",
            transform=ax.transAxes,
            ha="left",
            va="top",
            color="black",
            fontsize=base_fs,
        )

    for spine in ax.spines.values():
        spine.set_linewidth(1.8)
        spine.set_color("black")


def plot_nbs_vs_qi_di_panels(base_fs=22):
    """
    Generate a 3-panel figure:
        (1) NBS vs QI_Energy
        (2) NBS vs DI_Fat
        (3) NBS vs DI_Salt
    with OLS regression and bootstrap confidence bands.
    """
    df = pd.read_excel(IN_QI_DI_XLSX, sheet_name=SHEET_SUBSCORES).rename(
        columns={"Group": "AgeBin"}
    )
    df["Year"] = pd.to_numeric(df["Year"], errors="coerce")
    df = df[df["AgeBin"].isin(AGE_ORDER)].copy()
    if "Gender" in df.columns:
        df = df[df["Gender"].isin(GENDER_ORDER)].copy()

    qi_cols_for_nbs = [
        c for c in df.columns if str(c).startswith("qi::") and c != "qi::Energy"
    ]
    df["NBS"] = df[qi_cols_for_nbs].astype(float).mean(axis=1, skipna=True)

    if not {"Energy", "E_ref"}.issubset(df.columns):
        raise ValueError("Missing columns 'Energy' or 'E_ref' in Subscores sheet.")
    df["QI_Energy"] = pd.to_numeric(df["Energy"], errors="coerce") / pd.to_numeric(
        df["E_ref"], errors="coerce"
    )

    if "di::Fat" not in df.columns or "di::Salt equivalent" not in df.columns:
        raise ValueError("Missing 'di::Fat' or 'di::Salt equivalent' columns.")
    df["DI_Fat"] = pd.to_numeric(df["di::Fat"], errors="coerce")
    df["DI_Salt"] = pd.to_numeric(df["di::Salt equivalent"], errors="coerce")

    plt.rcParams.update(
        {
            "font.family": "Arial",
            "font.size": base_fs,
            "axes.titlesize": base_fs,
            "axes.labelsize": base_fs,
            "xtick.labelsize": base_fs,
            "ytick.labelsize": base_fs,
            "legend.fontsize": base_fs,
            "figure.titlesize": base_fs,
            "text.color": "black",
            "axes.labelcolor": "black",
            "axes.edgecolor": "black",
            "xtick.color": "black",
            "ytick.color": "black",
            "svg.fonttype": "none",
        }
    )

    fig_w, fig_h = 14, 7
    fig, axes = plt.subplots(1, 3, figsize=(fig_w, fig_h), sharex=False)

    _plot_panel_nbs_vs_metric(axes[0], df, "QI_Energy", base_fs=base_fs)
    _plot_panel_nbs_vs_metric(axes[1], df, "DI_Fat", base_fs=base_fs)
    axes[1].set_ylabel("")
    _plot_panel_nbs_vs_metric(axes[2], df, "DI_Salt", base_fs=base_fs)
    axes[2].set_ylabel("")

    age_handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            color="none",
            markerfacecolor=AGE_COLOR[a],
            markeredgecolor=SCATTER_EDGE,
            markersize=8,
            label=a,
        )
        for a in AGE_ORDER
    ]
    gender_handles = [
        Line2D(
            [0],
            [0],
            marker=mk,
            color="black",
            markerfacecolor="none",
            markersize=8,
            label=g,
        )
        for g, mk in GENDER_MARK.items()
    ]

    leg1 = axes[0].legend(
        handles=age_handles, title="Age group", frameon=False, loc="upper left"
    )
    axes[0].add_artist(leg1)
    axes[0].legend(
        handles=gender_handles, title="Gender", frameon=False, loc="lower right"
    )

    plt.tight_layout()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    plt.savefig(PANEL3_PNG, dpi=300, bbox_inches="tight")
    plt.savefig(PANEL3_SVG, format="svg", bbox_inches="tight")
    plt.close(fig)

    print("Saved:", PANEL3_PNG)
    print("Saved:", PANEL3_SVG)


# =============================================================================
# 2) 2-PANEL FIGURE: YOUNG/ELDERLY vs OTHERS
# =============================================================================

def _to_age3(agebin: str):
    if agebin in ["20-29", "30-39"]:
        return "Young"
    if agebin in ["40-49", "50-59"]:
        return "Mid-age"
    if agebin in ["60-69", "Over 70"]:
        return "Elderly"
    return np.nan


def _mean_sd_by_age3(df, cols):
    g = df.groupby("Age3")[cols]
    return g.mean(numeric_only=True), g.std(numeric_only=True)


def _means_sds_two_groups(df, cols, focal_group, others_groups):
    mean_df, sd_df = _mean_sd_by_age3(df, cols)
    focal_mean = mean_df.loc[focal_group, cols]
    focal_sd = sd_df.loc[focal_group, cols]
    valid_others = [g for g in others_groups if g in mean_df.index]
    others_mean = mean_df.loc[valid_others, cols].mean(axis=0)
    others_sd = sd_df.loc[valid_others, cols].mean(axis=0)
    return focal_mean.values, focal_sd.values, others_mean.values, others_sd.values


def _plot_side_by_side_dotline(
    ax,
    xlabels,
    focal_mean,
    focal_sd,
    others_mean,
    others_sd,
    focal_label,
    others_label,
    ylabel,
    title,
    threshold=1.0,
    others_on_right=True,
):
    n = len(xlabels)
    x = np.arange(n, dtype=float)
    dx = 0.18

    ax.grid(True, color=GRID_COLOR, linestyle=":", linewidth=1, alpha=0.6)

    if others_on_right:
        x_focal = x - dx
        x_others = x + dx
    else:
        x_focal = x + dx
        x_others = x - dx

    ax.errorbar(
        x_others,
        others_mean,
        yerr=others_sd,
        fmt="o",
        color="#76448A",
        ecolor="black",
        elinewidth=1.2,
        capsize=3,
        markersize=20,
        alpha=0.95,
        markeredgecolor="black",
        markeredgewidth=0.5,
        label=others_label,
        zorder=2,
    )
    ax.errorbar(
        x_focal,
        focal_mean,
        yerr=focal_sd,
        fmt="o",
        color="#C39BD3",
        ecolor="black",
        elinewidth=1.2,
        capsize=3,
        markersize=20,
        alpha=0.95,
        markeredgecolor="black",
        markeredgewidth=0.5,
        label=focal_label,
        zorder=3,
    )

    ax.axhline(threshold, linestyle="--", linewidth=1.2, color="gray")

    ax.set_xticks(x)
    ax.set_xticklabels(xlabels, rotation=25, ha="right")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend(frameon=False, ncols=2, loc="upper left")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def plot_young_elderly_qi_di_comparison(base_fs=16):
    """
    Generate a 2-panel figure:
        Left  : Young vs Others (several QI indicators)
        Right : Elderly vs Others (Salt DI),
    showing mean ± SD as paired dots.
    """
    df = pd.read_excel(IN_QI_DI_XLSX, sheet_name=SHEET_SUBSCORES).rename(
        columns={"Group": "AgeBin"}
    )
    df["Age3"] = df["AgeBin"].map(_to_age3)
    df = df[df["Age3"].notna()].copy()

    df["QI_Energy"] = pd.to_numeric(df["Energy"], errors="coerce") / pd.to_numeric(
        df["E_ref"], errors="coerce"
    )

    qi_keys = [
        "QI_Energy",
        "qi::Total dietary fiber" if "qi::Total dietary fiber" in df.columns
        else ("qi::Total fiber" if "qi::Total fiber" in df.columns else None),
        "qi::Calcium",
        "qi::Magnesium",
        "qi::Vitamin C",
        "qi::Vitamin D",
    ]
    qi_keys = [c for c in qi_keys if c and c in df.columns]

    qi_labels = {
        "QI_Energy": "Energy",
        "qi::Total dietary fiber": "Total fiber",
        "qi::Total fiber": "Total fiber",
        "qi::Calcium": "Calcium",
        "qi::Magnesium": "Magnesium",
        "qi::Vitamin C": "Vitamin C",
        "qi::Vitamin D": "Vitamin D",
    }
    xlabels_qi = [qi_labels.get(c, c) for c in qi_keys]

    y_mean, y_sd, yo_mean, yo_sd = _means_sds_two_groups(
        df, qi_keys, focal_group="Young", others_groups=["Mid-age", "Elderly"]
    )

    if "di::Salt equivalent" not in df.columns:
        raise ValueError("Missing column: 'di::Salt equivalent'")
    e_mean, e_sd, eo_mean, eo_sd = _means_sds_two_groups(
        df, ["di::Salt equivalent"], focal_group="Elderly", others_groups=["Young", "Mid-age"]
    )

    plt.rcParams.update(
        {
            "font.family": "Arial",
            "font.size": base_fs,
            "axes.labelcolor": "black",
            "axes.edgecolor": "black",
            "xtick.color": "black",
            "ytick.color": "black",
            "svg.fonttype": "none",
        }
    )

    fig = plt.figure(figsize=(16, 6))  # 2:1 ratio
    gs = GridSpec(nrows=1, ncols=2, width_ratios=[3, 1], figure=fig)

    ax_left = fig.add_subplot(gs[0, 0])
    ax_right = fig.add_subplot(gs[0, 1])

    _plot_side_by_side_dotline(
        ax=ax_left,
        xlabels=xlabels_qi,
        focal_mean=y_mean,
        focal_sd=y_sd,
        others_mean=yo_mean,
        others_sd=yo_sd,
        focal_label="Young",
        others_label="Others",
        ylabel="QI (≥1 better)",
        title="Young",
        threshold=1.0,
        others_on_right=True,
    )

    _plot_side_by_side_dotline(
        ax=ax_right,
        xlabels=["Salt eq"],
        focal_mean=e_mean,
        focal_sd=e_sd,
        others_mean=eo_mean,
        others_sd=eo_sd,
        focal_label="Elderly",
        others_label="Others",
        ylabel="DI (≤1 better)",
        title="Elderly",
        threshold=1.0,
        others_on_right=True,
    )

    plt.tight_layout()
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(COMBINED_PNG, dpi=300, bbox_inches="tight")
    fig.savefig(COMBINED_SVG, bbox_inches="tight")
    plt.close(fig)

    print("Saved:", COMBINED_PNG)
    print("Saved:", COMBINED_SVG)


# =============================================================================
# MAIN (OPTIONAL)
# =============================================================================

if __name__ == "__main__":
    # Uncomment what you want to run
    # plot_nbs_vs_qi_di_panels(base_fs=22)
    # plot_young_elderly_qi_di_comparison(base_fs=16)
    pass
