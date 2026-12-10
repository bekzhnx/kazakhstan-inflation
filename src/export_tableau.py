"""Write the cleaned monthly data and test forecasts for Tableau."""

import logging
from pathlib import Path

import pandas as pd

if __package__:
    from . import analyze, model
    from . import config as cfg
else:
    import analyze
    import config as cfg
    import model

log = logging.getLogger(__name__)


def panel_table(panel: pd.DataFrame) -> pd.DataFrame:
    """Keep the original USD/KZT level and flag the same months as question six."""
    result = panel.copy()
    result["date"] = panel.index.to_timestamp()
    result["period"] = pd.Series(index=panel.index, dtype="string")
    for label, (start, end) in cfg.TABLEAU_PERIODS.items():
        result.loc[start:end, "period"] = label
    if result["period"].isna().any():
        raise ValueError("A panel month has no period label.")
    result["shock_month"] = panel.index.isin(analyze.extreme_months(panel).index)
    result.index = result.index.astype(str)
    return result.reset_index()


def category_table(groups: pd.DataFrame) -> pd.DataFrame:
    """Anchor each available series at 100 and compound from the following month."""
    changes = groups.pivot(index="month", columns="category", values="mom_pct")
    calendar = pd.period_range(cfg.START_MONTH, cfg.END_MONTH, freq="M", name="month")
    changes = changes.reindex(calendar)
    factors = 1 + changes / cfg.PERCENT_BASE
    # January's change is relative to December, which precedes the index base.
    base = calendar[0]
    factors.loc[base, changes.loc[base].notna()] = 1
    # A missing base or intervening change breaks the chain for that category.
    levels = cfg.PERCENT_BASE * factors.cumprod(skipna=False)
    long_levels = levels.reset_index().melt(
        id_vars="month", var_name="category", value_name="price_index"
    )
    result = groups.merge(
        long_levels, on=["month", "category"], how="left", validate="one_to_one"
    )
    result["date"] = result["month"].dt.to_timestamp()
    return result[["date", "category", "mom_pct", "price_index"]]


def forecast_table(forecasts: pd.DataFrame) -> pd.DataFrame:
    """Select the three primary forecasts and use month-start dates."""
    expected = pd.period_range(cfg.TEST_START, cfg.END_MONTH, freq="M")
    result = forecasts[["actual", *cfg.FORECAST_NAMES]].rename(
        columns=cfg.FORECAST_NAMES
    )
    if not result.index.equals(expected) or result.isna().any().any():
        raise ValueError("Expected complete forecasts for every test month.")
    result = result.copy()
    result.insert(0, "month", result.index.to_timestamp())
    return result


def write_table(table: pd.DataFrame, path: Path) -> None:
    """Write blank missing values, ISO dates and decimal points."""
    table.to_csv(
        path, index=False, encoding="utf-8", date_format=cfg.ISO_DATE, decimal="."
    )
    log.info("Wrote %d rows to %s", len(table), path.relative_to(cfg.PROJECT_ROOT))


def main(forecasts: pd.DataFrame | None = None) -> None:
    """Reuse pipeline forecasts or recreate them when running the export alone."""
    panel, groups = analyze.load_data()
    if forecasts is None:
        train, test = model.split_sample(panel)
        _, predictions = model.fit_forecasts(train, test)
        forecasts = predictions.assign(actual=test[cfg.CPI])
    cfg.TABLEAU_DIR.mkdir(parents=True, exist_ok=True)
    write_table(panel_table(panel), cfg.TABLEAU_PANEL)
    write_table(category_table(groups), cfg.TABLEAU_CATEGORIES)
    write_table(forecast_table(forecasts), cfg.TABLEAU_FORECASTS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
