import json
from decimal import Decimal, ROUND_HALF_UP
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
    "owners": {
        "title": "Partners / Shareholders",
        "columns": {
            "Owner Name": pd.Series(dtype="str"),
            "Owner Type": pd.Series(dtype="str"),
            "Tax ID": pd.Series(dtype="str"),
            "Ownership %": pd.Series(dtype="float"),
            "Beginning Capital": pd.Series(dtype="float"),
            "Contributions": pd.Series(dtype="float"),
            "Distributions": pd.Series(dtype="float"),
        },
        "help": "Ownership and capital activity used for K-1 and Schedule M-2 style rollforwards.",
    },
    "schedule_m_adjustments": {
        "title": "Schedule M Adjustments",
        "columns": {
            "Description": pd.Series(dtype="str"),
            "Type": pd.Series(dtype="str"),
            "Amount": pd.Series(dtype="float"),
        },
        "help": "For M-1 reconciliation entries. Use Type = Addition or Subtraction.",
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


def sum_column(df: pd.DataFrame, column: str) -> float:
    if column not in df.columns:
        return 0.0
    return float(pd.to_numeric(df[column], errors="coerce").fillna(0).sum())


def round_to_whole_dollar(value: float | int) -> int:
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def round_numeric_series_to_whole_dollar(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    return numeric.apply(lambda x: round_to_whole_dollar(x) if pd.notna(x) else x)


def infer_total_deductions(tables: dict[str, pd.DataFrame], mileage_rate: float) -> float:
    compensation = tables["compensation"]
    vehicle = tables["vehicle"]
    home_office = tables["home_office"]
    assets = tables["assets"]

    comp_total = (
        sum_column(compensation, "Gross Wages")
        + sum_column(compensation, "Employer Payroll Tax")
        + sum_column(compensation, "Benefits")
    )

    vehicle_total = (
        sum_column(vehicle, "Business Miles") * mileage_rate
        + sum_column(vehicle, "Parking & Tolls")
    )

    home_office_total = 0.0
    for _, row in home_office.iterrows():
        home_sq = pd.to_numeric(row.get("Home Sq Ft"), errors="coerce")
        office_sq = pd.to_numeric(row.get("Office Sq Ft"), errors="coerce")
        alloc = 0.0
        if pd.notna(home_sq) and pd.notna(office_sq) and home_sq > 0:
            alloc = float(office_sq / home_sq)

        eligible_costs = (
            pd.to_numeric(row.get("Rent/Mortgage"), errors="coerce")
            + pd.to_numeric(row.get("Utilities"), errors="coerce")
            + pd.to_numeric(row.get("Insurance"), errors="coerce")
            + pd.to_numeric(row.get("Repairs/Maintenance"), errors="coerce")
            + pd.to_numeric(row.get("Property Tax"), errors="coerce")
        )
        home_office_total += float(pd.to_numeric(eligible_costs, errors="coerce") if pd.notna(eligible_costs) else 0) * alloc

    depreciation_total = 0.0
    for _, row in assets.iterrows():
        cost_basis = pd.to_numeric(row.get("Cost Basis"), errors="coerce")
        section_179 = pd.to_numeric(row.get("Section 179"), errors="coerce")
        bonus_dep = pd.to_numeric(row.get("Bonus Depreciation"), errors="coerce")
        life = pd.to_numeric(row.get("Recovery Life (Years)"), errors="coerce")

        cost_basis = float(cost_basis) if pd.notna(cost_basis) else 0.0
        section_179 = float(section_179) if pd.notna(section_179) else 0.0
        bonus_dep = float(bonus_dep) if pd.notna(bonus_dep) else 0.0
        life = float(life) if pd.notna(life) else 0.0

        depreciable_basis = max(0.0, cost_basis - section_179 - bonus_dep)
        annual_dep = depreciable_basis / life if life > 0 else 0.0
        depreciation_total += section_179 + bonus_dep + annual_dep

    return comp_total + vehicle_total + home_office_total + depreciation_total


def compute_schedule_l(balance_sheet: pd.DataFrame) -> pd.DataFrame:
    if balance_sheet.empty:
        return pd.DataFrame(
            {
                "Schedule L Category": ["Total Assets", "Total Liabilities", "Total Equity"],
                "Beginning Balance": [0.0, 0.0, 0.0],
                "Ending Balance": [0.0, 0.0, 0.0],
            }
        )

    bs = balance_sheet.copy()
    bs["Account Type"] = bs["Account Type"].astype("string").str.lower().fillna("")
    bs["Beginning Balance"] = pd.to_numeric(bs["Beginning Balance"], errors="coerce").fillna(0)
    bs["Ending Balance"] = pd.to_numeric(bs["Ending Balance"], errors="coerce").fillna(0)

    def totals(match_terms: list[str]) -> tuple[float, float]:
        mask = bs["Account Type"].apply(lambda x: any(term in x for term in match_terms))
        return float(bs.loc[mask, "Beginning Balance"].sum()), float(bs.loc[mask, "Ending Balance"].sum())

    assets_beg, assets_end = totals(["asset"])
    liab_beg, liab_end = totals(["liab"])
    eq_beg, eq_end = totals(["equity", "capital", "retained"])

    schedule_l = pd.DataFrame(
        {
            "Schedule L Category": ["Total Assets", "Total Liabilities", "Total Equity"],
            "Beginning Balance": [assets_beg, liab_beg, eq_beg],
            "Ending Balance": [assets_end, liab_end, eq_end],
        }
    )
    schedule_l["Beginning Balance"] = round_numeric_series_to_whole_dollar(schedule_l["Beginning Balance"])
    schedule_l["Ending Balance"] = round_numeric_series_to_whole_dollar(schedule_l["Ending Balance"])
    return schedule_l


def compute_schedule_m1(book_income: float, tax_income: float, adjustments: pd.DataFrame) -> pd.DataFrame:
    if adjustments.empty:
        additions = 0.0
        subtractions = 0.0
    else:
        adj = adjustments.copy()
        adj["Type"] = adj["Type"].astype("string").str.lower().fillna("")
        adj["Amount"] = pd.to_numeric(adj["Amount"], errors="coerce").fillna(0)
        additions = float(adj.loc[adj["Type"].str.contains("addition"), "Amount"].sum())
        subtractions = float(adj.loc[adj["Type"].str.contains("subtraction"), "Amount"].sum())

    reconciled_tax_income = book_income + additions - subtractions

    schedule_m1 = pd.DataFrame(
        {
            "Schedule M-1 Line": [
                "Book income (loss)",
                "Additions",
                "Subtractions",
                "Reconciled tax income",
                "Computed tax income",
                "Reconciliation difference",
            ],
            "Amount": [
                book_income,
                additions,
                subtractions,
                reconciled_tax_income,
                tax_income,
                reconciled_tax_income - tax_income,
            ],
        }
    )
    schedule_m1["Amount"] = round_numeric_series_to_whole_dollar(schedule_m1["Amount"])
    return schedule_m1


def compute_schedule_m2(owners: pd.DataFrame, equity_begin: float, equity_end: float) -> pd.DataFrame:
    contributions = sum_column(owners, "Contributions")
    distributions = sum_column(owners, "Distributions")
    beginning_capital = sum_column(owners, "Beginning Capital")

    schedule_m2 = pd.DataFrame(
        {
            "Schedule M-2 Line": [
                "Beginning balance per owners table",
                "Contributions",
                "Distributions",
                "Ending balance per owners rollforward",
                "Beginning equity per Schedule L",
                "Ending equity per Schedule L",
                "Difference (owners ending - Schedule L ending)",
            ],
            "Amount": [
                beginning_capital,
                contributions,
                distributions,
                beginning_capital + contributions - distributions,
                equity_begin,
                equity_end,
                (beginning_capital + contributions - distributions) - equity_end,
            ],
        }
    )
    schedule_m2["Amount"] = round_numeric_series_to_whole_dollar(schedule_m2["Amount"])
    return schedule_m2


def compute_k1_allocations(owners: pd.DataFrame, ordinary_income: float, interest_income: float, dividend_income: float, capital_gains: float) -> pd.DataFrame:
    if owners.empty:
        return pd.DataFrame(
            columns=[
                "Owner Name",
                "Owner Type",
                "Tax ID",
                "Ownership %",
                "Ordinary Income Allocation",
                "Interest Income Allocation",
                "Dividend Allocation",
                "Capital Gain Allocation",
            ]
        )

    out = owners.copy()
    out["Ownership %"] = pd.to_numeric(out["Ownership %"], errors="coerce").fillna(0)
    total_pct = float(out["Ownership %"].sum())
    if total_pct > 0:
        out["Alloc %"] = out["Ownership %"] / total_pct
    else:
        out["Alloc %"] = 0.0

    out["Ordinary Income Allocation"] = out["Alloc %"] * ordinary_income
    out["Interest Income Allocation"] = out["Alloc %"] * interest_income
    out["Dividend Allocation"] = out["Alloc %"] * dividend_income
    out["Capital Gain Allocation"] = out["Alloc %"] * capital_gains

    out["Ordinary Income Allocation"] = round_numeric_series_to_whole_dollar(out["Ordinary Income Allocation"])
    out["Interest Income Allocation"] = round_numeric_series_to_whole_dollar(out["Interest Income Allocation"])
    out["Dividend Allocation"] = round_numeric_series_to_whole_dollar(out["Dividend Allocation"])
    out["Capital Gain Allocation"] = round_numeric_series_to_whole_dollar(out["Capital Gain Allocation"])

    return out[
        [
            "Owner Name",
            "Owner Type",
            "Tax ID",
            "Ownership %",
            "Ordinary Income Allocation",
            "Interest Income Allocation",
            "Dividend Allocation",
            "Capital Gain Allocation",
        ]
    ]


def calculate_tax_outputs() -> dict[str, pd.DataFrame]:
    tables = st.session_state.tables
    entity = st.session_state.profile["entity_type"]
    return_form = ENTITY_OPTIONS[entity]["form"]
    mileage_rate = float(st.session_state.get("mileage_rate", 0.67))

    transactions_total = sum_column(tables["transactions"], "Amount")
    interest_income = sum_column(tables["interest_income"], "Amount")
    dividend_income = sum_column(tables["dividend_income"], "Amount")

    capital_gains_df = tables["capital_gains"].copy()
    if capital_gains_df.empty:
        capital_gains_total = 0.0
    else:
        capital_gains_total = float(
            (
                pd.to_numeric(capital_gains_df["Sales Proceeds"], errors="coerce").fillna(0)
                - pd.to_numeric(capital_gains_df["Cost Basis"], errors="coerce").fillna(0)
                + pd.to_numeric(capital_gains_df["Adjustment"], errors="coerce").fillna(0)
            ).sum()
        )

    total_income = transactions_total + interest_income + dividend_income + capital_gains_total
    total_deductions = infer_total_deductions(tables, mileage_rate)
    ordinary_income = total_income - total_deductions
    taxable_income = max(0.0, ordinary_income)

    schedule_l = compute_schedule_l(tables["balance_sheet"])
    equity_begin = float(
        schedule_l.loc[schedule_l["Schedule L Category"] == "Total Equity", "Beginning Balance"].sum()
    )
    equity_end = float(
        schedule_l.loc[schedule_l["Schedule L Category"] == "Total Equity", "Ending Balance"].sum()
    )

    schedule_m1 = compute_schedule_m1(ordinary_income, taxable_income, tables["schedule_m_adjustments"])
    schedule_m2 = compute_schedule_m2(tables["owners"], equity_begin, equity_end)

    if return_form in ["1065", "1120-S"]:
        k1 = compute_k1_allocations(
            tables["owners"],
            ordinary_income,
            interest_income,
            dividend_income,
            capital_gains_total,
        )
    else:
        k1 = pd.DataFrame({"Notice": ["Form 1120 does not issue Schedule K-1."]})

    if return_form == "1120":
        entity_tax_rate = 0.21
        entity_tax = taxable_income * entity_tax_rate
    else:
        entity_tax_rate = 0.0
        entity_tax = 0.0

    total_income = round_to_whole_dollar(total_income)
    total_deductions = round_to_whole_dollar(total_deductions)
    ordinary_income = round_to_whole_dollar(ordinary_income)
    taxable_income = round_to_whole_dollar(taxable_income)
    interest_income = round_to_whole_dollar(interest_income)
    dividend_income = round_to_whole_dollar(dividend_income)
    capital_gains_total = round_to_whole_dollar(capital_gains_total)
    entity_tax = round_to_whole_dollar(entity_tax)

    primary_form = pd.DataFrame(
        {
            "Field": [
                "Return Type",
                "Business Name",
                "EIN",
                "Tax Year",
                "Total Income",
                "Total Deductions",
                "Ordinary Income (Loss)",
                "Taxable Income",
                "Entity Tax Rate",
                "Estimated Entity Tax",
            ],
            "Value": [
                return_form,
                st.session_state.profile["business_name"],
                st.session_state.profile["ein"],
                st.session_state.profile["tax_year"],
                total_income,
                total_deductions,
                ordinary_income,
                taxable_income,
                entity_tax_rate,
                entity_tax,
            ],
        }
    )

    monetary_fields = [
        "Total Income",
        "Total Deductions",
        "Ordinary Income (Loss)",
        "Taxable Income",
        "Estimated Entity Tax",
    ]
    monetary_mask = primary_form["Field"].isin(monetary_fields)
    primary_form.loc[monetary_mask, "Value"] = round_numeric_series_to_whole_dollar(
        primary_form.loc[monetary_mask, "Value"]
    )

    return {
        "form_main": primary_form,
        "schedule_l": schedule_l,
        "schedule_m1": schedule_m1,
        "schedule_m2": schedule_m2,
        "schedule_k1": k1,
    }


def tax_outputs_as_excel_bytes(outputs: dict[str, pd.DataFrame]) -> bytes:
    excel_buffer = BytesIO()
    with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
        for sheet_name, frame in outputs.items():
            frame.to_excel(writer, sheet_name=sheet_name[:31], index=False)
    excel_buffer.seek(0)
    return excel_buffer.getvalue()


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

    st.session_state["mileage_rate"] = st.number_input(
        "Business mileage reimbursement rate",
        min_value=0.0,
        max_value=5.0,
        value=float(st.session_state.get("mileage_rate", 0.67)),
        step=0.01,
        help="Used for estimated vehicle deduction calculations in outputs.",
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
    c1.metric("Net Transactions", f"${round_to_whole_dollar(total_tx):,.0f}")
    c2.metric("Gross Wages", f"${round_to_whole_dollar(total_wages):,.0f}")
    c3.metric("Interest Income", f"${round_to_whole_dollar(total_interest):,.0f}")
    c4.metric("Dividend Income", f"${round_to_whole_dollar(total_dividends):,.0f}")
    c5.metric("Capital Gains", f"${round_to_whole_dollar(total_capital_gains):,.0f}")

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


def render_tax_outputs() -> None:
    st.subheader("Generated Tax Outputs")
    st.caption(
        "Creates draft calculations for Form 1065 / 1120-S / 1120 and schedules K-1, L, M-1, and M-2."
    )

    outputs = calculate_tax_outputs()
    return_form = ENTITY_OPTIONS[st.session_state.profile["entity_type"]]["form"]

    st.markdown(f"### Draft Form {return_form} Summary")
    st.dataframe(outputs["form_main"], use_container_width=True)

    st.markdown("### Schedule L")
    st.dataframe(outputs["schedule_l"], use_container_width=True)

    st.markdown("### Schedule M-1")
    st.dataframe(outputs["schedule_m1"], use_container_width=True)

    st.markdown("### Schedule M-2")
    st.dataframe(outputs["schedule_m2"], use_container_width=True)

    st.markdown("### Schedule K-1")
    st.dataframe(outputs["schedule_k1"], use_container_width=True)

    st.download_button(
        label=f"Download draft Form {return_form} package (Excel)",
        data=tax_outputs_as_excel_bytes(outputs),
        file_name=f"draft_tax_outputs_{st.session_state.profile['tax_year']}_{return_form}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    st.download_button(
        label="Download draft outputs (JSON)",
        data=json.dumps(
            {name: dataframe_for_export(frame) for name, frame in outputs.items()},
            indent=2,
        ),
        file_name=f"draft_tax_outputs_{st.session_state.profile['tax_year']}_{return_form}.json",
        mime="application/json",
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
            "Owners",
            "M Adjustments",
            "Export",
            "Tax Outputs",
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
        render_table_editor("owners")
    with tabs[10]:
        render_table_editor("schedule_m_adjustments")
    with tabs[11]:
        render_export_tools()
    with tabs[12]:
        render_tax_outputs()


if __name__ == "__main__":
    main()
