from pathlib import Path
import pandas as pd, numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def draw(f, changes, O):
    order = ["Ani-25", "Ani-50", "Ani-75", "Ani-100", "PSC", "VGT", "VGN", "WSK", "Flex"]
    groups = [
        "Grains / tubers",
        "Sugar",
        "Legumes / nuts",
        "Vegetables / fungi",
        "Fruit",
        "Fish",
        "Meat / eggs",
        "Dairy",
        "Fats",
        "Sweets / beverages",
        "Condiments",
    ]
    colors = plt.get_cmap("tab20").colors
    plt.rcParams.update(
        {
            "font.family": ["Arial", "DejaVu Sans"],
            "font.size": 7,
            "pdf.fonttype": 42,
            "svg.fonttype": "none",
        }
    )
    measures = [
        ("GHG_kg", "GHG emissions (kg CO2e/day)"),
        ("cropland_m2yr", "Cropland (m²·year/day)"),
        ("bluewater_m3", "Blue water consumption (m³/day)"),
        ("P_g", "Mineral P fertilizer (g P/day)"),
    ]
    for figid, (key, label) in enumerate(measures, 2):
        x = f.pivot_table(
            index=["scenario", "sex", "age"],
            columns="food_group",
            values="new_" + key,
            aggfunc="sum",
        ).reindex(columns=groups)
        x.reset_index().to_csv(O / f"Figure_S{figid}_data.csv", index=False)
        fig, axs = plt.subplots(3, 3, figsize=(7.2, 6.4), sharey=True)
        for ax, s in zip(axs.flat, order):
            a = x.loc[s].sort_index()
            bottom = np.zeros(len(a))
            for j, g in enumerate(groups):
                ax.bar(np.arange(12), a[g], bottom=bottom, color=colors[j], width=0.85, label=g)
                bottom += a[g].values
            ax.set_title(s, fontweight="bold")
            ax.set_xticks(range(12))
            ax.set_xticklabels(
                [("F" if sex == "Female" else "M") + age.replace("-", "–") for sex, age in a.index],
                rotation=90,
                fontsize=5,
            )
            ax.spines[["top", "right"]].set_visible(False)
        fig.supylabel(label)
        handles, labels = axs.flat[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", ncol=4, frameon=False, fontsize=6)
        fig.tight_layout(rect=(0.02, 0, 1, 0.88))
        for ext in ["png", "pdf", "svg"]:
            fig.savefig(O / f"Figure_S{figid}.{ext}", dpi=300)
        plt.close(fig)
    fig, axs = plt.subplots(2, 2, figsize=(7.2, 6.2))
    for ax, (key, label) in zip(axs.flat, measures):
        source = changes[changes.metric == key].set_index(["scenario", "food_group"])
        a = source.pct_of_baseline.unstack().reindex(index=order, columns=groups)
        a.rename_axis(columns="food_group").stack().rename("pct_of_baseline").reset_index().assign(
            metric=key
        ).to_csv(O / f"Figure_S6_{key}.csv", index=False)
        im = ax.imshow(a.T, vmin=-15, vmax=15, cmap="RdBu_r", aspect="auto")
        ax.set_title(label)
        ax.set_xticks(range(9), order, rotation=90)
        ax.set_yticks(range(len(groups)), groups, fontsize=6)
    fig.subplots_adjust(left=0.19, right=0.80, bottom=0.13, top=0.94, wspace=0.8, hspace=0.45)
    cax = fig.add_axes([0.90, 0.25, 0.02, 0.50])
    fig.colorbar(im, cax=cax, label="Contribution to change (% of total baseline)")
    for ext in ["png", "pdf", "svg"]:
        fig.savefig(O / f"Figure_S6.{ext}", dpi=300)
    plt.close(fig)
