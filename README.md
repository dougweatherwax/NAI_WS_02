# Small Business Tax Software (Python MVP)

This project is a Python-based GUI tax-input system built with Streamlit.

It supports data collection for:
- MMLLC (Form 1065)
- S-Corp (Form 1120-S)
- C-Corp (Form 1120)

## Included Input Forms

The app includes worksheet-style GUI forms for:
- Transactions
- Compensation paid to employees
- Vehicle miles traveled
- Home office expenses
- Assets and depreciation
- Interest income
- Dividend income
- Capital gains income
- Outstanding balance sheet items
- Partners / shareholders (for allocations)
- Schedule M adjustments (book-to-tax reconciliation)

## Generated Outputs

The app now generates draft output packages for:
- Form 1065
- Form 1120-S
- Form 1120

Including schedule worksheets:
- Schedule K-1 allocations (for 1065 and 1120-S)
- Schedule L (balance sheet summary)
- Schedule M-1 (book-to-tax reconciliation)
- Schedule M-2 (capital/equity rollforward)

Outputs can be downloaded as:
- Excel workbook (`.xlsx`)
- JSON package (`.json`)

## Quick Start

1. Create and activate a virtual environment (recommended).
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the app:

```bash
streamlit run app.py
```

4. Open the local URL displayed by Streamlit (typically `http://localhost:8501`).

## Notes

- This MVP is a worksheet/input collection tool and summary dashboard.
- Each worksheet supports importing data from CSV or XLSX files (replace or append mode).
- It exports a JSON tax package and worksheet CSV files.
- Draft forms/schedules are computation worksheets and should be reviewed by a tax professional before filing.
- It does **not** e-file returns.
