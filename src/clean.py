"""Audit the raw sources and build the two monthly CSV files."""

import calendar
import logging
import math
import xml.etree.ElementTree as et
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

if __package__:
    from . import config as cfg
else:
    import config as cfg

log = logging.getLogger(__name__)
months = pd.period_range(cfg.START_MONTH, cfg.END_MONTH, freq="M", name="month")
month_numbers = {
    name: number for number, name in enumerate(calendar.month_name) if name
}


def start_log() -> None:
    """Replace the previous report with a reproducible cleaning log."""
    cfg.DATA_LOG.parent.mkdir(parents=True, exist_ok=True)
    for handler in log.handlers.copy():
        log.removeHandler(handler)
        handler.close()
    log.setLevel(logging.INFO)
    log.propagate = False
    log.addHandler(logging.FileHandler(cfg.DATA_LOG, mode="w", encoding="utf-8"))
    log.addHandler(logging.StreamHandler())
    log.info("# Data cleaning log\n")
    log.info(
        "- Window %s through %s. Exclude incomplete later months. Raw files remain unchanged.",
        months[0],
        months[-1],
    )


def read_monday(path: Path, quantities: Counter) -> dict[str, float]:
    """Check one XML response and convert requested quotes to KZT per unit."""
    if not path.stat().st_size:
        raise ValueError("empty file")
    root = et.parse(path).getroot()
    if root.tag != "rates":
        raise ValueError(f"unexpected root {root.tag}")
    day = datetime.strptime(root.findtext("date", ""), cfg.NBK_DATE_FORMAT).date()
    if day.isoformat() != path.stem or day.weekday() != calendar.MONDAY:
        raise ValueError("wrong date or weekday")
    rates = {}
    for item in root.findall("item"):
        code = item.findtext("title")
        if code not in cfg.CURRENCIES:
            continue
        if code in rates:
            raise ValueError(f"duplicate {code}")
        quant = int(item.findtext("quant", ""))
        price = float(item.findtext("description", ""))
        if quant <= 0 or not math.isfinite(price) or price <= 0:
            raise ValueError(f"invalid price or quantity for {code}")
        quantities[quant] += 1
        rates[code] = price / quant
    missing = sorted(set(cfg.CURRENCIES) - rates.keys())
    if missing:
        log.warning(
            "- NBK %s missing %s. %s Leave unavailable quotes blank.",
            day,
            missing,
            root.findtext("info", ""),
        )
    return rates


def audit_quotes(weekly: pd.DataFrame) -> None:
    """Flag repeats and unusually large weekly moves without deleting observations."""
    complete = weekly.dropna()
    repeated = complete.duplicated().sum()
    log.info(
        "- NBK found %d repeated complete four-rate sets. Retain distinct Mondays even when holiday quotes repeat. Monday files alone cannot establish holiday causes.",
        repeated,
    )
    for code, rates in weekly.items():
        unchanged = rates.index[rates.eq(rates.shift())]
        moves = rates.pct_change(fill_method=None) * cfg.PERCENT_BASE
        unusual = moves[moves.abs() > cfg.FX_REVIEW_PCT]
        log.info(
            "- %s range %.2f to %.2f KZT. %d unchanged consecutive Mondays. %d moves above %d%% in magnitude retained for review.",
            code,
            rates.min(),
            rates.max(),
            len(unchanged),
            len(unusual),
            cfg.FX_REVIEW_PCT,
        )
        if len(unchanged):
            log.info(
                "- %s matched the previous Monday on %s.",
                code,
                ", ".join(unchanged.strftime("%Y-%m-%d")),
            )
        for day, move in unusual.items():
            log.info(
                "- %s %s moved %+.2f%%. Positive finite quotes retained.",
                code,
                day.date(),
                move,
            )


def read_nbk() -> pd.DataFrame:
    """Check every raw file, including dates outside the analysis window."""
    log.info("\n### NBK\n")
    records = {}
    quantities = Counter()
    errors = 0
    for path in sorted(cfg.NBK_RAW_DIR.glob("*.xml")):
        try:
            records[pd.Timestamp(path.stem)] = read_monday(path, quantities)
        except (et.ParseError, ValueError, OSError) as error:
            errors += 1
            log.error("- Invalid NBK file %s. %s", path.name, error)
    log.info(
        "- Checked %d files. %d empty, malformed, wrong-date, error-page or invalid quote files. Divided each requested price by quant. Counts by quant %s.",
        len(records) + errors,
        errors,
        dict(quantities),
    )
    if errors:
        raise ValueError("Resolve invalid NBK files listed in the log")
    weekly = pd.DataFrame(
        list(records.values()),
        index=pd.DatetimeIndex(records.keys()),
        columns=list(cfg.CURRENCIES),
    ).sort_index()
    audit_quotes(weekly)
    return weekly


def clean_nbk() -> pd.DataFrame:
    """Average available Monday rates and preserve gaps in monthly changes."""
    weekly = read_nbk()
    expected = pd.date_range(months[0].start_time, months[-1].end_time, freq="W-MON")
    absent = expected.difference(weekly.index)
    log.info(
        "- Excluded %d out-of-window Mondays. %d scheduled files absent %s.",
        len(weekly.index.difference(expected)),
        len(absent),
        list(absent),
    )
    weekly = weekly.reindex(expected)
    grouped = weekly.groupby(weekly.index.to_period("M"))
    for month, block in grouped:
        if block.isna().any().any():
            log.info(
                "- %s has %d scheduled Mondays. Available counts %s. Average available quotes only.",
                month,
                len(block),
                block.count().to_dict(),
            )
    result = grouped.mean().reindex(months)
    result.columns = [f"{code.lower()}_kzt" for code in cfg.CURRENCIES]
    result["usd_kzt_mom_pct"] = (
        result["usd_kzt"].pct_change(fill_method=None) * cfg.PERCENT_BASE
    )
    log.info(
        "- Averaged %d scheduled Mondays into %d months. Positive USD change means a weaker tenge. No filling or changes across gaps.",
        len(weekly),
        len(result),
    )
    return result


def read_brent() -> pd.Series:
    """Check the raw date and price fields before restricting the window."""
    log.info("\n### Brent\n")
    files = sorted(cfg.BRENT_DIR.glob("*.csv"))
    frames = []
    for path in files:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
        log.info(
            "- %s contains %d rows. %s is daily USD per barrel according to [FRED](%s).",
            path.name,
            len(frame),
            cfg.BRENT_SERIES,
            cfg.BRENT_SOURCE,
        )
        frames.append(frame)
    raw = pd.concat(frames, ignore_index=True)
    dates = pd.to_datetime(raw[cfg.BRENT_DATE], format="%Y-%m-%d", errors="coerce")
    strings = raw[cfg.BRENT_SERIES].str.strip()
    prices = pd.to_numeric(strings, errors="coerce")
    bad = prices.isna() & strings.ne("")
    duplicates = dates.duplicated().sum()
    invalid = prices.notna() & ~prices.map(math.isfinite)
    log.info(
        "- %s through %s. %d invalid dates, %d duplicate dates, %d duplicate rows, %d blanks, %d nonnumeric entries, %d infinite values. Observed range %.2f to %.2f.",
        dates.min().date(),
        dates.max().date(),
        dates.isna().sum(),
        duplicates,
        raw.duplicated().sum(),
        strings.eq("").sum(),
        bad.sum(),
        invalid.sum(),
        prices.min(),
        prices.max(),
    )
    if dates.isna().any() or duplicates or bad.any() or invalid.any():
        raise ValueError("Resolve invalid or duplicate Brent observations")
    prices.index = pd.DatetimeIndex(dates)
    return prices


def clean_brent() -> pd.DataFrame:
    """Average available prices and count missing weekdays separately from weekends."""
    prices = read_brent()
    days = pd.date_range(months[0].start_time, months[-1].end_time)
    daily = prices.reindex(days)
    log.info(
        "- Excluded %d out-of-window rows. Missing weekdays include possible holidays and absent dates. Weekend gaps are counted separately. No forward filling.",
        len(prices.index.difference(days)),
    )
    weekdays = days[days.dayofweek < calendar.SATURDAY]
    log.info(
        "- Across the window %d weekdays lack prices, including %d dates absent from the CSV.",
        daily.loc[weekdays].isna().sum(),
        len(weekdays.difference(prices.index)),
    )
    grouped = daily.groupby(days.to_period("M"))
    for month, block in grouped:
        missing = block.index[block.isna()]
        weekdays = missing[missing.dayofweek < calendar.SATURDAY]
        absent = weekdays.difference(prices.index)
        log.info(
            "- Brent %s averaged %d prices. Missing %d calendar days, including %d weekends and %d weekdays (%d absent rows). Missing weekdays %s.",
            month,
            block.count(),
            len(missing),
            len(missing) - len(weekdays),
            len(weekdays),
            len(absent),
            ", ".join(weekdays.strftime("%d")) or "none",
        )
    result = grouped.mean().to_frame("brent_usd_bbl")
    result["brent_mom_pct"] = (
        result["brent_usd_bbl"].pct_change(fill_method=None) * cfg.PERCENT_BASE
    )
    log.info(
        "- Used %d available prices for %d means and consecutive monthly percentage changes.",
        daily.count(),
        len(result),
    )
    return result


def group_year(sheet: Worksheet, year: int) -> list[dict]:
    """Read only the block between the two named comparison headings."""
    columns = {}
    rows = []
    inside = False
    trimmed = converted = excluded = rounded = 0
    for row in sheet.values:
        label = row[0]
        if "January" in row:
            columns = {
                i: month_numbers[name]
                for i, name in enumerate(row)
                if name in month_numbers
            }
        if label == cfg.GROUP_END:
            break
        if label == cfg.GROUP_BLOCK:
            inside = True
            continue
        if not inside or not label:
            continue
        category = label.strip()
        for column, number in columns.items():
            month = pd.Period(year=year, month=number, freq="M")
            if month not in months:
                excluded += 1
                continue
            value = float(row[column])
            trimmed += category != label
            if year >= cfg.GROUP_CHANGE_YEAR:
                value -= cfg.PERCENT_BASE
                converted += 1
            clean = round(value, cfg.CPI_DECIMALS)
            rounded += clean != value
            rows.append({"month": month, "category": category, "mom_pct": clean})
    log.info(
        "- %s selected %d previous-month observations only. Excluded %d outside window. Trimmed %d labels, subtracted 100 from %d indices and changed %d values by rounding to one decimal.",
        sheet.title,
        len(rows),
        excluded,
        trimmed,
        converted,
        rounded,
    )
    return rows


def clean_categories() -> pd.DataFrame:
    """Keep each category under its own name across the classification change."""
    log.info("\n### Spending groups\n")
    book = load_workbook(cfg.GROUPS_FILE, data_only=True)
    rows = []
    for year in months.year.unique():
        rows.extend(group_year(book[f"monthly {year}"], int(year)))
    book.close()
    groups = pd.DataFrame(rows)
    log.info(
        "- Excel stored numeric cells despite decimal-comma display. Earlier sheets report changes directly. The final sheet uses indices despite its heading. Ignored other comparison blocks."
    )
    later = months[months.year >= cfg.GROUP_CHANGE_YEAR]
    missing = pd.DataFrame(
        {"month": later, "category": cfg.OLD_CATEGORY, "mom_pct": float("nan")}
    )
    groups = pd.concat([groups, missing], ignore_index=True)
    old = groups["category"].eq(cfg.OLD_CATEGORY)
    new = groups["category"].isin(cfg.NEW_CATEGORIES)
    after = groups["month"].dt.year >= cfg.GROUP_CHANGE_YEAR
    assert not groups.duplicated(["month", "category"]).any()
    assert groups["mom_pct"].isna().equals(old & after)
    assert not (new & ~after).any()
    assert groups.loc[new].groupby("category").size().to_dict() == dict.fromkeys(
        cfg.NEW_CATEGORIES, len(later)
    )
    original = set(groups.loc[~after, "category"])
    assert cfg.OLD_CATEGORY in original
    for month, block in groups.groupby("month"):
        expected = original.copy()
        if month.year >= cfg.GROUP_CHANGE_YEAR:
            expected.update(cfg.NEW_CATEGORIES)
        assert set(block["category"]) == expected, month
    log.info(
        "- Added %d explicit missing rows for the discontinued miscellaneous category. Kept %d observations for %s separate, with no invented earlier observations.",
        len(missing),
        new.sum(),
        cfg.NEW_CATEGORIES,
    )
    return groups.sort_values(["month", "category"]).reset_index(drop=True)


def component_columns(sheet: Worksheet) -> dict[int, str]:
    """Expand merged header labels in memory and select comparison and component."""
    labels = {}
    for area in sheet.merged_cells.ranges:
        if area.min_row not in cfg.HEADER_ROWS:
            continue
        value = sheet.cell(area.min_row, area.min_col).value
        for cell in area.cells:
            labels[cell] = value
    columns = {}
    for col in range(1, sheet.max_column + 1):
        header = []
        for row in cfg.HEADER_ROWS:
            header.append(labels.get((row, col), sheet.cell(row, col).value))
        comparison, parent, child = header
        component = child or parent
        if comparison in cfg.COMPARISONS and component in cfg.COMPONENTS:
            columns[col] = (
                f"{cfg.COMPONENTS[component]}_{cfg.COMPARISONS[comparison]}_pct"
            )
    assert len(set(columns.values())) == len(cfg.COMPONENTS) * len(cfg.COMPARISONS)
    return columns


def clean_components() -> pd.DataFrame:
    """Return all four monthly and all four year-on-year component series."""
    log.info("\n### CPI components\n")
    book = load_workbook(cfg.COMPONENTS_FILE, data_only=True)
    sheet = book[cfg.COMPONENT_SHEET]
    columns = component_columns(sheet)
    records = []
    year = None
    excluded = rounded = 0
    for row in sheet.iter_rows(min_row=max(cfg.HEADER_ROWS) + 1, values_only=True):
        label = row[0]
        if isinstance(label, int):
            year = label
            continue
        if label not in month_numbers:
            continue
        month = pd.Period(year=year, month=month_numbers[label], freq="M")
        if month not in months:
            excluded += 1
            continue
        record = {"month": month}
        for col, name in columns.items():
            change = float(row[col - 1]) - cfg.PERCENT_BASE
            record[name] = round(change, cfg.CPI_DECIMALS)
            rounded += record[name] != change
        records.append(record)
    book.close()
    result = pd.DataFrame(records).set_index("month").sort_index()
    assert result.index.equals(months[months >= pd.Period(cfg.COMPONENT_START)])
    assert result.notna().all().all()
    log.info(
        "- Reconstructed merged headers and year labels. Kept %d monthly and annual-change columns for %d months. Excluded %d out-of-window month rows and ignored December-base and cumulative blocks.",
        len(columns),
        len(result),
        excluded,
    )
    log.info(
        "- Subtracted 100 from %d indices and rounded to one decimal (%d stored values changed by rounding). All four year-on-year series remain available from clean_components().",
        result.size,
        rounded,
    )
    return result


def combine_cpi(groups: pd.DataFrame, components: pd.DataFrame) -> pd.DataFrame:
    """Check both headline series on every overlapping month before joining."""
    headline = groups.loc[groups["category"] == cfg.OVERALL].set_index("month")[
        "mom_pct"
    ]
    assert headline.index.equals(months)
    other = components["cpi_mom_pct"]
    different = headline.loc[other.index].ne(other)
    log.info(
        "- Compared %d rounded overall monthly changes. %d mismatches %s.",
        len(other),
        different.sum(),
        list(other.index[different].astype(str)),
    )
    assert not different.any(), "Overall CPI mismatch. See data_log.md"
    panel = headline.to_frame("cpi_mom_pct")
    for name in cfg.PANEL_COMPONENTS:
        panel[name] = components[name]
    log.info(
        "- Used spending groups for headline monthly CPI. Left %d earlier months blank in the four component-workbook fields because coverage begins %s.",
        len(panel) - len(other),
        cfg.COMPONENT_START,
    )
    return panel


def validate_panel(panel: pd.DataFrame) -> None:
    """Require the complete calendar and exactly the documented missing cells."""
    assert panel.index.is_unique, "Duplicate months"
    assert len(panel) == cfg.EXPECTED_MONTHS and panel.index.equals(months)
    expected = pd.DataFrame(False, index=months, columns=panel.columns)
    early = months < pd.Period(cfg.COMPONENT_START)
    expected.loc[early, cfg.PANEL_COMPONENTS] = True
    gap = pd.Period(cfg.MISSING_FX_MONTH)
    rates = [f"{code.lower()}_kzt" for code in cfg.CURRENCIES]
    expected.loc[gap, rates] = True
    expected.loc[[months[0], gap, gap + 1], "usd_kzt_mom_pct"] = True
    expected.loc[months[0], "brent_mom_pct"] = True
    log.info(
        "- First month lacks a prior USD and Brent mean. %s lacks all four FX rates, so USD changes are unavailable in %s and %s.",
        gap,
        gap,
        gap + 1,
    )
    errors = panel.isna() != expected
    assert not errors.any().any(), (
        f"Unexpected missingness by month and column: {errors[errors.any(axis=1)]}"
    )
    for name, values in panel.items():
        assert values.dropna().map(math.isfinite).all(), name
    log.info(
        "- Verified %d unique consecutive months. All %d missing cells match the documented dates and columns. Missing counts %s.",
        len(panel),
        panel.isna().sum().sum(),
        panel.isna().sum().to_dict(),
    )


def main() -> None:
    """Run both audits, validate joins and write only the requested CSV files."""
    start_log()
    rates = clean_nbk()
    brent = clean_brent()
    groups = clean_categories()
    components = clean_components()
    panel = combine_cpi(groups, components).join(rates).join(brent)
    validate_panel(panel)
    cfg.CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    panel.to_csv(cfg.PANEL_FILE)
    groups.to_csv(cfg.CATEGORY_FILE, index=False)
    log.info(
        "- Wrote %d panel rows and %d category rows. Blank CSV fields denote missing values.",
        len(panel),
        len(groups),
    )


if __name__ == "__main__":
    main()
