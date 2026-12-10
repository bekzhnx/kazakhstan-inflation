"""Monthly inflation analysis. Each question displays its results in the notebook."""

import logging
from math import ceil
from textwrap import fill

import numpy as np
import pandas as pd
from IPython import get_ipython
from IPython.display import Image, Markdown, display
from matplotlib.figure import Figure
from scipy import stats

if __package__:
    from . import config as cfg
else:
    import config as cfg

log = logging.getLogger(__name__)


def load_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keep the full monthly calendar so a lag always counts calendar months."""
    panel = pd.read_csv(cfg.PANEL_FILE, index_col="month")
    panel.index = pd.PeriodIndex(panel.index, freq="M")
    expected = pd.period_range(cfg.START_MONTH, cfg.END_MONTH, freq="M")
    if not panel.index.equals(expected):
        raise ValueError("The panel must contain every month once, in order.")
    groups = pd.read_csv(cfg.CATEGORY_FILE)
    groups["month"] = pd.PeriodIndex(groups["month"], freq="M")
    if groups.duplicated(["category", "month"]).any():
        raise ValueError("Duplicate category and month")
    return panel, groups


def note(text: str) -> None:
    """Display a paragraph below the relevant result."""
    if get_ipython() is None:
        log.info("%s", text)
    else:
        display(Markdown(text))


def show_figure(fig: Figure, name: str, finding: str, limitation: str) -> None:
    """Save the exact chart displayed in the notebook and explain its limits."""
    cfg.FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    path = cfg.FIGURE_DIR / f"{name}.png"
    for axis in fig.axes:
        axis.spines[["top", "right"]].set_visible(False)
        axis.set_axisbelow(True)
    fig.savefig(path, dpi=cfg.FIGURE_DPI, bbox_inches="tight")
    if get_ipython() is None:
        log.info("Saved %s", path)
    else:
        display(
            Image(filename=str(path), width=int(fig.get_figwidth() * cfg.DISPLAY_DPI))
        )
    note(f"{finding} {limitation}")


def compound(changes: pd.Series) -> float:
    """Convert percent changes to growth factors and multiply them."""
    factors = 1 + changes / cfg.PERCENT_BASE
    return (factors.prod() - 1) * cfg.PERCENT_BASE


def annual_table(groups: pd.DataFrame) -> pd.DataFrame:
    """Require complete years so partial growth cannot enter the ranking."""
    years = groups["month"].dt.year
    data = groups.loc[years.between(cfg.FULL_YEAR_START, cfg.FULL_YEAR_END)].copy()
    data["year"] = data["month"].dt.year
    by_year = data.groupby(["category", "year"])["mom_pct"]
    counts = by_year.count().unstack(fill_value=0)
    if not counts.eq(cfg.MONTHS_PER_YEAR).all().all():
        raise ValueError("A category lacks a full year of monthly changes.")
    table = by_year.agg(compound).unstack()
    by_category = data.groupby("category")["mom_pct"]
    table["Mean m/m %"] = by_category.mean()
    table["Total %"] = by_category.agg(compound)
    table["n months"] = by_category.count()
    return table.sort_values("Total %", ascending=False)


def question_one(groups: pd.DataFrame) -> None:
    """Rank comparable spending categories by compounded growth."""
    table = annual_table(groups)
    excluded = [cfg.OVERALL, cfg.OLD_CATEGORY, *cfg.NEW_CATEGORIES]
    ranked = table.loc[~table.index.isin(excluded)]
    note(
        f"Each annual percentage compounds **n = {cfg.MONTHS_PER_YEAR} months**. "
        "The mean is the arithmetic monthly average. The total compounds all months in the row. "
        "Published monthly changes are rounded, so compounded totals can differ from official annual figures."
    )
    note(
        f"The ranking excludes **{cfg.OLD_CATEGORY}** and both 2026-only categories "
        f"(**{cfg.NEW_CATEGORIES[0]}** and **{cfg.NEW_CATEGORIES[1]}**). "
        "The overall basket and the discontinued category appear separately for reference."
    )
    display(ranked.round(cfg.GROWTH_DECIMALS))
    display(table.loc[[cfg.OVERALL, cfg.OLD_CATEGORY]].round(cfg.GROWTH_DECIMALS))
    ordered = ranked.iloc[::-1]
    fig = Figure(figsize=cfg.BAR_SIZE, layout="constrained")
    axis = fig.subplots()
    labels = [fill(name, cfg.LABEL_WIDTH) for name in ordered.index]
    bars = axis.barh(labels, ordered["Total %"], color=cfg.TEAL)
    axis.bar_label(bars, fmt="%.1f%%", padding=cfg.BAR_PADDING)
    axis.margins(x=cfg.BAR_MARGIN)
    axis.grid(axis="x", color=cfg.GRID)
    axis.set_title(
        f"Compounded price growth by spending category, {cfg.FULL_YEAR_START}–{cfg.FULL_YEAR_END}",
        loc="left",
    )
    axis.set_xlabel(
        f"Cumulative change (%)   •   n = {ranked['n months'].iloc[0]} months per category"
    )
    show_figure(
        fig,
        "q1_category_growth",
        f"Among comparable categories, **{ranked.index[0]}** rose fastest at **{ranked['Total %'].iloc[0]:.1f}%**, followed by {ranked.index[1]} at {ranked['Total %'].iloc[1]:.1f}%.",
        "The bars do not measure each category’s contribution to overall inflation because they omit spending weights.",
    )


def question_two(panel: pd.DataFrame) -> None:
    """Use each series' available months and report its sample standard deviation."""
    rows = []
    for period, (start, end) in cfg.PERIODS.items():
        for column, label in cfg.SERIES_LABELS.items():
            values = panel.loc[start:end, column].dropna()
            row = {"Period": period, "Series": label, "n": len(values)}
            row.update(values.agg(["mean", "median", "std", "min", "max"]).to_dict())
            rows.append(row)
    note(
        "All values are monthly percentage changes. Each row uses the same n for its five statistics. The standard deviation uses n − 1."
    )
    display(
        pd.DataFrame(rows).set_index(["Period", "Series"]).round(cfg.DISPLAY_DECIMALS)
    )


def correlations(panel: pd.DataFrame) -> pd.DataFrame:
    """Test each pair on its own shared months, using two-sided alternatives."""
    rows = []
    for x, y in cfg.PAIRS:
        pair = panel[[x, y]].dropna()
        for method, test in (
            ("Pearson", stats.pearsonr),
            ("Spearman", stats.spearmanr),
        ):
            result = test(pair[x], pair[y])
            rows.append(
                {
                    "method": method,
                    "x": x,
                    "y": y,
                    "n": len(pair),
                    "r": result.statistic,
                    "p": result.pvalue,
                }
            )
    return pd.DataFrame(rows).set_index(["method", "x", "y"])


def show_matrices(panel: pd.DataFrame, results: pd.DataFrame) -> None:
    """Put the coefficient, p-value and pair count in each matrix cell."""
    names = list(cfg.SERIES_LABELS.values())
    for method, rows in results.groupby(level="method", sort=False):
        matrix = pd.DataFrame(index=names, columns=names, dtype=object)
        for column, label in cfg.SERIES_LABELS.items():
            matrix.loc[label, label] = f"1 (n={panel[column].count()})"
        for (_, x, y), row in rows.iterrows():
            a = cfg.SERIES_LABELS[x]
            b = cfg.SERIES_LABELS[y]
            cell = f"{row.r:.3f} (p={row.p:.4g}, n={int(row.n)})"
            matrix.loc[a, b] = cell
            matrix.loc[b, a] = cell
        note(f"**{method} correlations**")
        display(matrix)


def scatter(panel: pd.DataFrame, x: str, y: str, prefix: str) -> None:
    """Fit an ordinary least-squares line to the same pairs used for Pearson r."""
    pair = panel[[x, y]].dropna()
    fit = stats.linregress(pair[x], pair[y])
    ends = np.array([pair[x].min(), pair[x].max()])
    a = cfg.SERIES_LABELS[x]
    b = cfg.SERIES_LABELS[y]
    fig = Figure(figsize=cfg.SCATTER_SIZE, layout="constrained")
    axis = fig.subplots()
    axis.grid(color=cfg.GRID)
    axis.scatter(
        pair[x], pair[y], color=cfg.TEAL, alpha=cfg.POINT_ALPHA, edgecolors="none"
    )
    axis.plot(
        ends, fit.intercept + fit.slope * ends, color=cfg.ORANGE, label="Linear fit"
    )
    axis.set_xlabel(f"{a} monthly change (%)")
    axis.set_ylabel(f"{b} monthly change (%)")
    sample = (
        "All available months" if prefix == "q3" else "After flagged months are removed"
    )
    axis.set_title(
        f"{sample}   •   n = {len(pair)}   •   Pearson r = {fit.rvalue:.3f}", loc="left"
    )
    axis.legend(frameon=False)
    direction = "higher" if fit.slope > 0 else "lower"
    if prefix == "q6":
        limitation = "Removing extreme months changes the sample, so this line cannot tell us how the relationship behaves during large shocks."
    elif y == cfg.BRENT:
        limitation = "The plot cannot distinguish a direct link from common shocks that affect both oil prices and the tenge."
    else:
        limitation = f"The same-month fit does not show whether {a} caused inflation or whether prices responded in later months."
    show_figure(
        fig,
        f"{prefix}_{x}_vs_{y}",
        f"When the monthly {a} change is one percentage point larger, the fitted monthly {b} change is {abs(fit.slope):.3f} percentage points {direction}.",
        limitation,
    )


def show_correlations(panel: pd.DataFrame, prefix: str) -> pd.DataFrame:
    """Use identical displays for the original and restricted samples."""
    results = correlations(panel)
    show_matrices(panel, results)
    for x, y in cfg.PAIRS:
        scatter(panel, x, y, prefix)
    return results


def question_three(panel: pd.DataFrame) -> pd.DataFrame:
    """Report both measures and retain the baseline for the robustness comparison."""
    note(
        "Each pair uses only months observed for both series. The diagonal gives each series’ own n. "
        "Two-sided p-values are unadjusted and assume independent observations. Serial dependence can make them misleading."
    )
    return show_correlations(panel, "q3")


def lag_table(panel: pd.DataFrame) -> pd.DataFrame:
    """Shift before dropping gaps, then use pointwise Fisher intervals."""
    rows = []
    for column in (cfg.USD, cfg.BRENT):
        for lag in cfg.LAGS:
            pair = pd.concat(
                [panel[column].shift(lag), panel[cfg.CPI]], axis=1
            ).dropna()
            result = stats.pearsonr(pair[column], pair[cfg.CPI])
            interval = result.confidence_interval(cfg.CONFIDENCE)
            rows.append(
                {
                    "series": cfg.SERIES_LABELS[column],
                    "lag": lag,
                    "n": len(pair),
                    "r": result.statistic,
                    "low": interval.low,
                    "high": interval.high,
                }
            )
    return pd.DataFrame(rows)


def question_four(panel: pd.DataFrame) -> int:
    """Compare calendar lags and select the largest absolute USD correlation."""
    table = lag_table(panel)
    note(
        "Lag k pairs the predictor in month t − k with CPI in month t. Lag zero is contemporaneous. "
        "The strongest lag maximizes absolute Pearson r, with ties going to the shorter lag. "
        "The 95% Fisher intervals are pointwise, assume independent pairs and do not adjust for searching across lags."
    )
    display(table.set_index(["series", "lag"]).round(cfg.DISPLAY_DECIMALS))
    fig = Figure(figsize=cfg.LAG_SIZE, layout="constrained")
    axes = fig.subplots(ncols=2, sharey=True)
    best = {}
    for axis, column, color in zip(axes, (cfg.USD, cfg.BRENT), (cfg.TEAL, cfg.BLUE)):
        label = cfg.SERIES_LABELS[column]
        rows = table.loc[table["series"] == label]
        best[column] = rows.loc[rows["r"].abs().idxmax()]
        errors = [rows["r"] - rows["low"], rows["high"] - rows["r"]]
        axis.bar(
            rows["lag"], rows["r"], yerr=errors, color=color, capsize=cfg.ERROR_CAP
        )
        axis.axhline(0, color="black", linewidth=1)
        axis.grid(axis="y", color=cfg.GRID)
        ticks = [f"{lag}\nn={n}" for lag, n in zip(rows["lag"], rows["n"])]
        axis.set_xticks(rows["lag"], ticks)
        axis.set_title(label, loc="left")
        axis.set_xlabel("Lag in months")
    axes[0].set_ylabel("Pearson r with monthly CPI change")
    fig.suptitle("Earlier monthly changes and inflation, with 95% intervals")
    usd = best[cfg.USD]
    oil = best[cfg.BRENT]
    crosses_zero = (table["low"] <= 0) & (table["high"] >= 0)
    show_figure(
        fig,
        "q4_lag_correlations",
        f"The largest absolute correlations occur at lag {int(usd.lag)} for USD/KZT (r = {usd.r:.3f}, n = {int(usd.n)}) and lag {int(oil.lag)} for Brent (r = {oil.r:.3f}, n = {int(oil.n)}).",
        f"{crosses_zero.sum()} of {len(table)} intervals include zero, and the chart does not establish a reliable forecasting lag or a causal effect.",
    )
    return int(usd.lag)


def sector_gap(sample: pd.DataFrame) -> float:
    """Use pairwise observations for both correlations within the same sample."""
    matrix = sample.corr()
    return matrix.loc[cfg.USD, cfg.NON_FOOD] - matrix.loc[cfg.USD, cfg.SERVICES]


def bootstrap_gap(sample: pd.DataFrame) -> tuple[float, float]:
    """Resample circular blocks of calendar rows, preserving both sectors together."""
    rng = np.random.default_rng(cfg.RANDOM_SEED)
    size = len(sample)
    blocks = ceil(size / cfg.BLOCK_MONTHS)
    differences = []
    for _ in range(cfg.BOOTSTRAP_DRAWS):
        starts = rng.integers(0, size, size=blocks)
        positions = []
        for start in starts:
            for offset in range(cfg.BLOCK_MONTHS):
                positions.append((start + offset) % size)
        draw = sample.iloc[positions[:size]]
        differences.append(sector_gap(draw))
    tail = (1 - cfg.CONFIDENCE) / 2
    low, high = np.quantile(differences, [tail, 1 - tail])
    return float(low), float(high)


def question_five(panel: pd.DataFrame, lag: int) -> None:
    """Compare dependent correlations at the USD lag chosen in Q4."""
    sample = panel[[cfg.USD, cfg.NON_FOOD, cfg.SERVICES]].copy()
    sample[cfg.USD] = sample[cfg.USD].shift(lag)
    sample = sample.loc[cfg.COMPONENT_START : cfg.END_MONTH]
    rows = []
    for column, sector in (
        (cfg.NON_FOOD, "Non-food goods"),
        (cfg.SERVICES, "Paid services"),
    ):
        pair = sample[[cfg.USD, column]].dropna()
        rows.append(
            {
                "Sector": sector,
                "n": len(pair),
                "Pearson r": pair[cfg.USD].corr(pair[column]),
            }
        )
    note(
        f"USD/KZT change at lag **{lag}** is paired with sector inflation from {cfg.COMPONENT_START} through {cfg.END_MONTH}."
    )
    display(pd.DataFrame(rows).set_index("Sector").round(cfg.DISPLAY_DECIMALS))
    difference = sector_gap(sample)
    low, high = bootstrap_gap(sample)
    significant = low > 0 or high < 0
    decision = (
        "statistically significant" if significant else "not statistically significant"
    )
    note(
        f"**Non-food minus services** = {difference:+.3f}, with a 95% bootstrap interval of "
        f"**[{low:+.3f}, {high:+.3f}]**. The difference is **{decision}** at the two-sided 5% level "
        f"because the interval {'excludes' if significant else 'includes'} zero."
    )
    note(
        f"The bootstrap resamples both sectors and USD together in circular blocks of {cfg.BLOCK_MONTHS} consecutive calendar months, "
        f"including missing months. Each of {cfg.BOOTSTRAP_DRAWS:,} draws uses {len(sample)} calendar rows and pairwise deletion "
        f"(seed {cfg.RANDOM_SEED}). The percentile interval is exploratory because the lag was selected on overlapping data and held fixed."
    )


def extreme_months(panel: pd.DataFrame) -> pd.DataFrame:
    """Standardize each predictor on its own available full-period observations."""
    changes = panel[[cfg.USD, cfg.BRENT]]
    scores = (changes - changes.mean()) / changes.std()
    flagged = scores.abs() > cfg.Z_LIMIT
    report = changes.rename(columns=cfg.SERIES_LABELS).copy()
    for column, label in ((cfg.USD, "USD"), (cfg.BRENT, "Brent")):
        report[f"{label} z"] = scores[column]
        report[f"{label} flagged"] = flagged[column]
    return report.loc[flagged.any(axis=1)]


def question_six(panel: pd.DataFrame, baseline: pd.DataFrame) -> None:
    """Remove the union of flagged dates and repeat the full pairwise analysis."""
    flagged = extreme_months(panel)
    reduced = panel.drop(index=flagged.index)
    note(
        f"Flag |z| > {cfg.Z_LIMIT} using each series’ full-period mean and sample standard deviation "
        f"(USD/KZT n = {panel[cfg.USD].count()}, Brent n = {panel[cfg.BRENT].count()}). "
        f"Removing the {len(flagged)} flagged months from every pair leaves {len(reduced)} calendar months before pairwise deletion."
    )
    display(flagged.round(cfg.DISPLAY_DECIMALS))
    filtered = show_correlations(reduced, "q6")
    comparison = baseline.add_suffix(" full").join(filtered.add_suffix(" filtered"))
    comparison["change in r"] = comparison["r filtered"] - comparison["r full"]
    comparison = comparison.rename(index=cfg.SERIES_LABELS)
    note(
        "**Sensitivity to flagged months**. The last column is the filtered coefficient minus the full coefficient. "
        "The two p-values test each correlation against zero and do not test the change between samples."
    )
    display(comparison.round(cfg.DISPLAY_DECIMALS))
    for method, rows in comparison.groupby(level="method"):
        key = rows["change in r"].abs().idxmax()
        row = rows.loc[key]
        note(
            f"The largest {method} shift is for **{key[1]} and {key[2]}**, "
            f"from {row['r full']:.3f} (n = {int(row['n full'])}) to {row['r filtered']:.3f} (n = {int(row['n filtered'])})."
        )


def main() -> None:
    """Run the six notebook questions in order and regenerate their figures."""
    panel, groups = load_data()
    question_one(groups)
    question_two(panel)
    baseline = question_three(panel)
    lag = question_four(panel)
    question_five(panel, lag)
    question_six(panel, baseline)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
