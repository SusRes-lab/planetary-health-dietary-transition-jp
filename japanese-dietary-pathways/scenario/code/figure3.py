"""Draw the three panels from recalculated group-specific profiles."""

import numpy as np, pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.colors import LinearSegmentedColormap


def draw(pif, means, nraw, OUT):
    plt.rcParams.update(
        {
            "font.family": ["Arial", "DejaVu Sans"],
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "axes.unicode_minus": True,
            "font.size": 7,
            "savefig.facecolor": "white",
        }
    )

    order = [
        "Ani-25",
        "Ani-50",
        "Ani-75",
        "Ani-100",
        "PSC",
        "VGT",
        "VGN",
        "WSK",
        "Flex",
    ]  # nine main scenarios; Flex split -> Supplement
    p = pif.pivot_table(index="scenario", columns="disease", values="PIF_pct").loc[
        order, ["CHD", "Stroke", "Colorectal cancer", "Type 2 diabetes"]
    ]
    m = means.loc[order]
    nraw = nraw[nraw.scenario.isin(order)].copy()
    n = nraw.groupby(["nutrient", "scenario"]).delta_NBS_points.mean().unstack()[order]
    np.testing.assert_allclose(
        n.sum().values, m.dNBS.values, atol=1e-8
    )  # contributions add to ΔNBS
    capped = sorted(
        k
        for k, g in nraw.groupby("nutrient")
        if (g.baseline_ratio >= 1).all() and (g.scenario_ratio >= 1).all()
    )
    assert np.allclose(n.loc[capped], 0)

    BLUE, RED, LINE = "#2C7BB6", "#D73027", "#BBBBBB"
    PIFMAP = LinearSegmentedColormap.from_list(
        "pif", ["#F4FAFC", "#ABD9E9", "#74ADD1", "#2C7BB6", "#1B4F7A"]
    )
    FS = 6.5  # one text size inside all panels
    W, Hh = 159.2, 155.5  # mm (15.92 cm wide, as Figure 1)
    fig = plt.figure(figsize=(W / 25.4, Hh / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(Hh, 0)
    ax.axis("off")

    def t(x, y, s, ha="left", color="black", weight="normal"):
        ax.text(x, y, s, ha=ha, va="center", fontsize=FS, color=color, fontweight=weight)

    def letter(y, s):  # Fig. 1/2: bold black panel letter
        ax.text(1.4, y, s, ha="left", va="center", fontsize=10, fontweight="bold")

    def frame(y0, y1):
        ax.add_patch(Rectangle((0.6, y0), W - 1.2, y1 - y0, fill=False, ec="black", lw=0.8))

    CW = 12.4
    xs = np.r_[44.0 + np.arange(4) * CW, 98.0 + np.arange(5) * CW]

    def names(y):
        for x, s in zip(xs, order):
            t(x, y, s, "center", weight="bold")

    def guides(y0, y1):
        x = (xs[3] + xs[4]) / 2
        ax.plot([x, x], [y0, y1], color=LINE, lw=0.5, zorder=0)

    def num(v, d=1):
        return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v):.{d}f}"

    # ---- a: PIF -------------------------------------------------------------------------------
    frame(0.6, 36.0)
    letter(4.6, "a")
    for a, b, s in [(xs[0], xs[3], "Animal-food reduction"), (xs[4], xs[8], "Dietary patterns")]:
        ax.add_patch(Rectangle((a - 5.7, 2.6), b - a + 11.4, 4.0, fc="black", lw=0))
        t((a + b) / 2, 4.6, s, "center", "white", "bold")
    names(9.8)
    for j, (d, lab) in enumerate(
        [
            ("CHD", "Coronary heart disease (PIF, %)"),
            ("Stroke", "Stroke (PIF, %)"),
            ("Colorectal cancer", "Colorectal cancer (PIF, %)"),
            ("Type 2 diabetes", "Type 2 diabetes (PIF, %)"),
        ]
    ):
        y = 15.6 + j * 5.0
        t(3.4, y, lab)
        for x, s in zip(xs, order):
            v = p.at[s, d]
            ax.add_patch(
                Rectangle((x - 5.7, y - 2.3), 11.4, 4.6, fc=PIFMAP(v / 16), ec="white", lw=0.6)
            )
            t(
                x,
                y,
                f"{v:.1f}",
                "center",
                "white" if v > 10 else "black",
                "bold" if v > 10 else "normal",
            )

    # ---- b: footprints and cost ---------------------------------------------------------------
    frame(36.0, 70.4)
    letter(40.0, "b")
    names(40.0)
    rows = [
        ("GHG_kg_pct", "Greenhouse gas emissions (%)", 25, 1),
        ("cropland_m2yr_pct", "Cropland occupation (%)", 25, 1),
        ("bluewater_m3_pct", "Blue water consumption (%)", 25, 1),
        ("P_g_pct", "Mineral P fertilizer (%)", 25, 1),
        ("delta_JPY", "Retail food cost (JPY/day)", 80, 1),
    ]
    for j, (k, lab, lim, d) in enumerate(rows):
        y = 45.6 + j * 5.0
        t(3.4, y + 0.6, lab)
        for x, v in zip(xs, m[k]):
            t(x, y - 0.2, num(v, d), "center")
            yy = y + 2.0
            ax.plot([x - 5, x + 5], [yy, yy], color="#DDDDDD", lw=0.5, zorder=0)
            ax.plot([x, x], [yy - 0.8, yy + 0.8], color="black", lw=0.4)
            w = 5.0 * max(-1, min(1, v / lim))
            ax.add_patch(
                Rectangle((x, yy - 0.65), w, 1.3, fc=BLUE if v < 0 else RED, ec="none", zorder=2)
            )
    guides(43.0, 69.4)

    # ---- c: nutrient intake changes (uncapped) -------------------------------------------------
    # Isocaloric scenarios: % change in the energy-adjusted ratio equals % change in intake.
    nraw["pct"] = (nraw.scenario_intake / nraw.baseline_intake - 1) * 100
    np.testing.assert_allclose(
        nraw.pct, (nraw.scenario_ratio / nraw.baseline_ratio - 1) * 100, atol=1e-8
    )
    pct = nraw.groupby(["nutrient", "scenario"]).pct.mean().unstack()[order]
    below = (
        nraw.assign(b=nraw.scenario_ratio < 1)
        .groupby(["nutrient", "scenario"])
        .b.sum()
        .unstack()[order]
    )
    base = nraw.groupby("nutrient").baseline_ratio.mean()
    short = sorted([k for k in base.index if k not in capped], key=lambda k: base[k])
    cap_rows = sorted(capped, key=lambda k: base[k])
    frame(70.4, Hh - 0.6)
    letter(74.4, "c")
    names(74.4)
    t(33.0, 74.4, "2019 ratio", "center", weight="bold")
    dy = 2.95
    nm = {}

    def size(v):
        return 1.5 if abs(v) < 2 else max(3, min(abs(v), 200) * 0.40)

    def block(rows_, y):
        for j, k in enumerate(rows_):
            if j % 2 == 0:
                ax.add_patch(
                    Rectangle((1.4, y - dy / 2), W - 2.8, dy, fc="#F2F2F2", ec="none", zorder=-2)
                )
            t(3.4, y, nm.get(k, k))
            b = base[k]
            t(
                33.0,
                y,
                f"{b:.2f}",
                "center",
                RED if b < 1 else "black",
                "bold" if b < 1 else "normal",
            )
            for x, s in zip(xs, order):
                v = pct.at[k, s]
                ring = below.at[k, s] >= 6
                ax.scatter(
                    x,
                    y,
                    s=size(v),
                    color="#CCCCCC" if abs(v) < 2 else BLUE if v > 0 else RED,
                    edgecolor="black" if ring else "none",
                    linewidth=0.8 if ring else 0,
                    zorder=3,
                )
            y += dy
        return y

    y = block(short, 79.6)
    ax.plot(
        [1.4, W - 1.4],
        [y - dy / 2 + 0.5, y - dy / 2 + 0.5],
        color="black",
        lw=0.4,
        ls=(0, (2, 1.5)),
    )
    y = block(cap_rows, y + 1.0)
    guides(77.0, y - dy / 2)
    yt = y + 1.6
    ax.plot([1.4, W - 1.4], [yt - 2.4, yt - 2.4], color="black", lw=0.6)
    t(3.4, yt, "Change in NBS (points)", weight="bold")
    for x, v in zip(xs, m.dNBS):
        t(x, yt, num(v), "center", weight="bold")
    yl = yt + 5.0
    for x, v, lab in [(4, 100, "+100%"), (19, 25, "+25%"), (33, -25, "−25%"), (47, -100, "−100%")]:
        ax.scatter(x, yl, s=size(v), color=BLUE if v > 0 else RED, edgecolor="none")
        t(x + 3.0, yl, lab)
    ax.scatter(64, yl, s=size(50), color="white", edgecolor="black", linewidth=0.8)
    t(67, yl, "Below the reference in at least 6 of 12 groups")
    assert yl + 2.5 < Hh - 0.6, yl

    for ext in ["png", "pdf", "svg"]:
        fig.savefig(OUT / f"Figure_3.{ext}", dpi=600 if ext == "png" else None)
    n.round(5).to_csv(
        OUT / "Figure_3_source_NBS_contributions_by_nutrient.csv", encoding="utf-8-sig"
    )
    long = pd.concat(
        [pct.stack().rename("intake_change_pct"), below.stack().rename("groups_below_reference")],
        axis=1,
    ).reset_index()
    long["capped_in_all_groups"] = long.nutrient.isin(capped)
    long.to_csv(OUT / "Figure_3c_nutrient_changes.csv", index=False)
    base.rename("baseline_ratio").to_csv(OUT / "Figure_3c_baseline_ratios.csv")
    plt.close(fig)
