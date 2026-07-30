"""Load, clean, validate, and join the public Legal Desk test workbook."""

from __future__ import annotations

import re
from io import BytesIO
from urllib.parse import quote
from urllib.request import urlopen

import pandas as pd
import streamlit as st

SHEET_ID = "1XeBUCz-4OEKh-X4Ha2heUKnwSLGc0nkoJFJpXRO5hjk"
XLSX_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=xlsx"
EXPECTED_SHEETS = ("Customers", "Orders", "Order items", "Products")


def normalise_name(value: object) -> str:
    text = re.sub(r"[\s\-]+", "_", str(value).strip().lower())
    return re.sub(r"_+", "_", text).strip("_")


def clean_id(series: pd.Series) -> pd.Series:
    """Make numeric and text IDs comparable without inventing missing IDs."""
    return (
        series.astype("string")
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
        .replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
    )


def _sheet_key(name: str) -> str:
    return normalise_name(name).replace("_", "")


def _csv_fallback() -> dict[str, pd.DataFrame]:
    result: dict[str, pd.DataFrame] = {}
    for name in EXPECTED_SHEETS:
        url = (
            f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq"
            f"?tqx=out:csv&sheet={quote(name)}"
        )
        result[name] = pd.read_csv(url)
    return result


@st.cache_data(ttl=3600, show_spinner=False)
def load_raw_data() -> tuple[dict[str, pd.DataFrame], str]:
    """Download all workbook tabs; fall back to one CSV request per required tab."""
    try:
        payload = urlopen(XLSX_URL, timeout=30).read()
        sheets = pd.read_excel(BytesIO(payload), sheet_name=None, engine="openpyxl")
        return sheets, XLSX_URL
    except Exception as excel_error:
        try:
            return _csv_fallback(), "Google Sheets CSV endpoints"
        except Exception as csv_error:
            raise RuntimeError(
                f"Excel export failed: {excel_error}. CSV fallback failed: {csv_error}"
            ) from csv_error


def prepare_data(raw_sheets: dict[str, pd.DataFrame]) -> dict[str, object]:
    """Normalise schemas while retaining raw values for quality reporting."""
    lookup = {_sheet_key(name): frame.copy() for name, frame in raw_sheets.items()}
    aliases = {
        "customers": "customers",
        "orders": "orders",
        "orderitems": "order_items",
        "products": "products",
    }
    cleaned: dict[str, pd.DataFrame] = {}
    for key, target in aliases.items():
        if key not in lookup:
            raise ValueError(f"Required sheet not found: {target.replace('_', ' ').title()}")
        frame = lookup[key].copy()
        frame.columns = [normalise_name(column) for column in frame.columns]
        frame = frame.loc[:, ~frame.columns.str.startswith("unnamed")]
        if target == "customers" and "customer_id" not in frame and "id" in frame:
            frame = frame.rename(columns={"id": "customer_id"})
        cleaned[target] = frame

    required = {
        "customers": {"customer_id", "first_name", "last_name", "email", "registration_date"},
        "orders": {"order_id", "customer_id", "order_date", "total_amount"},
        "order_items": {"order_item_id", "order_id", "product_id", "quantity", "unit_price"},
        "products": {"product_id", "product_name", "category", "price"},
    }
    for table, columns in required.items():
        missing = columns - set(cleaned[table].columns)
        if missing:
            raise ValueError(f"{table}: missing required columns {sorted(missing)}")

    raw_cleaned = {name: frame.copy() for name, frame in cleaned.items()}
    for table, id_columns in {
        "customers": ["customer_id"],
        "orders": ["order_id", "customer_id"],
        "order_items": ["order_item_id", "order_id", "product_id"],
        "products": ["product_id"],
    }.items():
        for column in id_columns:
            cleaned[table][column] = clean_id(cleaned[table][column])

    for table, column in [("orders", "order_date"), ("customers", "registration_date")]:
        cleaned[table][column] = pd.to_datetime(cleaned[table][column], errors="coerce")
    for table, columns in {
        "orders": ["total_amount"],
        "order_items": ["quantity", "unit_price"],
        "products": ["price"],
    }.items():
        for column in columns:
            cleaned[table][column] = pd.to_numeric(cleaned[table][column], errors="coerce")

    customers = cleaned["customers"]
    orders = cleaned["orders"]
    items = cleaned["order_items"]
    products = cleaned["products"]

    # Keep one row per key in analytical joins; duplicates remain visible on Data Quality.
    customers_join = customers.drop_duplicates("customer_id", keep="first")
    products_join = products.drop_duplicates("product_id", keep="first")
    valid_orders = orders.dropna(subset=["order_id", "customer_id", "order_date"]).copy()
    valid_orders = valid_orders.drop_duplicates("order_id", keep="first")
    valid_items = items.dropna(subset=["order_id", "product_id"]).copy()

    order_customer = valid_orders.merge(
        customers_join, on="customer_id", how="left", validate="many_to_one"
    )
    # Product revenue uses item price; order/customer revenue uses Orders.total_amount.
    item_details = (
        valid_items.merge(products_join, on="product_id", how="left", validate="many_to_one")
        .merge(
            valid_orders[["order_id", "customer_id", "order_date"]],
            on="order_id",
            how="left",
            validate="many_to_one",
        )
    )
    item_details["item_revenue"] = (
        item_details["quantity"] * item_details["unit_price"]
    )
    return {
        "raw": raw_cleaned,
        "customers": customers,
        "orders": orders,
        "order_items": items,
        "products": products,
        "valid_orders": valid_orders,
        "order_customer": order_customer,
        "item_details": item_details,
    }
