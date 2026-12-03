"""Matched-exposure population impact fractions and shared parameter uncertainty."""

import numpy as np
import pandas as pd

DISEASES = ["CHD", "Stroke", "Colorectal cancer", "Type 2 diabetes"]


def compute_pif(baskets, functions, knots, main):
    index = ["scenario", "sex", "age"]
    old, new = [
        baskets.pivot(index=index, columns="id", values=col).sort_index()
        for col in ["baseline_g", "grams"]
    ]
    selected = old.index.get_level_values("scenario").isin(main)
    main_index = old.index[selected]
    intervals, profiles = [], []
    # Start both correlation models at the published seed. Consume variates in
    # the order of the dose-response register, including zero-variance knots.
    draws = 10000
    models = ("Perfect", "Exponential")
    rng = {m: np.random.default_rng(20261120) for m in models}
    for disease in DISEASES:
        point = np.zeros(len(old))
        sims = {m: np.zeros((len(main_index), draws)) for m in models}
        for term in functions[functions.outcome == disease].itertuples():
            ids = [int(i) for i in term.NHNS_ids.split(",")]
            a, b = [df[ids].sum(axis=1).to_numpy() for df in (old, new)]
            if term.function.startswith("interpolate"):
                curve = knots[
                    (knots.disease == disease) & (knots.food == term.exposure)
                ].sort_values("g_day")
                x = curve.g_day.to_numpy()
                assert len(x) > 1
                basis = np.eye(len(x))
                weights = np.column_stack([np.interp(b, x, v) - np.interp(a, x, v) for v in basis])
                delta = weights @ np.log(curve.RR)
                sd = np.log(curve.upper / curve.lower).to_numpy() / 3.92
                corr = np.exp(-np.abs(x[:, None] - x[None, :]) / (x[-1] / 4))
                for m in models:
                    noise = (
                        np.tile(rng[m].standard_normal((1, draws)), (len(x), 1))
                        if m == "Perfect"
                        else np.linalg.cholesky(corr) @ rng[m].standard_normal((len(x), draws))
                    )
                    sims[m] += delta[selected, None] + (weights[selected] * sd) @ noise
            else:
                weights = (b - a) / term.dose_g_day
                delta = weights * np.log(term.estimate)
                sd = np.log(term.upper / term.lower) / 3.92
                for m in models:
                    sims[m] += weights[selected, None] * (
                        np.log(term.estimate) + sd * rng[m].standard_normal(draws)
                    )
            point += delta
        pif = -100 * np.expm1(point)
        profiles.append(old.index.to_frame(index=False).assign(disease=disease, PIF_pct=pif))
        for scenario in main:
            ix = main_index.get_level_values("scenario") == scenario
            assert ix.sum() == 12
            for m in models:
                summary = (-100 * np.expm1(sims[m][ix])).mean(axis=0)
                low, high = np.quantile(summary, [0.025, 0.975])
                intervals.append((scenario, m, disease, pif[selected][ix].mean(), low, high))
    uncertainty = pd.DataFrame(
        intervals, columns=["scenario", "correlation", "disease", "PIF_pct", "q025", "q975"]
    )
    return pd.concat(profiles, ignore_index=True), uncertainty
