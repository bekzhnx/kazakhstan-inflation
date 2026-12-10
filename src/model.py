"""One-month-ahead CPI forecasts with fixed training samples."""

import logging
import math

import pandas as pd
import statsmodels.api as sm
from matplotlib.figure import Figure
from statsmodels.regression.linear_model import RegressionResultsWrapper
from statsmodels.stats.stattools import durbin_watson

if __package__:
    from . import config as cfg
else:
    import config as cfg

log = logging.getLogger(__name__)


def load_panel() -> pd.DataFrame:
    """Require consecutive months so shifting by one always means one month."""
    panel = pd.read_csv(cfg.PANEL_FILE, index_col="month")
    panel.index = pd.PeriodIndex(panel.index, freq="M")
    calendar = pd.period_range(cfg.START_MONTH, cfg.END_MONTH, freq="M")
    if not panel.index.equals(calendar):
        raise ValueError("Expected one row per month in calendar order.")
    return panel


def make_features(panel: pd.DataFrame) -> pd.DataFrame:
    """Build each predictor before removing any incomplete or excluded rows."""
    features = pd.DataFrame(index=panel.index)
    for column, lags in cfg.FORECAST_LAGS.items():
        for lag in lags:
            if lag < 1:
                raise ValueError("All forecast predictors must precede the target.")
            name = f"{cfg.SERIES_LABELS[column]} lag {lag}"
            features[name] = panel[column].shift(lag)
    return features


def split_sample(panel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Use complete training rows and require every scheduled test month."""
    data = make_features(panel)
    data[cfg.CPI] = panel[cfg.CPI]
    train = data.loc[cfg.START_MONTH : cfg.TRAIN_END]
    test = data.loc[cfg.TEST_START : cfg.END_MONTH]
    if train.index[-1] + 1 != test.index[0]:
        raise ValueError("Training must end immediately before testing.")
    if test.isna().any().any():
        raise ValueError("Incomplete test data. Cannot score the full test period.")
    return train.dropna(), test


def omit_targets(
    train: pd.DataFrame, ranges: tuple[tuple[str, str], ...]
) -> pd.DataFrame:
    """Omit selected target dates while keeping the original calendar lags."""
    sample = train
    for start, end in ranges:
        sample = sample.drop(sample.loc[start:end].index)
    return sample


def design_matrix(data: pd.DataFrame) -> pd.DataFrame:
    """Keep only lagged predictors and add an intercept."""
    return sm.add_constant(data.drop(columns=cfg.CPI), has_constant="add")


def fit_model(train: pd.DataFrame) -> RegressionResultsWrapper:
    """Fit OLS with Bartlett Newey-West errors and a small-sample correction."""
    model = sm.OLS(train[cfg.CPI], design_matrix(train), missing="raise")
    return model.fit(
        cov_type="HAC",
        cov_kwds={"maxlags": cfg.HAC_LAGS, "use_correction": True},
        use_t=True,
    )


def coefficient_table(model: RegressionResultsWrapper) -> pd.DataFrame:
    """Scale each slope by the sample SD of its own training predictor."""
    bounds = model.conf_int(alpha=1 - cfg.CONFIDENCE)
    bounds.columns = ["Lower", "Upper"]
    table = bounds.copy()
    table.insert(0, "NW error", model.bse)
    table.insert(0, "Estimate", model.params)
    predictors = pd.DataFrame(model.model.exog, columns=model.model.exog_names)
    table["Training SD"] = predictors.drop(columns="const").std()
    table["Effect (pp)"] = table["Estimate"] * table["Training SD"]
    return table


def forecast_errors(actual: pd.Series, predictions: pd.DataFrame) -> pd.DataFrame:
    """Compare all forecasts against exactly the same observed months."""
    if not actual.index.equals(predictions.index) or predictions.isna().any().any():
        raise ValueError("Forecasts must cover the same test months.")
    rows = []
    for name, forecast in predictions.items():
        error = actual - forecast
        rows.append(
            {
                "Model": name,
                "Test n": len(error),
                "MAE": error.abs().mean(),
                "RMSE": math.sqrt(error.pow(2).mean()),
            }
        )
    scores = pd.DataFrame(rows).set_index("Model")
    for metric in ("MAE", "RMSE"):
        scores[f"{metric} minus full"] = (
            scores[metric] - scores.loc[cfg.FULL_MODEL, metric]
        )
    return scores


def plot_residuals(residuals: pd.Series) -> None:
    """Show training errors with gaps where no model row was available."""
    calendar = pd.period_range(cfg.START_MONTH, cfg.TRAIN_END, freq="M")
    values = residuals.reindex(calendar)
    fig = Figure(figsize=cfg.MODEL_FIGURE_SIZE, layout="constrained")
    axis = fig.subplots()
    axis.axhline(0, color="black", linewidth=1)
    axis.plot(calendar.to_timestamp(), values, color=cfg.TEAL, marker=".")
    peak = residuals.abs().idxmax()
    axis.scatter(
        peak.to_timestamp(),
        residuals[peak],
        color=cfg.ORANGE,
        zorder=3,
        label=f"Largest absolute residual, {peak}",
    )
    axis.set_title(f"Full OLS training residuals  •  n = {len(residuals)}", loc="left")
    axis.set_ylabel("Actual minus fitted CPI change (percentage points)")
    axis.grid(axis="y", color=cfg.GRID)
    axis.legend(frameon=False, loc="upper left")
    fig.savefig(cfg.RESIDUAL_FIGURE, dpi=cfg.FIGURE_DPI)


def plot_forecasts(actual: pd.Series, predictions: pd.DataFrame) -> None:
    """Compare all three primary forecasts with the realized monthly CPI change."""
    fig = Figure(figsize=cfg.MODEL_FIGURE_SIZE, layout="constrained")
    axis = fig.subplots()
    dates = actual.index.to_timestamp()
    axis.plot(dates, actual, label="Actual CPI", color="black", marker=".")
    axis.plot(
        dates,
        predictions[cfg.BASELINE],
        label=cfg.BASELINE,
        color=cfg.ORANGE,
        linestyle="--",
    )
    axis.plot(dates, predictions[cfg.FULL_MODEL], label=cfg.FULL_MODEL, color=cfg.BLUE)
    axis.plot(
        dates,
        predictions[cfg.AR_ONLY],
        label=cfg.AR_ONLY,
        color=cfg.TEAL,
        linestyle=":",
        marker="x",
        markersize=4,
    )
    axis.set_title(
        f"One-month-ahead CPI forecasts  •  {actual.index[0]} to {actual.index[-1]}  •  n = {len(actual)}",
        loc="left",
    )
    axis.set_ylabel("Monthly CPI change (%)")
    axis.grid(axis="y", color=cfg.GRID)
    axis.legend(
        frameon=False,
        ncols=len(axis.lines),
        loc="upper center",
        bbox_to_anchor=(0.5, -0.12),
    )
    fig.savefig(cfg.FORECAST_FIGURE, dpi=cfg.FIGURE_DPI)


def describe_coefficients(table: pd.DataFrame) -> list[str]:
    """Translate each full-model estimate and interval into plain language."""
    lines = [
        "Each comparison holds the other predictors fixed. Lag 1 is last month and lag 2 is two months ago."
    ]
    for name, row in table.iterrows():
        estimate = row["Estimate"]
        if name == "const":
            meaning = f"When all lagged changes are zero, predicted monthly inflation is {estimate:.3f}%."
        else:
            direction = "higher" if estimate >= 0 else "lower"
            meaning = (
                f"{name} — a one percentage point larger change corresponds to "
                f"{abs(estimate):.5f} percentage points {direction} predicted inflation."
            )
        if row["Lower"] <= 0 <= row["Upper"]:
            meaning += " The interval includes zero, so the direction is uncertain."
        else:
            meaning += " The interval excludes zero."
        lines.append(meaning)
    lines.append(
        "A positive USD/KZT change means the tenge weakened. These estimates describe associations and cannot establish causes."
    )
    return lines


def sensitivity_report(
    models: dict[str, RegressionResultsWrapper], scores: pd.DataFrame
) -> list[str]:
    """Compare all refitted coefficients and identify changes of direction."""
    full = models[cfg.FULL_MODEL].params
    lines = [
        "SENSITIVITY TO TRAINING MONTHS",
        "Exclusions apply to target months. Later rows can still use those months as observed lags. No test months are excluded.",
    ]
    for name, ranges in cfg.TRAIN_EXCLUSIONS.items():
        if not ranges:
            continue
        model = models[name]
        dates = ", ".join(f"{start} through {end}" for start, end in ranges)
        table = coefficient_table(model)
        table.insert(0, "Full", full)
        table["Refit minus full"] = model.params - full
        changed = model.params.index[model.params * full < 0]
        lines.extend(
            [
                "",
                f"{name} ({dates}), training n = {int(model.nobs)}",
                table.round(cfg.COEFFICIENT_DECIMALS).to_string(na_rep="—"),
                f"The weight on last month's inflation moves from {full[cfg.CPI_LAG_ONE]:.3f} to {model.params[cfg.CPI_LAG_ONE]:.3f}. A larger weight means the forecast follows recent inflation more closely.",
                "Terms that changed sign — " + (", ".join(changed) or "none") + ".",
                "The intervals apply to the refit estimates. They do not test whether the two fits differ.",
                f"Compared with full OLS, test MAE changes by {scores.loc[name, 'MAE minus full']:+.4f} and RMSE by {scores.loc[name, 'RMSE minus full']:+.4f} percentage points.",
            ]
        )
    return lines


def compare_ar(scores: pd.DataFrame) -> list[str]:
    """Measure the test error change from adding the currency and oil lags."""
    lines = []
    for metric in ("MAE", "RMSE"):
        reference = scores.loc[cfg.AR_ONLY, metric]
        difference = scores.loc[cfg.FULL_MODEL, metric] - reference
        if difference == 0:
            lines.append(f"Full OLS and AR(1) only tie on {metric}.")
            continue
        direction = "lower" if difference < 0 else "higher"
        relative = f" ({abs(difference) / reference:.2%})" if reference else ""
        lines.append(
            f"Full OLS has {direction} {metric} than AR(1) only by "
            f"{abs(difference):.6f} percentage points{relative}."
        )
    return lines


def build_report(
    train: pd.DataFrame,
    actual: pd.Series,
    models: dict[str, RegressionResultsWrapper],
    scores: pd.DataFrame,
) -> str:
    """Summarize test performance, uncertainty, diagnostics and limitations."""
    full = models[cfg.FULL_MODEL]
    table = coefficient_table(full)
    calendar = pd.period_range(cfg.START_MONTH, cfg.TRAIN_END, freq="M")
    missing = ", ".join(calendar.difference(train.index).astype(str))
    residuals = full.resid
    peak = residuals.abs().idxmax()
    dw = durbin_watson(residuals)
    lines = [
        "ONE-MONTH-AHEAD INFLATION IN KAZAKHSTAN",
        f"Training window {cfg.START_MONTH} through {cfg.TRAIN_END}. Used {len(train)} of {len(calendar)} rows.",
        f"Unavailable lagged inputs excluded these target months — {missing}.",
        f"Test window {actual.index[0]} through {actual.index[-1]}. All forecasts use data through the preceding month.",
        "Coefficients stay fixed during testing. Each new forecast uses the latest observed changes, including earlier test months.",
        "The baseline repeats last month's observed inflation.",
        "AR(1) only estimates an intercept and a slope on last month's CPI change. It uses exactly the same training months as full OLS, so the comparison isolates adding the USD and Brent lags together.",
        "",
        "TEST ERRORS IN PERCENTAGE POINTS",
        scores.round(cfg.DISPLAY_DECIMALS).to_string(),
        "MAE is the average absolute miss. RMSE gives larger misses more weight. Smaller is better for both.",
        "A positive difference in the last two columns means the full OLS forecast had smaller errors.",
    ]
    for metric in ("MAE", "RMSE"):
        improvement = (
            1 - scores.loc[cfg.FULL_MODEL, metric] / scores.loc[cfg.BASELINE, metric]
        )
        lines.append(
            f"Full OLS reduces {metric} by {improvement:.1%} relative to the baseline. Lowest {metric} on this test period belongs to {scores[metric].idxmin()}."
        )
    lines.extend(
        [
            *compare_ar(scores),
            "",
            "READING THE COEFFICIENT TABLES",
            "Effect (pp) is the coefficient times the predictor's sample standard deviation in that model's training rows.",
            "It gives the predicted change in monthly CPI inflation, in percentage points, for a one-standard-deviation increase with other predictors fixed.",
            "The intercept has no varying predictor. Its SD and effect are left blank. The confidence intervals refer to the original coefficients.",
            "",
            f"AR(1) ONLY COEFFICIENTS AND {cfg.CONFIDENCE:.0%} INTERVALS (n = {int(models[cfg.AR_ONLY].nobs)})",
            coefficient_table(models[cfg.AR_ONLY])
            .round(cfg.COEFFICIENT_DECIMALS)
            .to_string(na_rep="—"),
            "",
            f"FULL OLS COEFFICIENTS AND {cfg.CONFIDENCE:.0%} INTERVALS",
            f"Newey-West standard errors use Bartlett weights through {cfg.HAC_LAGS} lags, a small-sample correction and t critical values.",
            "This allows uneven error variance and short-run dependence. It changes the uncertainty estimates, leaving the fitted coefficients unchanged.",
            table.round(cfg.COEFFICIENT_DECIMALS).to_string(na_rep="—"),
            *describe_coefficients(table),
            "",
            "TRAINING DIAGNOSTICS",
            f"Durbin-Watson = {dw:.3f} (n = {len(residuals)}). A value near two suggests little first-order residual correlation.",
            "Treat this as descriptive because the model includes lagged CPI. Both Durbin-Watson and Newey-West use consecutive retained rows, which can span calendar gaps.",
            f"The largest absolute training residual was {peak} ({residuals[peak]:+.3f} percentage points). Positive residuals mean inflation exceeded the fitted value.",
            f"See {cfg.RESIDUAL_FIGURE.name} for training residuals and {cfg.FORECAST_FIGURE.name} for actual and forecast test inflation.",
            "",
            *sensitivity_report(models, scores),
            "",
            "LIMITS",
            "The small training sample and single test window make the size of any forecast advantage uncertain.",
            "The AR(1) comparison measures the combined forecast contribution of USD and Brent in this test window. It cannot separate their individual contributions.",
            "The 2022 inflation shock may mark a break in the relationship. Omitting dates checks sensitivity but cannot establish a permanent break.",
            "Regulated prices, including utility tariffs, can change through policy decisions that these predictors miss.",
            "The exercise assumes last month's figures were available when forecasting. The cleaned data do not track publication dates or historical revisions.",
        ]
    )
    return "\n".join(lines)


def fit_forecasts(
    train: pd.DataFrame, test: pd.DataFrame
) -> tuple[dict[str, RegressionResultsWrapper], pd.DataFrame]:
    """Use the same fitted forecasts for the report and the Tableau export."""
    predictions = pd.DataFrame(index=test.index)
    predictions[cfg.BASELINE] = test[cfg.CPI_LAG_ONE]
    ar_columns = [cfg.CPI, cfg.CPI_LAG_ONE]
    ar_model = fit_model(train[ar_columns])
    models = {cfg.AR_ONLY: ar_model}
    predictions[cfg.AR_ONLY] = ar_model.predict(design_matrix(test[ar_columns]))
    for name, exclusions in cfg.TRAIN_EXCLUSIONS.items():
        sample = omit_targets(train, exclusions)
        model = fit_model(sample)
        models[name] = model
        predictions[name] = model.predict(design_matrix(test))
    return models, predictions


def main() -> pd.DataFrame:
    """Score the forecasts and return the test data for export."""
    train, test = split_sample(load_panel())
    models, predictions = fit_forecasts(train, test)
    actual = test[cfg.CPI]
    scores = forecast_errors(actual, predictions)
    cfg.FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    plot_residuals(models[cfg.FULL_MODEL].resid)
    plot_forecasts(actual, predictions)
    report = build_report(train, actual, models, scores)
    cfg.MODEL_REPORT.write_text(report + "\n", encoding="utf-8")
    log.info("%s", report)
    return predictions.assign(actual=actual)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
