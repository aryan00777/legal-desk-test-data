"""Shared business metrics for every dashboard page."""

from __future__ import annotations

import re
from datetime import date

import numpy as np
import pandas as pd


def safe_divide(numerator: float, denominator: float) -> float:
    return float(numerator / denominator) if denominator else 0.0


def customer_summary(data: dict[str, object]) -> pd.DataFrame:
    orders = data["valid_orders"].copy()
    customers = data["customers"].drop_duplicates("customer_id", keep="first").copy()
    orders = orders.sort_values(["customer_id", "order_date", "order_id"])
    grouped = orders.groupby("customer_id", dropna=False)
    summary = grouped.agg(
        first_order_date=("order_date", "min"),
        last_order_date=("order_date", "max"),
        number_of_orders=("order_id", "nunique"),
        lifetime_revenue=("total_amount", "sum"),
    ).reset_index()
    sequenced = orders.assign(order_sequence=grouped.cumcount())
    second_dates = sequenced.loc[
        sequenced["order_sequence"].eq(1), ["customer_id", "order_date"]
    ].rename(columns={"order_date": "second_order_date"})
    summary = summary.merge(second_dates, on="customer_id", how="left")
    summary["average_order_value"] = (
        summary["lifetime_revenue"] / summary["number_of_orders"]
    )
    summary["customer_type"] = np.where(
        summary["number_of_orders"] >= 2, "Repeat", "One-time"
    )
    summary = summary.merge(
        customers[["customer_id", "first_name", "last_name", "registration_date"]],
        on="customer_id",
        how="left",
    )
    names = (
        summary["first_name"].fillna("").astype(str).str.strip()
        + " "
        + summary["last_name"].fillna("").astype(str).str.strip()
    ).str.strip()
    summary["display_name"] = np.where(
        names.ne(""),
        names + " · " + summary["customer_id"].astype(str).str[-6:],
        "Customer " + summary["customer_id"].astype(str).str[-6:],
    )
    summary["days_registration_to_first_order"] = (
        summary["first_order_date"] - summary["registration_date"]
    ).dt.days
    summary["days_to_second_order"] = (
        summary["second_order_date"] - summary["first_order_date"]
    ).dt.days
    return summary


def product_summary(data: dict[str, object]) -> pd.DataFrame:
    items = data["item_details"].dropna(subset=["product_id"]).copy()
    summary = items.groupby(
        ["product_id", "product_name", "category"], dropna=False
    ).agg(
        distinct_orders=("order_id", "nunique"),
        units_sold=("quantity", "sum"),
        item_revenue=("item_revenue", "sum"),
        unique_customers=("customer_id", "nunique"),
    ).reset_index()
    summary["product_name"] = summary["product_name"].fillna(
        "Unknown product " + summary["product_id"].astype(str)
    )
    summary["category"] = summary["category"].fillna("Unknown")
    return summary


def next_order_transitions(data: dict[str, object], include_same: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    orders = data["valid_orders"][["order_id", "customer_id", "order_date"]].copy()
    products = (
        data["item_details"]
        .dropna(subset=["order_id", "product_id"])
        .groupby(["order_id", "product_id"], as_index=False)
        .agg(product_name=("product_name", "first"), item_revenue=("item_revenue", "sum"))
    )
    product_sets = products.groupby("order_id")["product_id"].apply(set).to_dict()
    product_names = products.drop_duplicates("product_id").set_index("product_id")["product_name"].to_dict()
    product_revenue = products.set_index(["order_id", "product_id"])["item_revenue"].to_dict()
    records: list[dict[str, object]] = []
    eligible: list[dict[str, object]] = []
    for customer_id, group in orders.sort_values(
        ["customer_id", "order_date", "order_id"]
    ).groupby("customer_id"):
        rows = group.to_dict("records")
        for current, following in zip(rows, rows[1:]):
            source_products = product_sets.get(current["order_id"], set())
            next_products = product_sets.get(following["order_id"], set())
            days = (following["order_date"] - current["order_date"]).days
            for source in source_products:
                eligible.append({"source_product_id": source, "order_id": current["order_id"]})
                for target in next_products:
                    if not include_same and source == target:
                        continue
                    records.append(
                        {
                            "source_product_id": source,
                            "source_product": product_names.get(source, f"Product {source}"),
                            "next_product_id": target,
                            "next_product": product_names.get(target, f"Product {target}"),
                            "customer_id": customer_id,
                            "source_order_id": current["order_id"],
                            "next_order_id": following["order_id"],
                            "days_to_next_order": days,
                            "next_product_revenue": product_revenue.get((following["order_id"], target), np.nan),
                        }
                    )
    transitions = pd.DataFrame(records)
    eligible_df = pd.DataFrame(eligible)
    if transitions.empty:
        return transitions, pd.DataFrame()
    counts = eligible_df.groupby("source_product_id")["order_id"].nunique()
    result = transitions.groupby(
        ["source_product_id", "source_product", "next_product_id", "next_product"],
        as_index=False,
    ).agg(
        next_order_occurrences=("next_order_id", "nunique"),
        unique_customers=("customer_id", "nunique"),
        median_days=("days_to_next_order", "median"),
        lower_days=("days_to_next_order", lambda x: x.quantile(0.25)),
        upper_days=("days_to_next_order", lambda x: x.quantile(0.75)),
        next_product_revenue=("next_product_revenue", "sum"),
    )
    result["eligible_source_orders"] = result["source_product_id"].map(counts)
    result["next_order_share"] = (
        result["next_order_occurrences"] / result["eligible_source_orders"]
    )
    return transitions.drop_duplicates(
        ["source_order_id", "next_order_id", "source_product_id", "next_product_id"]
    ), result


def same_order_pairs(data: dict[str, object], source_id: str) -> pd.DataFrame:
    items = data["item_details"].dropna(subset=["order_id", "product_id"]).drop_duplicates(
        ["order_id", "product_id"]
    )
    source_orders = set(items.loc[items["product_id"] == source_id, "order_id"])
    if not source_orders:
        return pd.DataFrame()
    pairs = items[
        items["order_id"].isin(source_orders) & items["product_id"].ne(source_id)
    ]
    return (
        pairs.groupby(["product_id", "product_name"], as_index=False)
        .agg(co_order_count=("order_id", "nunique"))
        .assign(share=lambda x: x["co_order_count"] / len(source_orders))
        .sort_values("share", ascending=False)
    )


def entry_product_summary(data: dict[str, object], customers: pd.DataFrame) -> pd.DataFrame:
    orders = data["valid_orders"].sort_values(["customer_id", "order_date", "order_id"])
    first_orders = orders.drop_duplicates("customer_id", keep="first")[
        ["customer_id", "order_id", "total_amount"]
    ].rename(columns={"total_amount": "first_order_total"})
    entry = (
        first_orders.merge(data["item_details"], on=["customer_id", "order_id"], how="inner")
        .drop_duplicates(["customer_id", "product_id"])
        .merge(customers, on="customer_id", how="left", suffixes=("", "_customer"))
    )
    if entry.empty:
        return entry
    entry["is_repeat"] = entry["number_of_orders"].ge(2)
    entry["follow_on_revenue"] = entry["lifetime_revenue"] - entry["first_order_total"]
    return entry.groupby(["product_id", "product_name"], as_index=False).agg(
        customers_acquired=("customer_id", "nunique"),
        repeat_customers=("is_repeat", "sum"),
        average_lifetime_revenue=("lifetime_revenue", "mean"),
        median_lifetime_revenue=("lifetime_revenue", "median"),
        average_number_of_orders=("number_of_orders", "mean"),
        average_follow_on_revenue=("follow_on_revenue", "mean"),
        median_days_to_second_order=("days_to_second_order", "median"),
    ).assign(repeat_rate=lambda x: x["repeat_customers"] / x["customers_acquired"])


def data_quality(data: dict[str, object]) -> tuple[pd.DataFrame, pd.DataFrame]:
    customers, orders = data["customers"], data["orders"]
    items, products = data["order_items"], data["products"]
    checks: list[dict[str, object]] = []

    def add(check: str, table: str, count: int, explanation: str, important: bool = False) -> None:
        severity = "Good" if count == 0 else ("Important" if important else "Review")
        checks.append({"Check": check, "Table": table, "Severity": severity, "Records affected": int(count), "Plain-English explanation": explanation})

    missing_rows = []
    for table_name, frame in [("Customers", customers), ("Orders", orders), ("Order items", items), ("Products", products)]:
        for column in frame.columns:
            count = int(frame[column].isna().sum())
            if count:
                missing_rows.append({"Table": table_name, "Column": column, "Missing values": count})
        add("Exact duplicate rows", table_name, frame.duplicated().sum(), "Rows that are identical in every column.")
    for table_name, frame, key in [
        ("Customers", customers, "customer_id"), ("Orders", orders, "order_id"),
        ("Order items", items, "order_item_id"), ("Products", products, "product_id")
    ]:
        add("Duplicate primary key", table_name, frame[key].duplicated(keep=False).sum(), f"Rows sharing the same {key}.", True)
    add("Missing customer reference", "Orders", (~orders["customer_id"].isin(customers["customer_id"]) & orders["customer_id"].notna()).sum(), "Orders linked to a customer not found in Customers.", True)
    add("Missing order reference", "Order items", (~items["order_id"].isin(orders["order_id"]) & items["order_id"].notna()).sum(), "Items linked to an order not found in Orders.", True)
    add("Missing product reference", "Order items", (~items["product_id"].isin(products["product_id"]) & items["product_id"].notna()).sum(), "Items linked to a product not found in Products.", True)
    add("Invalid order date", "Orders", orders["order_date"].isna().sum(), "Order dates that could not be parsed.", True)
    add("Invalid registration date", "Customers", customers["registration_date"].isna().sum(), "Registration dates that could not be parsed.")
    add("Non-positive quantity", "Order items", items["quantity"].le(0).sum(), "Quantities of zero or less.")
    add("Negative unit price", "Order items", items["unit_price"].lt(0).sum(), "Item prices below zero.", True)
    add("Negative order total", "Orders", orders["total_amount"].lt(0).sum(), "Order totals below zero.", True)
    dated = orders.merge(customers[["customer_id", "registration_date"]], on="customer_id", how="left")
    add("Order before registration", "Orders", dated["order_date"].lt(dated["registration_date"]).sum(), "Orders dated before the customer's recorded registration.")
    add("Customers with no valid order", "Customers", (~customers["customer_id"].isin(data["valid_orders"]["customer_id"])).sum(), "Registered customers with no usable purchase.")
    add("Orders with no items", "Orders", (~orders["order_id"].isin(items["order_id"])).sum(), "Orders that have no matching item row.")
    line_missing = (items["quantity"] * items["unit_price"]).isna().sum()
    add("Missing calculated line amount", "Order items", line_missing, "Rows lacking quantity or unit price.")
    line_totals = items.assign(line_amount=items["quantity"] * items["unit_price"]).groupby("order_id", as_index=False)["line_amount"].sum()
    reconciliation = orders[["order_id", "total_amount"]].merge(line_totals, on="order_id", how="left")
    reconciliation["difference"] = reconciliation["total_amount"] - reconciliation["line_amount"]
    reconciliation["absolute_difference"] = reconciliation["difference"].abs()
    add("Order total differs from item sum", "Orders / Order items", reconciliation["absolute_difference"].gt(0.01).sum(), "Difference exceeds the 0.01 tolerance; tax, discounts, or data issues may explain it.")
    price_compare = items.merge(products[["product_id", "price"]], on="product_id", how="left")
    add("Item price differs from product price", "Order items / Products", (price_compare["unit_price"] - price_compare["price"]).abs().gt(0.01).sum(), "These may represent discounts, price changes, or data issues.")
    email = customers["email"].astype("string")
    add("Duplicate email", "Customers", email.notna().mul(email.duplicated(keep=False)).sum(), "More than one customer row uses the same email.")
    valid_email = email.str.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", na=True)
    add("Basic invalid email format", "Customers", (~valid_email).sum(), "Email does not match a basic name@domain pattern.")
    today = pd.Timestamp(date.today())
    add("Future-dated order", "Orders", orders["order_date"].gt(today).sum(), "Order date is later than this dashboard run date.")
    add("Future registration date", "Customers", customers["registration_date"].gt(today).sum(), "Registration date is later than this dashboard run date.")
    return pd.DataFrame(checks), pd.DataFrame(missing_rows), reconciliation


def mask_email(value: object) -> str:
    text = str(value)
    return re.sub(r"^(.).+(@.+)$", r"\1***\2", text) if "@" in text else text
