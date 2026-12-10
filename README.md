# Forecasting monthly inflation in Kazakhstan

**Question** — Do past changes in USD/KZT and Brent crude improve a one-month-ahead forecast of Kazakhstan’s consumer price index (CPI) once we know last month’s inflation?

**Audience** — Almaty students and young families planning a household budget, who want to know whether a weaker tenge or an oil price move should change how they expect prices to behave.

The analysis covers January 2018 through November 2026. Monthly inflation is the percentage change in CPI from the previous month. Forecast errors are measured in percentage points.

## Five key findings

1. Last month's inflation is the only consistent predictor: AR(1)-only cuts test MAE from 0.1886 (previous-month baseline) to 0.1802 over 35 test months.
2. Adding USD/KZT and Brent lags (Full OLS, MAE 0.1797) gives no meaningful gain over AR(1)-only; a one-standard-deviation move in USD/KZT shifts predicted inflation by about 0.03 percentage points, versus about 0.35 for last month's inflation.
3. The USD/KZT-CPI correlation is not robust: it changes from +0.149 to -0.196 once six shock months (2020, 2022, 2026) are removed, and no lag from 0 to 6 months has a confidence interval excluding zero.
4. Non-food goods look more exchange-rate-sensitive than paid services (r = 0.33 vs 0.06, 2022-2026), but the 95% bootstrap interval for the difference [-0.184, 0.495] includes zero, so this is suggestive, not significant.
5. From 2018 to 2025, alcohol and tobacco (+154.7%), food (+127.4%) and health (+123.3%) rose the most.

Data checks: the two CPI sources agree on overall monthly inflation in all 59 overlapping months after rounding; see docs/data_log.md.

## Data sources

| Name | URL | License or terms | Access date |
| --- | --- | --- | --- |
| Bureau of National Statistics (stat.gov.kz), CPI tables | [Price statistics tables](https://stat.gov.kz/en/industries/economy/prices/dynamic-tables/) | Free reuse for any purpose, including modification and combination, with a reference to the source. [Bureau reuse terms](https://stat.gov.kz/en/description/) | 10.12.2026 |
| National Bank of Kazakhstan, official exchange rates | https://nationalbank.kz/en/exchangerates/ezhednevnye-oficialnye-rynochnye-kursy-valyut (example XML: https://nationalbank.kz/rss/get_rates.cfm?fdate=01.01.2018) | Data License page: free use, including copying, publishing, modification and combination with other data, with reference to the source (https://nationalbank.kz/en/page/data-usage-terms) | Data downloaded 10.12.2026, terms checked 11.12.2026 |
| FRED, Brent (DCOILBRENTEU), series from U.S. Energy Information Administration | [Brent Europe on FRED](https://fred.stlouisfed.org/series/DCOILBRENTEU) | Series tag “Public Domain: Citation Requested”. The page also displays a graph copyright notice directing readers to the series notes before sharing. Suggested citation: U.S. Energy Information Administration, Crude Oil Prices: Brent - Europe [DCOILBRENTEU], retrieved from FRED, Federal Reserve Bank of St. Louis; https://fred.stlouisfed.org/series/DCOILBRENTEU, accessed 10.12.2026. | 10.12.2026 |

Other reuse conditions are not stated on the site pages checked.

## Manual downloads

Keep the original files unchanged. Use the filenames below, including the space before `.xlsx` in the annual workbook.

1. Open the Bureau’s price statistics tables linked above. Download the Excel versions of the following three tables and save them under `data/raw/stat/`.

   | Table | Local filename |
   | --- | --- |
   | CPI for main 13 groups | `13 groups.xlsx` |
   | CPI and its components for 2022–2026 | `CPI and its components.xlsx` |
   | Price index for the main groups of consumer goods and services | `Price index for the main groups of consumer goods and services .xlsx` |

   The annual workbook is a reference for cross-checking annual values. The monthly pipeline reads the first two workbooks.

2. Open the FRED series above. Select daily observations from January 1, 2018 through December 8, 2026 and download the CSV in the original units of US dollars per barrel. Save it as `data/raw/brent/DCOILBRENTEU.csv`. Keep the original `observation_date` and `DCOILBRENTEU` headers and blank prices.
3. The runner fetches Monday exchange rates automatically. If the XML files are already in `data/raw/nbk/`, it skips them.

## Run the project

From the project root, run

```sh
pip install -r requirements.txt
python run_all.py
```

The runner checks the manual filenames, downloads missing Monday files, cleans the inputs, runs the six analysis questions, fits the models and exports the Tableau tables. It stops on errors. Each successful run replaces the cleaning log, model report and generated tables and figures. The notebook can be opened separately to view the analysis interactively.

## Repository structure

| Path | Contents |
| --- | --- |
| `run_all.py`, `requirements.txt` | Pipeline entry point and Python dependencies |
| `src/config.py`, `src/download.py` | Shared settings and cached NBK downloads |
| `src/clean.py`, `src/analyze.py` | Source checks, monthly aggregation, statistics and charts |
| `src/model.py`, `src/export_tableau.py` | Forecast comparisons and Tableau exports |
| `notebooks/02_analysis.ipynb` | Analysis questions and displayed results |
| `data/raw/` | Original files in `stat/`, `brent/` and `nbk/` |
| `data/clean/` | Monthly panel and long category data |
| `data/clean/tableau/` | Three UTF-8 CSV files for Tableau |
| `docs/data_log.md` | Cleaning decisions and monthly coverage |
| `reports/model_results.txt`, `reports/figures/` | Forecast results and saved charts |

## Tableau fields

Use the first-of-month dates to relate the tables. CSV dates use `YYYY-MM-DD`, decimals use a point and empty fields represent missing values.

- **panel.csv** retains the monthly panel, including `usd_kzt` in tenge per US dollar. It adds `date`, `period` and `shock_month`. The flag follows the analysis rule for an absolute USD/KZT or Brent monthly change z-score above three. It is descriptive and is never a forecast input.
- **categories.csv** contains `date`, `category`, `mom_pct` and `price_index`. January 2018 equals 100, so compounding begins with February’s change. The two categories introduced in 2026 have monthly changes but no January 2018 base. Their indices stay blank. The discontinued category stays missing in 2026.
- **forecasts.csv** uses `month` as its date and gives `actual`, `baseline`, `full_ols` and `ar1_only` in monthly percent. Each row represents the month being forecast.

## Limitations

- The models have 66 complete training months from January 2018 through December 2023. The single test window runs from January 2024 through November 2026. A small difference in errors may not persist.
- Forecasts use earlier observations and fixed coefficients. Historical publication dates and revisions are unavailable, so the exercise assumes last month’s inputs were known.
- CPI components begin in 2022. August 2023 has no Monday exchange rates. USD/KZT changes are therefore missing in August and September 2023. Brent averages use available days without filling gaps.
- The 2022 shock may mark a change in the relationships. Regulated prices such as utility tariffs can respond to policy decisions outside the model. The estimates do not establish causation.
- The lag and correlation analysis is exploratory: several lags were tested without correction for multiple comparisons.
