# Customer Segmentation and RFM Analysis

This project cleans the Online Retail II workbook, calculates customer-level RFM metrics, assigns customer segments, and exports files for analysis in Power BI. It is designed as a small, reproducible data analyst portfolio project.

## Project files

```text
data/online_retail_II.xlsx       Source workbook (not tracked by Git)
sql/clean.sql                    SQL cleaning rules and removal counts
sql/rfm.sql                      RFM metrics, quintile scores, segments, summary
src/main.py                      Loads data, runs SQL, exports CSVs, validates output
output/                          Generated CSVs (not tracked by Git)
dashboard/power_bi_guide.md      Power BI model, DAX measures, and visual guide
requirements.txt                 Python dependencies
```

The source workbook and generated output files are excluded by `.gitignore`. Place the workbook at `data/online_retail_II.xlsx` before running the project.

## Run the project

From the project folder in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python src\main.py
```

The script reads both workbook sheets, applies the SQL rules, calculates and scores RFM, assigns segments, writes the CSVs to `output/`, and checks the exported data. It prints the number of rows removed at each cleaning stage.

## Cleaning rules

The rules run in order. Each removed row is counted against the first rule that removes it, so the counts below are sequential and do not overlap.

| Rule | Rows removed |
| --- | ---: |
| Missing customer ID | 243,007 |
| Cancelled invoice starting with `C` | 18,744 |
| Quantity at or below zero, missing, or invalid | 0 |
| Price at or below zero, missing, or invalid | 71 |
| Non-product stock code | 2,898 |
| Exact duplicate row | 26,055 |
| **Total removed** | **290,775** |

The non-product rule removes `POST`, `DOT`, `M`, `C2`, `D`, `S`, `BANK CHARGES`, `ADJUST`, `ADJUST2`, `AMAZONFEE`, `CRUK`, `B`, `TEST001`, `TEST002`, `GIFT`, and codes beginning with `gift_0001_` (matching is case-insensitive). Letter-containing merchandise codes are retained; the rule does not classify stock codes as non-products just because they contain letters.

The workbook contains 525,461 rows in `Year 2009-2010` and 541,910 rows in `Year 2010-2011`, for 1,067,371 source rows. After cleaning, 776,596 transaction rows remain.

## RFM method

- **Recency:** calendar days between a customer’s last purchase and the reference date, 2011-12-10.
- **Frequency:** distinct invoices per customer.
- **Monetary:** sum of quantity multiplied by price per customer.
- **Scores:** R, F, and M use quintile cutoffs. Identical metric values keep the same score, so bucket sizes can differ. Lower Recency receives a higher R score; higher Frequency and Monetary receive higher F and M scores.
- **FM:** average of the F and M scores.

Segments use the following rules:

| Segment | Rule |
| --- | --- |
| High-value | R score at least 3 and FM at least 4 |
| Loyal | R score at least 3 and FM below 4 |
| At-risk | R score at most 2 and FM at least 3 |
| Inactive | R score at most 2 and FM below 3 |

## Results from the workbook

The analysis produced 5,852 customer records. Revenue totals match across cleaned transaction lines, customer Monetary values, and the segment summary: 17,068,582.74.

| Segment | Customers | Total revenue | Average Recency (days) | Average Frequency | Average Monetary | Revenue share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| High-value | 1,695 | 13,322,929.109 | 40.04 | 15.16 | 7,860.14 | 78.06% |
| Loyal | 1,818 | 1,529,982.504 | 61.17 | 2.69 | 841.57 | 8.96% |
| At-risk | 645 | 1,610,639.702 | 359.73 | 5.59 | 2,497.12 | 9.44% |
| Inactive | 1,694 | 605,031.422 | 450.76 | 1.42 | 357.16 | 3.54% |

The segment revenue values are retained at their exported precision; the overall revenue check is displayed to two decimal places.

## Output files

- `output/transactions.csv`: cleaned transaction-level rows.
- `output/rfm_segments.csv`: one row per customer with Recency, Frequency, Monetary, scores, FM, reference date, and segment.
- `output/segment_summary.csv`: customer counts, total revenue, average RFM metrics, and revenue share by segment.

The script validates that customer IDs are unique in the RFM export, all four segments are present, the transaction export row count matches the cleaned data, and revenue totals match across the three outputs.

## Power BI

Follow [dashboard/power_bi_guide.md](dashboard/power_bi_guide.md) to import the customer and transaction CSVs, create the customer-to-transaction relationship, add DAX measures, and build report visuals. The guide includes expected no-filter totals from this workbook.
