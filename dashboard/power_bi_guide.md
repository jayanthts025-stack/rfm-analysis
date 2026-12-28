# Power BI Dashboard Guide

## 1. Load the data

In Power BI Desktop, select **Get data > Text/CSV** and load:

- `output/rfm_segments.csv`
- `output/transactions.csv`

Do not load `segment_summary.csv` into the model for this dashboard. It is an already-aggregated export used for validation; measures from the customer and transaction tables will respond more naturally to filters.

In Power Query, confirm these data types before selecting **Close & Apply**:

| Table | Column | Data type |
| --- | --- | --- |
| `rfm_segments` | `customer_id` | Text |
| `rfm_segments` | `recency_days`, `frequency`, `r_score`, `f_score`, `m_score` | Whole number |
| `rfm_segments` | `monetary` | Fixed decimal number |
| `rfm_segments` | `fm_score` | Decimal number |
| `rfm_segments` | `reference_date` | Date |
| `transactions` | `Customer ID`, `Invoice`, `StockCode` | Text |
| `transactions` | `InvoiceDate` | Date/Time |
| `transactions` | `Quantity` | Whole number |
| `transactions` | `Price` | Fixed decimal number |

Rename the model tables to `RFM` and `Transactions` so the measures below can be pasted as written.

## 2. Create the relationship

In **Model view**, connect:

- `RFM[customer_id]` (one) to `Transactions[Customer ID]` (many)
- Make the relationship active and use **Single** cross-filter direction, from `RFM` to `Transactions`.

This lets a segment selection filter transaction revenue. The RFM values are a fixed customer snapshot, so a transaction date slicer changes transaction measures but does not recalculate Recency or the RFM scores.

## 3. Add DAX measures

Select the `RFM` table, choose **New measure**, and add:

```DAX
Customers =
DISTINCTCOUNT ( 'RFM'[customer_id] )
```

```DAX
Average Recency (Days) =
AVERAGE ( 'RFM'[recency_days] )
```

```DAX
Average Frequency =
AVERAGE ( 'RFM'[frequency] )
```

```DAX
Average Customer Monetary =
AVERAGE ( 'RFM'[monetary] )
```

Select the `Transactions` table and add:

```DAX
Total Revenue =
SUMX (
    'Transactions',
    'Transactions'[Quantity] * 'Transactions'[Price]
)
```

```DAX
Orders =
DISTINCTCOUNT ( 'Transactions'[Invoice] )
```

```DAX
Average Order Value =
DIVIDE ( [Total Revenue], [Orders] )
```

```DAX
Revenue Share by Segment =
DIVIDE (
    [Total Revenue],
    CALCULATE (
        [Total Revenue],
        REMOVEFILTERS ( 'RFM'[segment] )
    )
)
```

Format `Total Revenue`, `Average Customer Monetary`, and `Average Order Value` as currency with two decimal places. Format `Revenue Share by Segment` as a percentage.

## 4. Build the report page

Suggested visuals:

1. **Cards:** `Total Revenue`, `Customers`, `Orders`, and `Average Order Value`.
2. **Column chart:** `RFM[segment]` on the axis and `Customers` as the value.
3. **Bar chart:** `RFM[segment]` on the axis and `Total Revenue` as the value.
4. **Line chart:** `Transactions[InvoiceDate]` on the axis and `Total Revenue` as the value.
5. **Scatter chart:** `RFM[recency_days]` on the X-axis, `RFM[monetary]` on the Y-axis, `RFM[frequency]` as size, `RFM[segment]` as legend, and `RFM[customer_id]` as details.
6. **Slicers:** `RFM[segment]`, `Transactions[Country]`, and `Transactions[InvoiceDate]`.

With no filters applied, the customer card should show 5,852 and total revenue should show 17,068,582.74. The segment chart should show 1,695 High-value, 1,818 Loyal, 645 At-risk, and 1,694 Inactive customers.
