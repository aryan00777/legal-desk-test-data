"""Simple, interview-ready customer insights dashboard."""

from __future__ import annotations

import calendar

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from analysis import (
    customer_summary,
    data_quality,
    entry_product_summary,
    next_order_transitions,
    product_summary,
    safe_divide,
    same_order_pairs,
)
from data_utils import XLSX_URL, load_raw_data, prepare_data
from pdf_utils import build_pdf_report
from ui_components import (
    PLOT_CONFIG,
    apply_style,
    chart_note,
    empty_state,
    format_amount,
    format_number,
    format_percentage,
    insight_card,
    metric_card,
    page_intro,
)

st.set_page_config(page_title="Legal Desk Customer Insights", page_icon="📊", layout="wide")
apply_style()


@st.cache_data(show_spinner=False)
def build_analytics(data: dict[str, object]):
    customers = customer_summary(data)
    products = product_summary(data)
    entry = entry_product_summary(data, customers)
    return customers, products, entry


def bar(
    frame: pd.DataFrame,
    x: str,
    y: str,
    title: str,
    orientation: str = "h",
    hover_data: list[str] | None = None,
    percent: bool = False,
):
    figure = px.bar(
        frame,
        x=x,
        y=y,
        orientation=orientation,
        title=title,
        color_discrete_sequence=["#0F8B8D"],
        hover_data=hover_data,
    )
    figure.update_layout(
        plot_bgcolor="white",
        paper_bgcolor="white",
        margin=dict(l=10, r=10, t=55, b=10),
        showlegend=False,
        title_font_size=18,
        hoverlabel=dict(namelength=-1),
    )
    figure.update_xaxes(gridcolor="#e9eef3", automargin=True, ticklabeloverflow="allow")
    figure.update_yaxes(automargin=True, ticklabeloverflow="allow")
    if percent:
        figure.update_xaxes(tickformat=".0%")
    return figure


def sidebar(data: dict[str, object], source: str) -> str:
    st.sidebar.title("Legal Desk")
    st.sidebar.success("Live Google Sheet loaded")
    pages = [
        "Required Visualizations",
        "Cross-Sell: What Customers Buy Next",
        "Entry Products & Customer Value",
        "Data Quality",
        "Summary & Download",
    ]
    page = st.sidebar.radio("Choose a page", pages)
    st.sidebar.divider()
    st.sidebar.caption("Loaded rows")
    for key, label in [
        ("customers", "Customers"),
        ("orders", "Orders"),
        ("order_items", "Order items"),
        ("products", "Products"),
    ]:
        st.sidebar.write(f"{label}: **{len(data[key]):,}**")
    dates = data["valid_orders"]["order_date"].dropna()
    if not dates.empty:
        date_text = f"Orders: {dates.min():%d %b %Y} – {dates.max():%d %b %Y}"
        st.sidebar.markdown(
            f'<div class="sidebar-detail" title="{date_text}">{date_text}</div>',
            unsafe_allow_html=True,
        )
    if st.sidebar.button("Refresh data"):
        st.cache_data.clear()
        st.rerun()
    st.sidebar.caption("Analysis uses fictional test data.")
    st.sidebar.caption(f"Source: {source}")
    return page


def executive(data, customers, products):
    page_intro(
        "Required Visualizations",
        "How is the business performing, and what customer and product patterns stand out?",
    )
    orders = data["valid_orders"]
    purchasing = len(customers)
    total_orders = orders["order_id"].nunique()
    revenue = orders["total_amount"].sum()
    repeat_rate = safe_divide(customers["customer_type"].eq("Repeat").sum(), purchasing)
    columns = st.columns(5)
    for column, label, value, help_text in [
        (columns[0], "Total orders", format_number(total_orders), None),
        (columns[1], "Total revenue", format_amount(revenue), None),
        (columns[2], "Purchasing customers", format_number(purchasing), None),
        (columns[3], "Repeat-customer rate", format_percentage(repeat_rate), "Among customers with at least one order"),
        (columns[4], "Average order value", format_amount(safe_divide(revenue, total_orders)), None),
    ]:
        with column:
            metric_card(
                label,
                value,
                tooltip=f"{label}: {value}. {help_text or ''}".strip(),
            )

    st.subheader("When were orders placed?")
    date_min, date_max = orders["order_date"].min().date(), orders["order_date"].max().date()
    selected = st.date_input("Transaction date range", (date_min, date_max), min_value=date_min, max_value=date_max)
    if isinstance(selected, tuple) and len(selected) == 2:
        filtered = orders[orders["order_date"].dt.date.between(selected[0], selected[1])].copy()
    else:
        filtered = orders.copy()
    period = st.radio("Time view", ["Weekly", "Monthly"], horizontal=True)
    if period == "Weekly":
        timeline = (
            filtered.set_index("order_date")
            .resample("W-MON", label="left")["order_id"]
            .nunique()
            .rename("orders")
            .asfreq("W-MON", fill_value=0)
            .reset_index()
        )
    else:
        monthly_orders = (
            filtered.assign(order_month=filtered["order_date"].dt.to_period("M"))
            .groupby("order_month")["order_id"]
            .nunique()
        )
        all_months = pd.period_range(
            filtered["order_date"].min().to_period("M"),
            filtered["order_date"].max().to_period("M"),
            freq="M",
        )
        timeline = (
            monthly_orders.reindex(all_months, fill_value=0)
            .rename("orders")
            .rename_axis("order_month")
            .reset_index()
        )
        timeline["order_date"] = timeline["order_month"].dt.to_timestamp()
    fig = px.line(
        timeline,
        x="order_date",
        y="orders",
        markers=True,
        title=f"How did order count change {period.lower()}?",
        labels={"order_date": "Period", "orders": "Distinct orders"},
        color_discrete_sequence=["#0F8B8D"],
    )
    timeline["period_label"] = timeline["order_date"].dt.strftime(
        "%d %b %Y" if period == "Weekly" else "%b %Y"
    )
    fig.update_traces(
        customdata=timeline[["period_label"]],
        hovertemplate="<b>%{customdata[0]}</b><br>Distinct orders: %{y:,}<extra></extra>",
    )
    fig.update_layout(
        plot_bgcolor="white",
        paper_bgcolor="white",
        showlegend=False,
        hoverlabel=dict(namelength=-1),
    )
    fig.update_xaxes(automargin=True, ticklabeloverflow="allow")
    fig.update_yaxes(automargin=True, ticklabeloverflow="allow")
    if period == "Monthly":
        fig.update_xaxes(
            tickmode="array",
            tickvals=timeline["order_date"],
            ticktext=timeline["order_date"].dt.strftime("%b %Y"),
            tickangle=-45,
        )
    st.plotly_chart(fig, width="stretch", config=PLOT_CONFIG)
    if len(timeline):
        peak = timeline.loc[timeline["orders"].idxmax()]
        timeline_insight = f"The strongest observed {period[:-2].lower()} began {peak['order_date']:%d %b %Y}, with {int(peak['orders'])} orders."
    else:
        timeline_insight = "No usable orders fall in this date range."
    chart_note(
        "Higher points mean more orders. Weekly data shows short movement; monthly data shows the broader pattern.",
        timeline_insight,
    )

    left, right = st.columns(2)
    frequent = products.nlargest(10, "distinct_orders").sort_values("distinct_orders")
    valuable = products.nlargest(10, "item_revenue").sort_values("item_revenue")
    with left:
        st.plotly_chart(
            bar(
                frequent, "distinct_orders", "product_name",
                "Which products appear in the most orders?",
                hover_data=["category", "units_sold", "unique_customers"],
            ),
            width="stretch", config=PLOT_CONFIG,
        )
        chart_note("Longer bars mean the product appeared in more distinct orders. This measures popularity, not revenue.")
    with right:
        st.plotly_chart(
            bar(
                valuable, "item_revenue", "product_name",
                "Which products generate the most revenue?",
                hover_data=["category", "distinct_orders", "units_sold"],
            ),
            width="stretch", config=PLOT_CONFIG,
        )
        chart_note("Longer bars mean more quantity × item price revenue. Price and quantity can both affect rank.")
    if not products.empty:
        number_one_same = products.nlargest(1, "distinct_orders").iloc[0]["product_id"] == products.nlargest(1, "item_revenue").iloc[0]["product_id"]
        overlap = len(set(frequent["product_id"]) & set(valuable["product_id"]))
        st.info(
            f"The number-one product {'is' if number_one_same else 'is not'} the same in both rankings. "
            f"{overlap} products appear in both top-10 lists."
        )

    top_customers = customers.nlargest(10, "lifetime_revenue").sort_values("lifetime_revenue")
    st.plotly_chart(
        bar(
            top_customers, "lifetime_revenue", "display_name",
            "Which customers have the highest observed lifetime spend?",
            hover_data=["number_of_orders", "average_order_value", "first_order_date", "last_order_date"],
        ),
        width="stretch", config=PLOT_CONFIG,
    )
    top_share = safe_divide(top_customers["lifetime_revenue"].sum(), revenue)
    chart_note(
        "Longer bars represent higher spend during the available data period.",
        f"The top {len(top_customers)} customers account for {top_share:.1%} of observed order revenue.",
    )

    left, right = st.columns(2)
    weekday_order = list(calendar.day_name)
    with left:
        weekday_metric = st.selectbox(
            "Weekday metric",
            ["Total orders", "Average orders per calendar day"],
            help="Choose whether to compare total volume or the average for each calendar weekday.",
        )
        temp = filtered.assign(weekday=filtered["order_date"].dt.day_name())
        weekday = temp.groupby("weekday")["order_id"].nunique().reindex(weekday_order, fill_value=0)
        if weekday_metric.startswith("Average"):
            days = pd.date_range(filtered["order_date"].min().normalize(), filtered["order_date"].max().normalize()).day_name().value_counts()
            weekday = weekday / days.reindex(weekday_order).fillna(1)
        weekday_df = weekday.rename("value").reset_index()
        st.plotly_chart(
            bar(weekday_df, "weekday", "value", "On which weekdays are orders placed?", orientation="v"),
            width="stretch", config=PLOT_CONFIG,
        )
        chart_note("This can help time emails, promotions, and support coverage.")
    with right:
        month_order = list(calendar.month_name)[1:]
        month = (
            filtered.assign(month=filtered["order_date"].dt.month_name())
            .groupby("month")["order_id"].nunique()
            .reindex(month_order, fill_value=0)
            .rename("orders").reset_index()
        )
        st.plotly_chart(
            bar(month, "month", "orders", "In which months of the year are orders placed?", orientation="v"),
            width="stretch", config=PLOT_CONFIG,
        )
        chart_note("This shows observed calendar-month activity; it should not be treated as seasonality without multiple full years.")

    st.subheader("Business Insight")
    repeat_revenue_share = safe_divide(
        customers.loc[customers["customer_type"] == "Repeat", "lifetime_revenue"].sum(),
        customers["lifetime_revenue"].sum(),
    )
    insight_card(
        f"{repeat_rate:.1%} of {purchasing:,} purchasing customers placed at least two orders.",
        f"Repeat customers generate {repeat_revenue_share:.1%} of customer revenue in this dataset.",
        "Test a simple second-purchase follow-up campaign.",
    )


def cross_sell(data, products):
    page_intro(
        "Cross-Sell: What Customers Buy Next",
        "After customers buy a selected product, which other products appear in their next observed order?",
    )
    include_same = st.checkbox("Include same-product repeat purchases")
    raw_pairs, transitions = next_order_transitions(data, include_same)
    if transitions.empty:
        empty_state("No customers have usable consecutive orders with product information.")
        return
    opportunities = (
        transitions.groupby(["source_product_id", "source_product"])["eligible_source_orders"]
        .max().reset_index().sort_values("eligible_source_orders", ascending=False)
    )
    default_name = opportunities.iloc[0]["source_product"]
    selected_name = st.selectbox(
        "Starting product",
        opportunities["source_product"],
        index=0,
        help="Select a product to see complete next-order product names and values in the chart hover.",
    )
    source_id = opportunities.loc[opportunities["source_product"] == selected_name, "source_product_id"].iloc[0]
    max_support = int(transitions.loc[transitions["source_product_id"] == source_id, "unique_customers"].max())
    adaptive = min(max(1, int(np.sqrt(max(max_support, 1)))), max(max_support, 1))
    minimum = st.number_input("Minimum supporting customers", 1, max(max_support, 1), adaptive)
    shown = transitions[
        (transitions["source_product_id"] == source_id)
        & (transitions["unique_customers"] >= minimum)
    ].nlargest(10, "next_order_share").sort_values("next_order_share")
    if shown.empty:
        empty_state("No next-product pattern meets this support level. Lower the minimum or choose another product.")
    else:
        st.plotly_chart(
            bar(
                shown, "next_order_share", "next_product",
                f"What do customers buy after {selected_name}?",
                hover_data=["next_order_occurrences", "unique_customers", "median_days"],
                percent=True,
            ),
            width="stretch", config=PLOT_CONFIG,
        )
        chart_note("The percentage uses source orders containing the selected product that had a later observed order.")
        leader = shown.iloc[-1]
        if leader["unique_customers"] < 5:
            st.warning("Low sample: the leading recommendation is supported by fewer than five unique customers.")
        recommendation = shown.sort_values("next_order_share", ascending=False).copy()
        recommendation["Suggested business use"] = np.select(
            [recommendation["median_days"].le(7), recommendation["median_days"].le(30)],
            ["Thank-you page recommendation", "Post-purchase email"],
            default="Account dashboard recommendation",
        )
        display = recommendation.rename(columns={
            "next_product": "Next product", "next_order_occurrences": "Observed next orders",
            "unique_customers": "Unique customers", "next_order_share": "% of observed next orders",
            "median_days": "Median days",
        })
        st.dataframe(
            display[["Next product", "Observed next orders", "Unique customers", "% of observed next orders", "Median days", "Suggested business use"]],
            hide_index=True, width="stretch",
            column_config={
                "Next product": st.column_config.TextColumn(width="large"),
                "% of observed next orders": st.column_config.NumberColumn(format="%.1f%%"),
                "Suggested business use": st.column_config.TextColumn(width="large"),
            },
        )
    st.warning(
        "These patterns describe what happened in the available data. They do not prove that recommending one product causes customers to buy the other product."
    )
    if not shown.empty:
        st.subheader("Business Insight")
        insight_card(
            f"{leader['next_product']} appeared in {leader['next_order_share']:.1%} of {int(leader['eligible_source_orders'])} eligible next orders, across {int(leader['unique_customers'])} customers.",
            "This is the strongest observed follow-up product for the selected source product within the current support filter.",
            f"Test {leader['next_product']} as a cautious follow-up recommendation for this customer group.",
        )

    st.subheader("Also bought in the same order")
    same = same_order_pairs(data, source_id).head(10).sort_values("share")
    if same.empty:
        empty_state("No other products appear in the same orders as this product.")
    else:
        st.plotly_chart(
            bar(same, "share", "product_name", f"What is bought with {selected_name}?", hover_data=["co_order_count"], percent=True),
            width="stretch", config=PLOT_CONFIG,
        )
        chart_note("Same-order patterns support bundle or checkout tests; next-order patterns support later follow-up.")
    with st.expander("How this is calculated"):
        st.write(
            "Orders are sorted by customer, date, and order ID. Each product in one order is paired once "
            "with each product in that customer's next distinct order. For example, if order 1 contains A "
            "and B and order 2 contains C, the transitions are A→C and B→C."
        )
    if not same.empty:
        top_same = same.iloc[-1]
        selected_order_count = round(
            top_same["co_order_count"] / top_same["share"]
        ) if top_same["share"] else 0
        st.subheader("Business Insight")
        insight_card(
            f"{top_same['product_name']} appeared with {selected_name} in {int(top_same['co_order_count'])} of {selected_order_count} source-product orders ({top_same['share']:.1%}).",
            "This same-order association may be useful for a bundle or checkout test, but it does not establish causation.",
            f"Test {top_same['product_name']} as a clearly optional add-on and measure conversion against a control.",
        )


def entry_products(data, customers, entry):
    page_intro(
        "Entry Products & Customer Value",
        "Which first-order products bring in customers who later repeat or become more valuable?",
    )
    st.info("When a first order contains multiple products, the customer is credited to each entry product. Customer counts should not be added together.")
    if entry.empty:
        empty_state("No usable first-order product records are available.")
        return
    maximum = max(1, int(entry["customers_acquired"].max()))
    support = st.slider("Minimum entry customers", 1, maximum, min(3, maximum))
    shown = entry[entry["customers_acquired"] >= support].copy()
    if shown.empty:
        empty_state("No products meet this minimum. Lower the filter.")
        return
    metrics = st.columns(4)
    common = shown.nlargest(1, "customers_acquired").iloc[0]
    repeat_leader = shown.nlargest(1, "repeat_rate").iloc[0]
    value_leader = shown.nlargest(1, "average_lifetime_revenue").iloc[0]
    follow_leader = shown.nlargest(1, "average_follow_on_revenue").iloc[0]
    with metrics[0]:
        metric_card(
            "Most common entry",
            common["product_name"],
            f"{int(common['customers_acquired'])} customers",
        )
    with metrics[1]:
        metric_card(
            "Highest repeat rate",
            repeat_leader["product_name"],
            f"{repeat_leader['repeat_rate']:.1%}",
        )
    with metrics[2]:
        metric_card(
            "Highest average value",
            value_leader["product_name"],
            format_amount(value_leader["average_lifetime_revenue"]),
            tooltip=(
                f"Highest average value: {value_leader['product_name']} — "
                f"{format_amount(value_leader['average_lifetime_revenue'])}"
            ),
        )
    with metrics[3]:
        metric_card(
            "Highest follow-on value",
            follow_leader["product_name"],
            format_amount(follow_leader["average_follow_on_revenue"]),
            tooltip=(
                f"Highest follow-on value: {follow_leader['product_name']} — "
                f"{format_amount(follow_leader['average_follow_on_revenue'])}"
            ),
        )
    volume = shown.nlargest(12, "customers_acquired").sort_values("customers_acquired")
    st.plotly_chart(bar(volume, "customers_acquired", "product_name", "Which products bring in the most new customers?", hover_data=["repeat_rate", "average_lifetime_revenue"]), width="stretch", config=PLOT_CONFIG)
    chart_note("Longer bars mean more unique customers had the product in their first order.")
    label_to_column = {
        "Repeat rate": "repeat_rate", "Average lifetime revenue": "average_lifetime_revenue",
        "Median lifetime revenue": "median_lifetime_revenue", "Average follow-on revenue": "average_follow_on_revenue",
        "Average number of orders": "average_number_of_orders",
    }
    metric_label = st.selectbox(
        "Value measure",
        list(label_to_column),
        help="Select the customer-value measure used to rank the full product names below.",
    )
    metric = label_to_column[metric_label]
    value_chart = shown.nlargest(12, metric).sort_values(metric)
    st.plotly_chart(bar(value_chart, metric, "product_name", "How valuable are customers entering through each product?", percent=metric == "repeat_rate"), width="stretch", config=PLOT_CONFIG)
    chart_note("This compares later customer outcomes associated with each first-order product; it does not establish causation.")
    ranking_options = {
        "Repeat rate": "repeat_rate",
        "Average lifetime revenue": "average_lifetime_revenue",
        "Customers acquired": "customers_acquired",
    }
    ranking_label = st.selectbox(
        "Entry product ranking metric",
        list(ranking_options),
        help="Select a metric; hover over a bar to see the complete product name and supporting values.",
    )
    ranking_metric = ranking_options[ranking_label]
    ranking = shown.nlargest(12, ranking_metric).sort_values(ranking_metric)
    st.plotly_chart(
        bar(
            ranking,
            ranking_metric,
            "product_name",
            f"Which entry products rank highest by {ranking_label.lower()}?",
            hover_data=["customers_acquired", "repeat_rate", "average_lifetime_revenue"],
            percent=ranking_metric == "repeat_rate",
        ),
        width="stretch",
        config=PLOT_CONFIG,
    )
    chart_note(
        "Longer bars mean a higher value for the selected ranking metric. Hover to see the complete product name and supporting values."
    )
    ranking_leader = shown.nlargest(1, ranking_metric).iloc[0]
    ranking_value = (
        f"{ranking_leader[ranking_metric]:.1%}"
        if ranking_metric == "repeat_rate"
        else (
            format_amount(ranking_leader[ranking_metric])
            if ranking_metric == "average_lifetime_revenue"
            else format_number(ranking_leader[ranking_metric])
        )
    )
    st.subheader("Business Insight")
    insight_card(
        f"{ranking_leader['product_name']} ranks highest by {ranking_label.lower()} at {ranking_value}, among products meeting the {support}-customer support filter.",
        "This observed entry-product association can help prioritise which offers deserve closer testing.",
        "Test the leading entry product with a measured acquisition or follow-up offer rather than assuming it causes the later outcome.",
    )
    st.subheader("Customer lifetime revenue")
    left, right = st.columns(2)
    with left:
        fig = px.histogram(customers, x="lifetime_revenue", nbins=20, title="How is customer lifetime revenue distributed?", color_discrete_sequence=["#0F8B8D"])
        fig.update_layout(plot_bgcolor="white", paper_bgcolor="white", showlegend=False)
        st.plotly_chart(fig, width="stretch", config=PLOT_CONFIG)
    with right:
        top = customers.nlargest(10, "lifetime_revenue").sort_values("lifetime_revenue")
        st.plotly_chart(bar(top, "lifetime_revenue", "display_name", "Top customers by lifetime revenue"), width="stretch", config=PLOT_CONFIG)
    top_ten_percent = customers.nlargest(max(1, int(np.ceil(len(customers) * .10))), "lifetime_revenue")
    concentration = safe_divide(top_ten_percent["lifetime_revenue"].sum(), customers["lifetime_revenue"].sum())
    st.subheader("Business Insight")
    insight_card(
        f"The top 10% of purchasing customers generate {concentration:.1%} of observed customer revenue.",
        "Revenue concentration makes the experience of high-value customers commercially important within this dataset.",
        "Monitor retention and service quality for high-value accounts while avoiding reliance on a small customer group.",
    )


def quality_page(data):
    page_intro("Data Quality", "Which data issues could affect how confidently the dashboard can be used?")
    checks, missing, reconciliation = data_quality(data)
    dates = data["valid_orders"]["order_date"]

    important_checks = {
        "Duplicate primary key",
        "Missing customer reference",
        "Missing order reference",
        "Missing product reference",
        "Invalid order date",
        "Invalid registration date",
        "Order before registration",
        "Item price differs from product price",
        "Order total differs from item sum",
    }
    quality_summary = checks[checks["Check"].isin(important_checks)].copy()
    missing_count = int(missing["Missing values"].sum()) if not missing.empty else 0
    quality_summary = pd.concat(
        [
            pd.DataFrame(
                [{
                    "Check": "Missing values",
                    "Table": "All tables",
                    "Severity": "Review" if missing_count else "Good",
                    "Records affected": missing_count,
                    "Plain-English explanation": "Required or descriptive fields are blank.",
                }]
            ),
            quality_summary,
        ],
        ignore_index=True,
    )

    why_it_matters = {
        "Missing values": "Missing fields can prevent records from being matched or included.",
        "Duplicate primary key": "Duplicate IDs can double-count records or make joins ambiguous.",
        "Missing customer reference": "These orders cannot be linked to a known customer.",
        "Missing order reference": "These items cannot be linked to an order.",
        "Missing product reference": "These items cannot be linked to a known product.",
        "Invalid order date": "These orders cannot be placed correctly on time charts.",
        "Invalid registration date": "Customer timing comparisons may be unreliable.",
        "Order before registration": "The customer timeline is inconsistent, so acquisition and timing analysis may be misleading.",
        "Item price differs from product price": "This may reflect discounts, price changes, or a data issue.",
        "Order total differs from item sum": "Customer and product revenue may not reconcile.",
    }

    quality_summary["Why it matters"] = quality_summary["Check"].map(why_it_matters)
    handling_labels = {
        "Missing values": "Excluded from this calculation",
        "Duplicate primary key": "Kept but flagged for review",
        "Missing customer reference": "Could not be joined",
        "Missing order reference": "Could not be joined",
        "Missing product reference": "Could not be joined",
        "Invalid order date": "Excluded from this calculation",
        "Invalid registration date": "Excluded from this calculation",
        "Order before registration": "Kept but flagged for review",
        "Item price differs from product price": "Used as-is",
        "Order total differs from item sum": "Recalculated from order items",
    }
    analysis_treatment = {
        "Missing values": "A row is excluded only from calculations that require its missing field; its other usable fields remain.",
        "Duplicate primary key": "Raw rows remain visible. Distinct-order metrics avoid duplicate order counts, while duplicate item lines remain flagged because they could affect item revenue.",
        "Missing customer reference": "The order remains in order totals, but customer details could not be joined.",
        "Missing order reference": "The item stays in the raw table but is excluded from order-based product and sequence calculations.",
        "Missing product reference": "The item can retain its item revenue, but product name, category, and catalogue price could not be joined.",
        "Invalid order date": "The row is excluded from valid-order, time, customer-summary, and next-order calculations.",
        "Invalid registration date": "Order and revenue metrics remain; registration-timing calculations exclude the invalid date.",
        "Order before registration": "The order is included in order and revenue metrics and is flagged here; no date was changed automatically.",
        "Item price differs from product price": "Product revenue uses the observed order-item unit price. The catalogue-price difference is kept for review.",
        "Order total differs from item sum": "Customer revenue uses the recorded order total; product revenue is recalculated from quantity × order-item unit price.",
    }
    has_affected_records = quality_summary["Records affected"].gt(0)
    quality_summary["Handling"] = np.where(
        has_affected_records,
        quality_summary["Check"].map(handling_labels),
        "Used as-is",
    )
    quality_summary["What the dashboard did"] = np.where(
        has_affected_records,
        quality_summary["Check"].map(analysis_treatment),
        "No affected records were found, so no exclusion or adjustment was needed.",
    )
    quality_summary = quality_summary.rename(
        columns={"Check": "What is wrong", "Records affected": "Affected records"}
    ).sort_values(["Affected records", "Severity"], ascending=[False, True])

    issue_count = int(quality_summary["Affected records"].gt(0).sum())
    affected_total = int(quality_summary["Affected records"].sum())
    metrics = st.columns(4)
    for col, label, value in [
        (metrics[0], "Checks needing attention", issue_count),
        (metrics[1], "Affected findings", affected_total),
        (metrics[2], "Valid order period", f"{dates.min():%b %Y}–{dates.max():%b %Y}"),
        (metrics[3], "Tables checked", 4),
    ]:
        with col:
            metric_card(label, value, tooltip=f"{label}: {value}")

    st.dataframe(
        quality_summary[
            [
                "What is wrong",
                "Table",
                "Affected records",
                "Why it matters",
                "Handling",
                "What the dashboard did",
            ]
        ],
        hide_index=True,
        width="stretch",
        column_config={
            "What is wrong": st.column_config.TextColumn(width="medium"),
            "Why it matters": st.column_config.TextColumn(width="large"),
            "Handling": st.column_config.TextColumn(width="medium"),
            "What the dashboard did": st.column_config.TextColumn(width="large"),
        },
    )

    affected = quality_summary[
        quality_summary["Affected records"] > 0
    ].sort_values("Affected records")
    if not affected.empty:
        st.plotly_chart(
            bar(
                affected,
                "Affected records",
                "What is wrong",
                "Which data-quality findings affect the most records?",
            ),
            width="stretch",
            config=PLOT_CONFIG,
        )
        chart_note(
            "Longer bars mean more affected findings. The same record may appear in more than one check."
        )

    total_difference_count = int(reconciliation["absolute_difference"].gt(0.01).sum())
    if total_difference_count:
        with st.expander(f"Review the {total_difference_count} largest order-total differences"):
            st.caption("Only differences above the 0.01 tolerance are shown.")
            st.dataframe(
                reconciliation[reconciliation["absolute_difference"].gt(0.01)]
                .nlargest(20, "absolute_difference"),
                hide_index=True,
                width="stretch",
            )
    if not affected.empty:
        top_issue = affected.iloc[-1]
        recommended_quality_action = {
            "Order before registration": "Confirm whether the registration date or order date is incorrect before using registration-timing results.",
            "Invalid order date": "Correct or recover the order dates before relying on time-based analysis.",
            "Invalid registration date": "Correct the registration dates before using registration-timing analysis.",
            "Duplicate primary key": "Confirm the correct row for each duplicated ID before refreshing the dashboard.",
            "Missing customer reference": "Restore the missing customer relationship where possible.",
            "Missing order reference": "Restore the missing order relationship before using the item in order-based analysis.",
            "Missing product reference": "Restore the missing product relationship or document the item as an unknown product.",
            "Item price differs from product price": "Confirm whether the difference is an intended discount or historical price.",
            "Order total differs from item sum": "Confirm discounts, tax, or other adjustments before changing either total.",
            "Missing values": "Complete required fields where possible, then refresh the affected calculations.",
        }.get(
            top_issue["What is wrong"],
            "Review the affected source records before relying on this analysis.",
        )
        st.subheader("Business Insight")
        insight_card(
            f"{top_issue['What is wrong']} is the largest highlighted issue, affecting {int(top_issue['Affected records'])} findings.",
            str(top_issue["Why it matters"]),
            recommended_quality_action,
        )


def summary_page(data, customers, products, entry):
    page_intro("Summary & Download", "What should be highlighted in the assignment submission and interview?")
    repeat_rate = customers["customer_type"].eq("Repeat").mean()
    repeat_revenue_share = safe_divide(customers.loc[customers["customer_type"] == "Repeat", "lifetime_revenue"].sum(), customers["lifetime_revenue"].sum())
    top_product = products.nlargest(1, "distinct_orders").iloc[0]
    entry_leader = entry.nlargest(1, "customers_acquired").iloc[0] if not entry.empty else None
    dates = data["valid_orders"]["order_date"]

    chart_options = [
        "Cross-Sell: What Customers Buy Next",
        "Entry Products & Customer Value",
    ]
    st.subheader("Choose charts for the PDF")
    selected_pdf_charts = st.multiselect(
        "Charts to include",
        chart_options,
        default=chart_options,
        help="Both charts are included by default. Remove a chart here only when you do not want it in the downloaded PDF.",
    )

    _, pdf_transitions = next_order_transitions(data)
    cross_sell_text = "No usable next-order product transitions were available."
    cross_sell_chart = None
    if not pdf_transitions.empty:
        source_options = (
            pdf_transitions.groupby(["source_product_id", "source_product"])["eligible_source_orders"]
            .max()
            .reset_index()
            .sort_values("eligible_source_orders", ascending=False)
        )
        selected_source_name = st.selectbox(
            "Cross-sell starting product for the PDF",
            source_options["source_product"],
            help="The PDF will include the next-order results for this product.",
        )
        selected_source_id = source_options.loc[
            source_options["source_product"] == selected_source_name,
            "source_product_id",
        ].iloc[0]
        selected_transitions = pdf_transitions[
            pdf_transitions["source_product_id"] == selected_source_id
        ].sort_values("next_order_share", ascending=False)
        if not selected_transitions.empty:
            cross_leader = selected_transitions.iloc[0]
            cross_sell_text = (
                f"- Starting product: {selected_source_name}.\n"
                f"- {cross_leader['next_product']} is the leading observed next product, appearing in "
                f"{cross_leader['next_order_share']:.1%} of {int(cross_leader['eligible_source_orders'])} "
                f"eligible next orders across {int(cross_leader['unique_customers'])} customers.\n"
                f"- The median observed wait was {cross_leader['median_days']:.0f} days."
            )
            cross_chart_data = selected_transitions.head(8)
            cross_sell_chart = {
                "title": f"What is bought after {selected_source_name}?",
                "subtitle": (
                    "Share of eligible observed next orders. "
                    f"Source-order opportunities: {int(cross_leader['eligible_source_orders'])}."
                ),
                "labels": cross_chart_data["next_product"].tolist(),
                "values": cross_chart_data["next_order_share"].fillna(0).tolist(),
                "format": "percent",
            }

    entry_metric_options = {
        "Repeat rate": ("repeat_rate", "percent"),
        "Average lifetime revenue": ("average_lifetime_revenue", "amount"),
        "Customers acquired": ("customers_acquired", "number"),
    }
    selected_entry_metric = st.selectbox(
        "Entry-product metric for the PDF",
        list(entry_metric_options),
        help="The downloaded Entry Products chart will rank products using this measure.",
    )
    entry_metric, entry_format = entry_metric_options[selected_entry_metric]
    entry_chart = None
    entry_section_text = "No usable entry-product records were available."
    if not entry.empty:
        entry_value_leader = entry.nlargest(1, entry_metric).iloc[0]
        entry_value = (
            f"{entry_value_leader[entry_metric]:.1%}"
            if entry_format == "percent"
            else (
                format_amount(entry_value_leader[entry_metric])
                if entry_format == "amount"
                else format_number(entry_value_leader[entry_metric])
            )
        )
        entry_section_text = (
            f"- {entry_leader['product_name']} is the most common entry product, appearing in the "
            f"first orders of {int(entry_leader['customers_acquired'])} customers.\n"
            f"- {entry_value_leader['product_name']} ranks highest by "
            f"{selected_entry_metric.lower()} at {entry_value}.\n"
            "- Entry-product relationships are observed associations and do not establish causation."
        )
        entry_chart_data = entry.nlargest(8, entry_metric)
        entry_chart = {
            "title": f"Entry products ranked by {selected_entry_metric.lower()}",
            "subtitle": (
                "A first order may contain multiple products, so customer counts across products can overlap."
            ),
            "labels": entry_chart_data["product_name"].tolist(),
            "values": entry_chart_data[entry_metric].fillna(0).tolist(),
            "format": entry_format,
        }

    recommendation = "Test a timed second-purchase campaign that pairs the most common entry products with observed next-order products."
    report = f"""# Legal Desk customer insights

**Data period:** {dates.min():%d %B %Y} to {dates.max():%d %B %Y}
**Tables:** {len(data['customers']):,} customers, {len(data['orders']):,} orders, {len(data['order_items']):,} order items, and {len(data['products']):,} products.

## Business questions
1. What do customers buy in their next order?
2. Which entry products are associated with valuable customers?

## Key insights
- {repeat_rate:.1%} of purchasing customers are repeat customers; they generate {repeat_revenue_share:.1%} of observed customer revenue.
- {top_product['product_name']} appears in the most distinct orders ({int(top_product['distinct_orders'])}).

## Cross-Sell: What Customers Buy Next
{cross_sell_text}

## Entry Products & Customer Value
{entry_section_text}

## Recommendation
{recommendation}

## Method
Orders are counted by distinct order ID. Customer revenue uses `Orders.total_amount`; product revenue uses quantity × order-item unit price. Next-order products are based on consecutive orders for each customer.

## Limitations
This snapshot has no refunds, cancellations, marketing cost, product margin, or confirmed currency. Customers near the final date have less time to repeat. Associations do not prove causation.

## Useful additional data
GA4 traffic and funnel events; campaign and channel; acquisition cost; refunds and cancellations; discounts and vouchers; product margin; country or market; support contacts; product-page and checkout behaviour.
"""
    st.markdown(report)
    selected_chart_data = []
    if chart_options[0] in selected_pdf_charts and cross_sell_chart:
        selected_chart_data.append(cross_sell_chart)
    if chart_options[1] in selected_pdf_charts and entry_chart:
        selected_chart_data.append(entry_chart)
    report_pdf = build_pdf_report(report, selected_chart_data)
    st.download_button(
        "Download report with selected charts as PDF",
        report_pdf,
        "legal_desk_customer_insights.pdf",
        "application/pdf",
    )
    st.subheader("Charts to capture for the assignment")
    for item in [
        "Weekly/monthly order trend", "Product frequency versus revenue", "Top 10 customers",
        "Purchase weekday/month pattern", "Cross-sell next-product chart",
        "Entry-product chart", "Data-quality summary",
    ]:
        st.checkbox(item, key=f"check_{item}")


def main():
    try:
        with st.spinner("Loading the public Google Sheet..."):
            raw, source = load_raw_data()
            data = prepare_data(raw)
            customers, products, entry = build_analytics(data)
    except Exception as error:
        st.error(
            "The public Google Sheet could not be loaded.\n\n"
            f"URL: {XLSX_URL}\n\nTechnical error: {error}\n\n"
            "Confirm that the sheet is publicly readable and try Refresh."
        )
        st.stop()
    page = sidebar(data, source)
    if page == "Required Visualizations":
        executive(data, customers, products)
    elif page == "Cross-Sell: What Customers Buy Next":
        cross_sell(data, products)
    elif page == "Entry Products & Customer Value":
        entry_products(data, customers, entry)
    elif page == "Data Quality":
        quality_page(data)
    else:
        summary_page(data, customers, products, entry)


if __name__ == "__main__":
    main()
