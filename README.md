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
- It does **not** e-file returns and should be reviewed by a tax professional before filing.
