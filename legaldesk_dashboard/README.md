# Legal Desk Customer Insights

A simple Streamlit dashboard for the Legal Desk data-science student task. It loads the public Google Sheet directly and explains customer, product, cross-sell, retention, entry-product, and data-quality patterns in plain language.

## Business questions

- What do customers buy in their next observed order?
- How do repeat and one-time customers differ?
- Which products introduce valuable customers?
- How are orders, product popularity, revenue, and customer value distributed?

## Pages

1. Required Visualizations
2. Cross-Sell: What Customers Buy Next
3. Repeat vs One-Time Customers
4. Entry Products & Customer Value
5. Data Quality
6. Summary & Download

## Data and definitions

The app reads the `Customers`, `Orders`, `Order items`, and `Products` tabs from the [public Google Sheet](https://docs.google.com/spreadsheets/d/1XeBUCz-4OEKh-X4Ha2heUKnwSLGc0nkoJFJpXRO5hjk/edit?usp=sharing).

- Orders are counted by distinct `order_id`.
- Product frequency is distinct orders containing a product.
- Product revenue is `quantity × Order items.unit_price`.
- Customer lifetime revenue is summed from `Orders.total_amount`.
- One-time means one valid distinct order; repeat means two or more.
- Entry products are all products in a customer's first valid order.
- Next-order pairs use consecutive customer orders sorted by date and order ID.

The source does not identify a currency. Add a confirmed symbol to `CURRENCY_SYMBOL` in `ui_components.py`; until then the app displays amount values without one.

## Project structure

```text
legaldesk_dashboard/
├── app.py
├── analysis.py
├── data_utils.py
├── ui_components.py
├── requirements.txt
├── README.md
└── .streamlit/
    └── config.toml
```

## Run locally

### Easiest option on this computer

Double-click `run_dashboard.bat`, or run:

```powershell
.\run_dashboard.ps1
```

The launcher finds the available Python runtime, installs all required packages,
and starts the dashboard at <http://localhost:8501>.

### Standard Python setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

On macOS or Linux, activate with `source .venv/bin/activate`.

## Deploy later

Push this folder to GitHub, create a Streamlit Community Cloud app, select `app.py`, and deploy. The Google Sheet must remain publicly readable. No secrets are required.

## Data limitations

This is an observed snapshot. Customers near the final date have less time to repeat. The data has no refunds, cancellations, acquisition costs, margins, or confirmed currency. Product relationships are associations, not proof of causation.

## Screenshot checklist

- Weekly/monthly order trend
- Product frequency versus revenue
- Top 10 customers
- Weekday and month pattern
- Next-product cross-sell
- Repeat versus one-time
- Entry products
- Data-quality summary

## Google Sheet troubleshooting

If loading fails, open the source link in a private browser window. If access is denied, set Google Sheets sharing to “Anyone with the link can view.” The dashboard first requests the XLSX export and then tries per-tab CSV endpoints.
