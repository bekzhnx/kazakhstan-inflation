"""Project paths, source definitions and analysis settings."""

from datetime import date, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
NBK_RAW_DIR = RAW_DIR / "nbk"
NBK_URL = "https://nationalbank.kz/rss/get_rates.cfm?fdate={date}"
NBK_DATE_FORMAT = "%d.%m.%Y"
FIRST_MONDAY = date(2018, 1, 1)
ONE_WEEK = timedelta(weeks=1)
REQUEST_DELAY_SECONDS = 0.5
TIMEOUT_SECONDS = 30
MAX_RETRIES = 3

STAT_DIR = RAW_DIR / "stat"
GROUPS_FILE = STAT_DIR / "13 groups.xlsx"
COMPONENTS_FILE = STAT_DIR / "CPI and its components.xlsx"
BRENT_DIR = RAW_DIR / "brent"
CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
PANEL_FILE = CLEAN_DIR / "monthly_panel.csv"
CATEGORY_FILE = CLEAN_DIR / "cpi_by_category.csv"
DATA_LOG = PROJECT_ROOT / "docs" / "data_log.md"

START_MONTH = "2018-01"
END_MONTH = "2026-11"
EXPECTED_MONTHS = 107
COMPONENT_START = "2022-01"
PANEL_COMPONENTS = [
    "cpi_yoy_pct",
    "food_mom_pct",
    "non_food_mom_pct",
    "services_mom_pct",
]
GROUP_CHANGE_YEAR = 2026
MISSING_FX_MONTH = "2023-08"
PERCENT_BASE = 100
CPI_DECIMALS = 1
OVERALL = "All goods and services"
OLD_CATEGORY = "Miscellaneous goods and services"
NEW_CATEGORIES = (
    "Insurance and financial services",
    "Personal care, social protection and other goods and services",
)
GROUP_BLOCK = "of previous month"
GROUP_END = "of December of previous year"
COMPONENT_SHEET = "CPI"
HEADER_ROWS = (3, 4, 5)
COMPARISONS = {
    "To the previous month": "mom",
    "To the corresponding month of the previous year": "yoy",
}
COMPONENTS = {
    "goods and services": "cpi",
    "food": "food",
    "non-food": "non_food",
    "paid services": "services",
}
CURRENCIES = ("USD", "EUR", "RUB", "CNY")
FX_REVIEW_PCT = 20
BRENT_DATE = "observation_date"
BRENT_SERIES = "DCOILBRENTEU"
BRENT_SOURCE = "https://fred.stlouisfed.org/series/DCOILBRENTEU"

# Analysis settings
FIGURE_DIR = PROJECT_ROOT / "reports" / "figures"
FULL_YEAR_START = 2018
FULL_YEAR_END = 2025
MONTHS_PER_YEAR = 12
PERIODS = {
    "Full period": (START_MONTH, END_MONTH),
    "2018–2021": (START_MONTH, "2021-12"),
    "2022": ("2022-01", "2022-12"),
    "2023–Nov 2026": ("2023-01", END_MONTH),
}
CPI = "cpi_mom_pct"
USD = "usd_kzt_mom_pct"
BRENT = "brent_mom_pct"
NON_FOOD = "non_food_mom_pct"
SERVICES = "services_mom_pct"
SERIES_LABELS = {CPI: "CPI", USD: "USD/KZT", BRENT: "Brent"}
PAIRS = ((USD, CPI), (BRENT, CPI), (USD, BRENT))
LAGS = range(7)
CONFIDENCE = 0.95
Z_LIMIT = 3
RANDOM_SEED = 42
BOOTSTRAP_DRAWS = 10_000
BLOCK_MONTHS = 4
DISPLAY_DECIMALS = 4
FIGURE_DPI = 160
DISPLAY_DPI = 90
GROWTH_DECIMALS = 2
BAR_MARGIN = 0.12
BAR_SIZE = (10, 6)
SCATTER_SIZE = (7, 4)
LAG_SIZE = (10, 4)
LABEL_WIDTH = 38
TEAL = "#086D70"
BLUE = "#365E96"
ORANGE = "#B94D20"
GRID = "#DCE4E8"
POINT_ALPHA = 0.65
BAR_PADDING = 5
ERROR_CAP = 4

# One-month-ahead CPI forecasts
TRAIN_END = "2023-12"
TEST_START = "2024-01"
FORECAST_LAGS = {CPI: (1,), USD: (1, 2), BRENT: (1, 2)}
HAC_LAGS = 3
BASELINE = "Previous CPI"
AR_ONLY = "AR(1) only"
CPI_LAG_ONE = f"{SERIES_LABELS[CPI]} lag 1"
FULL_MODEL = "Full OLS"
TRAIN_EXCLUSIONS = {
    FULL_MODEL: (),
    "Omit 2022": (("2022-01", "2022-12"),),
    "Omit five shock months": (("2020-03", "2020-05"), ("2022-03", "2022-04")),
}
MODEL_REPORT = PROJECT_ROOT / "reports" / "model_results.txt"
RESIDUAL_FIGURE = FIGURE_DIR / "model_residuals.png"
FORECAST_FIGURE = FIGURE_DIR / "model_forecasts.png"
MODEL_FIGURE_SIZE = (10, 4.5)
COEFFICIENT_DECIMALS = 5

# Manual source files and Tableau exports
ANNUAL_FILE = (
    STAT_DIR / "Price index for the main groups of consumer goods and services .xlsx"
)
MANUAL_FILES = (
    GROUPS_FILE,
    COMPONENTS_FILE,
    ANNUAL_FILE,
    BRENT_DIR / f"{BRENT_SERIES}.csv",
)
TABLEAU_DIR = CLEAN_DIR / "tableau"
TABLEAU_PANEL = TABLEAU_DIR / "panel.csv"
TABLEAU_CATEGORIES = TABLEAU_DIR / "categories.csv"
TABLEAU_FORECASTS = TABLEAU_DIR / "forecasts.csv"
ISO_DATE = "%Y-%m-%d"
TABLEAU_PERIODS = {
    "2018-2021": PERIODS["2018–2021"],
    "2022": PERIODS["2022"],
    "2023-2026": PERIODS["2023–Nov 2026"],
}
FORECAST_NAMES = {BASELINE: "baseline", FULL_MODEL: "full_ols", AR_ONLY: "ar1_only"}
