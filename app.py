import json
from datetime import date
from io import BytesIO
from io import StringIO

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Small Business Tax Prep", layout="wide")

ENTITY_OPTIONS = {
    "MMLLC (Form 1065)": {
        "form": "1065",
        "notes": [
            "Partnership return with Schedule K-1 allocations.",
            "Track guaranteed payments in compensation entries when applicable.",
        ],
    },
    "S-Corp (Form 1120-S)": {
        "form": "1120-S",
        "notes": [
            "Pass-through entity with shareholder K-1 reporting.",
            "Officer compensation should be separately reviewed.",
        ],
    },
    "C-Corp (Form 1120)": {
        "form": "1120",
        "notes": [
            "Corporate tax return with entity-level taxation.",
            "Dividends and retained earnings flow to equity accounts.",
        ],
    },
}

TABLE_SCHEMAS = {
    "transactions": {
        "title": "Transactions",
        "columns": {
            "Date": pd.to_datetime([]),
            "Description": pd.Series(dtype="str"),
            "Category": pd.Series(dtype="str"),
            "Account Type": pd.Series(dtype="str"),
            "Amount": pd.Series(dtype="float"),
        },
        "help": "General ledger-style entries for income, expenses, and account activity.",
    },
    "compensation": {
        "title": "Employee Compensation",
        "columns": {
            "Employee Name": pd.Series(dtype="str"),
            "Role": pd.Series(dtype="str"),
            "Gross Wages": pd.Series(dtype="float"),
            "Employer Payroll Tax": pd.Series(dtype="float"),
            "Benefits": pd.Series(dtype="float"),
            "Contractor? (Y/N)": pd.Series(dtype="str"),
        },
        "help": "Wages/compensation paid to employees or contractors.",
    },
    "vehicle": {
        "title": "Vehicle Miles Traveled",
        "columns": {
            "Vehicle": pd.Series(dtype="str"),
            "Tax Year": pd.Series(dtype="int"),
            "Business Miles": pd.Series(dtype="float"),
            "Personal Miles": pd.Series(dtype="float"),
            "Parking & Tolls": pd.Series(dtype="float"),
        },
        "help": "Mileage log and related vehicle cost details.",
    },
    "home_office": {
        "title": "Home Office Expenses",
        "columns": {
            "Tax Year": pd.Series(dtype="int"),
            "Home Sq Ft": pd.Series(dtype="float"),
            "Office Sq Ft": pd.Series(dtype="float"),
            "Rent/Mortgage": pd.Series(dtype="float"),
            "Utilities": pd.Series(dtype="float"),
            "Insurance": pd.Series(dtype="float"),
            "Repairs/Maintenance": pd.Series(dtype="float"),
            "Property Tax": pd.Series(dtype="float"),
        },
        "help": "Direct and indirect home office cost tracking.",
    },
    "assets": {
        "title": "Assets & Depreciation",
        "columns": {
            "Asset Description": pd.Series(dtype="str"),
            "Date Placed In Service": pd.to_datetime([]),
            "Cost Basis": pd.Series(dtype="float"),
            "Section 179": pd.Series(dtype="float"),
            "Bonus Depreciation": pd.Series(dtype="float"),
            "Method": pd.Series(dtype="str"),
            "Recovery Life (Years)": pd.Series(dtype="float"),
        },
        "help": "Fixed assets and depreciation election details.",
    },
    "interest_income": {
        "title": "Interest Income",
        "columns": {
            "Payer": pd.Series(dtype="str"),
            "Account/Source": pd.Series(dtype="str"),
            "Amount": pd.Series(dtype="float"),
            "Tax-Exempt? (Y/N)": pd.Series(dtype="str"),
        },
        "help": "Interest earned from bank accounts, notes, or other sources.",
    },
    "dividend_income": {
        "title": "Dividend Income",
        "columns": {
            "Payer": pd.Series(dtype="str"),
            "Amount": pd.Series(dtype="float"),
            "Qualified Dividends": pd.Series(dtype="float"),
            "Ordinary Dividends": pd.Series(dtype="float"),
        },
        "help": "Dividend income detail used for return classification.",
    },
    "capital_gains": {
        "title": "Capital Gains Income",
        "columns": {
            "Asset": pd.Series(dtype="str"),
            "Date Acquired": pd.to_datetime([]),
            "Date Sold": pd.to_datetime([]),
            "Sales Proceeds": pd.Series(dtype="float"),
            "Cost Basis": pd.Series(dtype="float"),
            "Adjustment": pd.Series(dtype="float"),
        },
        "help": "Short/long-term gain transaction-level records.",
    },
    "balance_sheet": {
        "title": "Outstanding Balance Sheet Items",
        "columns": {
            "Account Name": pd.Series(dtype="str"),
            "Account Type": pd.Series(dtype="str"),
            "Beginning Balance": pd.Series(dtype="float"),
            "Ending Balance": pd.Series(dtype="float"),
        },
        "help": "Year-end balances for assets, liabilities, and equity.",
    },
}


def default_table(schema: dict) -> pd.DataFrame:
    return pd.DataFrame(schema["columns"])


def schema_columns(table_key: str) -> list[str]:
    return list(TABLE_SCHEMAS[table_key]["columns"].keys())


def coerce_to_schema(df: pd.DataFrame, table_key: str) -> pd.DataFrame:
    target = default_table(TABLE_SCHEMAS[table_key])
    target_columns = list(target.columns)
    out = df.copy()

    out.columns = [str(col).strip() for col in out.columns]
    out = out.reindex(columns=target_columns)

    for col in target_columns:
        target_dtype = target[col].dtype
        if pd.api.types.is_datetime64_any_dtype(target_dtype):
            out[col] = pd.to_datetime(out[col], errors="coerce")
        elif pd.api.types.is_integer_dtype(target_dtype):
            out[col] = pd.to_numeric(out[col], errors="coerce").astype("Int64")
        elif pd.api.types.is_numeric_dtype(target_dtype):
            out[col] = pd.to_numeric(out[col], errors="coerce")
        else:
            out[col] = out[col].astype("string")

    return out


def parse_uploaded_table(uploaded_file, table_key: str, excel_sheet: str) -> pd.DataFrame:
    file_name = uploaded_file.name.lower()
    if file_name.endswith(".csv"):
        source_df = pd.read_csv(uploaded_file)
    elif file_name.endswith(".xlsx"):
        source_df = pd.read_excel(BytesIO(uploaded_file.getvalue()), sheet_name=excel_sheet)
    else:
        raise ValueError("Unsupported file format. Use CSV or XLSX.")

    normalized = coerce_to_schema(source_df, table_key)
    return normalized.dropna(how="all")


def init_state() -> None:
    if "profile" not in st.session_state:
        st.session_state.profile = {
            "business_name": "",
            "ein": "",
            "tax_year": date.today().year,
            "entity_type": "MMLLC (Form 1065)",
        }

    if "tables" not in st.session_state:
        st.session_state.tables = {
            key: default_table(schema) for key, schema in TABLE_SCHEMAS.items()
        }



def dataframe_for_export(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]):
            out[col] = out[col].astype("string")
    return out.fillna("").to_dict(orient="records")



def tax_package_payload() -> dict:
    entity = st.session_state.profile["entity_type"]
    entity_data = ENTITY_OPTIONS[entity]

    return {
        "profile": st.session_state.profile,
        "return_type": entity_data["form"],
        "prepared_on": str(date.today()),
        "worksheets": {
            key: dataframe_for_export(df)
            for key, df in st.session_state.tables.items()
        },
    }



def render_profile() -> None:
    st.subheader("Business Profile")
    left, mid, right = st.columns(3)

    with left:
        st.session_state.profile["business_name"] = st.text_input(
            "Business Name", value=st.session_state.profile["business_name"]
        )
        st.session_state.profile["ein"] = st.text_input(
            "EIN", value=st.session_state.profile["ein"], placeholder="12-3456789"
        )

    with mid:
        st.session_state.profile["tax_year"] = st.number_input(
            "Tax Year",
            min_value=2000,
            max_value=2100,
            step=1,
            value=int(st.session_state.profile["tax_year"]),
        )

    with right:
        st.session_state.profile["entity_type"] = st.selectbox(
            "Entity Type",
            options=list(ENTITY_OPTIONS.keys()),
            index=list(ENTITY_OPTIONS.keys()).index(
                st.session_state.profile["entity_type"]
            ),
        )

    current_entity = ENTITY_OPTIONS[st.session_state.profile["entity_type"]]
    st.info(
        f"Target return: Form {current_entity['form']}\n\n"
        + "\n".join(f"• {note}" for note in current_entity["notes"])
    )



def render_table_editor(table_key: str) -> None:
    schema = TABLE_SCHEMAS[table_key]
    st.markdown(f"### {schema['title']}")
    st.caption(schema["help"])

    with st.expander("Import from CSV / Excel"):
        st.caption(
            "Upload a CSV or XLSX file with matching column headers. Extra columns are ignored."
        )
        st.write("Expected columns:")
        st.code(", ".join(schema_columns(table_key)))

        upload_col, mode_col, sheet_col = st.columns(3)
        with upload_col:
            uploaded = st.file_uploader(
                "Choose CSV or XLSX",
                type=["csv", "xlsx"],
                key=f"uploader_{table_key}",
            )
        with mode_col:
            import_mode = st.radio(
                "Import mode",
                options=["Replace existing", "Append to existing"],
                key=f"import_mode_{table_key}",
                horizontal=False,
            )
        with sheet_col:
            sheet_name = st.text_input(
                "Excel sheet name",
                value="Sheet1",
                key=f"sheet_name_{table_key}",
                help="Used only for XLSX uploads.",
            )

        if st.button("Import file", key=f"import_btn_{table_key}"):
            if uploaded is None:
                st.warning("Select a CSV or XLSX file before importing.")
            else:
                try:
                    imported_df = parse_uploaded_table(uploaded, table_key, sheet_name)
                    if import_mode == "Replace existing":
                        st.session_state.tables[table_key] = imported_df
                    else:
                        combined = pd.concat(
                            [st.session_state.tables[table_key], imported_df],
                            ignore_index=True,
                        )
                        st.session_state.tables[table_key] = coerce_to_schema(combined, table_key)

                    st.success(
                        f"Imported {len(imported_df)} rows into {schema['title']}."
                    )
                except Exception as exc:
                    st.error(f"Import failed: {exc}")

    edited = st.data_editor(
        st.session_state.tables[table_key],
        use_container_width=True,
        num_rows="dynamic",
        key=f"editor_{table_key}",
    )
    st.session_state.tables[table_key] = edited



def render_summary() -> None:
    st.subheader("Readiness Snapshot")

    tx = st.session_state.tables["transactions"]
    comp = st.session_state.tables["compensation"]
    interest_income = st.session_state.tables["interest_income"]
    dividend_income = st.session_state.tables["dividend_income"]
    capital_gains = st.session_state.tables["capital_gains"]

    total_tx = float(tx["Amount"].fillna(0).sum()) if "Amount" in tx.columns else 0.0
    total_wages = float(comp["Gross Wages"].fillna(0).sum()) if "Gross Wages" in comp.columns else 0.0
    total_interest = float(interest_income["Amount"].fillna(0).sum()) if "Amount" in interest_income.columns else 0.0
    total_dividends = float(dividend_income["Amount"].fillna(0).sum()) if "Amount" in dividend_income.columns else 0.0

    if not capital_gains.empty:
        cg = capital_gains.copy()
        cg["Net Gain"] = (
            cg["Sales Proceeds"].fillna(0)
            - cg["Cost Basis"].fillna(0)
            + cg["Adjustment"].fillna(0)
        )
        total_capital_gains = float(cg["Net Gain"].sum())
    else:
        total_capital_gains = 0.0

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Net Transactions", f"${total_tx:,.2f}")
    c2.metric("Gross Wages", f"${total_wages:,.2f}")
    c3.metric("Interest Income", f"${total_interest:,.2f}")
    c4.metric("Dividend Income", f"${total_dividends:,.2f}")
    c5.metric("Capital Gains", f"${total_capital_gains:,.2f}")

    st.caption(
        "This snapshot is a worksheet-level summary. Review with a tax professional before filing returns."
    )



def render_export_tools() -> None:
    st.subheader("Save & Export")
    payload = tax_package_payload()

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Save package in session"):
            st.session_state["saved_package"] = payload
            st.success("Package saved in current session.")

    with col2:
        st.download_button(
            label="Download tax package (JSON)",
            data=json.dumps(payload, indent=2),
            file_name=f"tax_package_{payload['profile']['tax_year']}_{payload['return_type']}.json",
            mime="application/json",
        )

    table_names = list(TABLE_SCHEMAS.keys())
    selected = st.selectbox("Download worksheet as CSV", table_names)
    csv_buffer = StringIO()
    st.session_state.tables[selected].to_csv(csv_buffer, index=False)
    st.download_button(
        label=f"Download {selected}.csv",
        data=csv_buffer.getvalue(),
        file_name=f"{selected}.csv",
        mime="text/csv",
    )



def main() -> None:
    init_state()

    st.title("Small Business Tax Software (MVP)")
    st.write(
        "Collect and organize tax-year inputs for MMLLC (Form 1065), "
        "S-Corp (Form 1120-S), and C-Corp (Form 1120)."
    )

    render_profile()
    render_summary()

    tabs = st.tabs(
        [
            "Transactions",
            "Compensation",
            "Vehicle Miles",
            "Home Office",
            "Assets & Depreciation",
            "Interest Income",
            "Dividend Income",
            "Capital Gains",
            "Balance Sheet",
            "Export",
        ]
    )

    with tabs[0]:
        render_table_editor("transactions")
    with tabs[1]:
        render_table_editor("compensation")
    with tabs[2]:
        render_table_editor("vehicle")
    with tabs[3]:
        render_table_editor("home_office")
    with tabs[4]:
        render_table_editor("assets")
    with tabs[5]:
        render_table_editor("interest_income")
    with tabs[6]:
        render_table_editor("dividend_income")
    with tabs[7]:
        render_table_editor("capital_gains")
    with tabs[8]:
        render_table_editor("balance_sheet")
    with tabs[9]:
        render_export_tools()


if __name__ == "__main__":
    main()
