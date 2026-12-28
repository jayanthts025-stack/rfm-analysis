from pathlib import Path

import duckdb
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKBOOK_PATH = PROJECT_ROOT / "data" / "online_retail_II.xlsx"
CLEAN_SQL_PATH = PROJECT_ROOT / "sql" / "clean.sql"
RFM_SQL_PATH = PROJECT_ROOT / "sql" / "rfm.sql"
OUTPUT_DIR = PROJECT_ROOT / "output"
REQUIRED_COLUMNS = {
    "Invoice",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "Price",
    "Customer ID",
    "Country",
}


def main() -> None:
    if not WORKBOOK_PATH.exists():
        raise FileNotFoundError(f"Workbook not found: {WORKBOOK_PATH}")

    sheets = pd.read_excel(
        WORKBOOK_PATH,
        sheet_name=None,
        dtype={"Invoice": str, "StockCode": str, "Customer ID": str},
        engine="openpyxl",
    )
    for sheet_name, frame in sheets.items():
        missing_columns = REQUIRED_COLUMNS - set(frame.columns)
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"Sheet {sheet_name!r} is missing required columns: {missing}")
        print(f"Loaded {sheet_name}: {len(frame):,} rows")

    transactions = pd.concat(sheets.values(), ignore_index=True)
    connection = duckdb.connect()
    try:
        connection.register("transactions_input", transactions)
        removal_counts = connection.execute(CLEAN_SQL_PATH.read_text(encoding="utf-8")).df()
        print("\nRows removed by cleaning rule:")
        for row in removal_counts.itertuples(index=False):
            print(f"  {row.rule}: {row.rows_removed:,}")

        remaining_rows = connection.execute(
            "SELECT COUNT(*) FROM clean_deduplicated"
        ).fetchone()[0]
        print(f"\nClean transaction rows remaining: {remaining_rows:,}")

        rfm = connection.execute(RFM_SQL_PATH.read_text(encoding="utf-8")).df()
        if rfm.empty:
            raise RuntimeError("RFM calculation returned no customers.")
        print(f"Customers with RFM scores: {len(rfm):,}")
        print(f"Reference date (max purchase date + 1): {rfm['reference_date'].iloc[0]}")
        score_columns = ["r_score", "f_score", "m_score"]
        if not rfm[score_columns].apply(lambda column: column.between(1, 5).all()).all():
            raise RuntimeError("An R, F, or M score is outside the expected 1-to-5 range.")
        if not (rfm["fm_score"] == (rfm["f_score"] + rfm["m_score"]) / 2).all():
            raise RuntimeError("FM scores do not equal the average of F and M scores.")

        for metric, score in (
            ("recency_days", "r_score"),
            ("frequency", "f_score"),
            ("monetary", "m_score"),
        ):
            if rfm.groupby(metric, dropna=False)[score].nunique().gt(1).any():
                raise RuntimeError(f"Tied {metric} values received different {score} values.")

        print("\nSample customer metrics:")
        print(
            rfm[
                [
                    "customer_id",
                    "recency_days",
                    "frequency",
                    "monetary",
                    "r_score",
                    "f_score",
                    "m_score",
                    "fm_score",
                ]
            ]
            .head()
            .to_string(index=False)
        )
        print("\nScore counts:")
        for score in score_columns:
            counts = rfm[score].value_counts().sort_index().to_dict()
            print(f"  {score}: {counts}")
        if rfm["segment"].isna().any():
            raise RuntimeError("Some customers did not match an RFM segment rule.")
        segment_order = ["High-value", "Loyal", "At-risk", "Inactive"]
        segment_counts = rfm["segment"].value_counts().reindex(segment_order, fill_value=0)
        print("\nCustomers by segment:")
        for segment, count in segment_counts.items():
            print(f"  {segment}: {count:,}")

        OUTPUT_DIR.mkdir(exist_ok=True)
        transactions_path = OUTPUT_DIR / "transactions.csv"
        if transactions_path.exists():
            transactions_path.unlink()
        escaped_path = str(transactions_path).replace("'", "''")
        connection.execute(
            f"COPY clean_deduplicated TO '{escaped_path}' (HEADER, DELIMITER ',')"
        )

        rfm_path = OUTPUT_DIR / "rfm_segments.csv"
        rfm.to_csv(rfm_path, index=False)

        summary_path = OUTPUT_DIR / "segment_summary.csv"
        summary = connection.execute("SELECT * FROM segment_summary").df()
        summary.to_csv(summary_path, index=False)

        print("\nExported CSV files:")
        for path, rows in (
            (rfm_path, len(rfm)),
            (transactions_path, remaining_rows),
            (summary_path, len(summary)),
        ):
            size_mb = path.stat().st_size / (1024 * 1024)
            print(f"  {path.name}: {rows:,} rows ({size_mb:.2f} MB)")

        validate_exports(
            connection,
            rfm_path,
            transactions_path,
            summary_path,
            remaining_rows,
            segment_order,
        )
    finally:
        connection.close()


def validate_exports(
    connection: duckdb.DuckDBPyConnection,
    rfm_path: Path,
    transactions_path: Path,
    summary_path: Path,
    expected_transaction_rows: int,
    expected_segments: list[str],
) -> None:
    def csv_source(path: Path) -> str:
        escaped_path = str(path).replace("'", "''")
        return f"read_csv_auto('{escaped_path}', header = true)"

    customer_rows, unique_customers, missing_customers = connection.execute(
        f"""
        SELECT
            COUNT(*),
            COUNT(DISTINCT customer_id),
            COUNT(*) FILTER (
                WHERE customer_id IS NULL OR TRIM(CAST(customer_id AS VARCHAR)) = ''
            )
        FROM {csv_source(rfm_path)}
        """
    ).fetchone()
    if customer_rows != unique_customers or missing_customers:
        raise RuntimeError(
            "RFM export must contain exactly one row per non-empty customer ID."
        )

    transaction_rows, transaction_revenue = connection.execute(
        f"""
        SELECT
            COUNT(*),
            SUM(
                CAST(Quantity AS DECIMAL(18, 4))
                * CAST(Price AS DECIMAL(18, 4))
            )
        FROM {csv_source(transactions_path)}
        """
    ).fetchone()
    if transaction_rows != expected_transaction_rows:
        raise RuntimeError(
            f"Transaction export has {transaction_rows:,} rows; "
            f"expected {expected_transaction_rows:,}."
        )

    rfm_segment_counts = dict(
        connection.execute(
            f"""
            SELECT segment, COUNT(*)
            FROM {csv_source(rfm_path)}
            GROUP BY segment
            """
        ).fetchall()
    )
    summary_rows = connection.execute(
        f"""
        SELECT segment, customer_count, CAST(total_revenue AS DECIMAL(18, 4))
        FROM {csv_source(summary_path)}
        """
    ).fetchall()
    summary_segment_counts = {row[0]: row[1] for row in summary_rows}
    if (
        set(rfm_segment_counts) != set(expected_segments)
        or any(rfm_segment_counts[segment] == 0 for segment in expected_segments)
        or summary_segment_counts != rfm_segment_counts
    ):
        raise RuntimeError("Segment exports are empty or their customer counts disagree.")

    rfm_revenue = connection.execute(
        f"""
        SELECT SUM(CAST(monetary AS DECIMAL(18, 4)))
        FROM {csv_source(rfm_path)}
        """
    ).fetchone()[0]
    summary_revenue = sum(
        (row[2] for row in summary_rows),
        start=0,
    )
    if transaction_revenue != rfm_revenue or transaction_revenue != summary_revenue:
        raise RuntimeError(
            "Revenue totals do not match across transactions, RFM customers, "
            f"and segment summary: {transaction_revenue}, {rfm_revenue}, "
            f"{summary_revenue}."
        )

    print("\nExport validation:")
    print(f"  One row per customer: PASS ({customer_rows:,} unique customers)")
    print(f"  All four segments are non-empty: PASS ({len(expected_segments)} segments)")
    print(f"  Clean transaction rows: PASS ({transaction_rows:,})")
    print(f"  Revenue totals match: PASS ({transaction_revenue:.2f})")


if __name__ == "__main__":
    main()
