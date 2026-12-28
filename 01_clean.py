# Step 1: clean the raw files.   Run with:  python 01_clean.py
# Reads data/raw (never changed) and saves the clean tables in data/clean.
import os

import duckdb
import numpy as np
import pandas as pd

log = []  # data quality log: one line per problem


def note(table, issue, rows, action, why):
    log.append([table, issue, int(rows), action, why])


def read(name):  # everything is read as text, so nothing is changed silently
    return pd.read_csv(f"data/raw/{name}.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")


def to_date(text, format_1, format_2):  # the files mix two date formats
    date = pd.to_datetime(text, format=format_1, errors="coerce")
    return date.fillna(pd.to_datetime(text, format=format_2, errors="coerce"))


# ---------- 1. MERCHANTS ----------
m = read("merchants")
note("merchants", "Merchant listed twice", m.duplicated("merchant_id").sum(), "Kept one row",
     "Joining both rows would double this merchant's sales")
m["merchant_name"] = m["merchant_name"].str.strip()
m = m.sort_values("merchant_name", key=lambda name: name.str.isupper())  # "Jahez" before "JAHEZ"
m = m.drop_duplicates("merchant_id").sort_values("merchant_id")
m["mdr_rate"] = m["mdr_rate"].astype(float)
m["onboarding_date"] = pd.to_datetime(m["onboarding_date"], format="%Y-%m-%d")

# ---------- 2. CUSTOMERS ----------
SPELLING = {
    "city": {"Ruh": "Riyadh", "الرياض": "Riyadh", "Jiddah": "Jeddah", "جدة": "Jeddah",
             "Ad Dammam": "Dammam", "الدمام": "Dammam"},
    "nationality": {"Ksa": "Saudi", "Egypt": "Egyptian", "India": "Indian", "Pakistan": "Pakistani"},
    "gender": {"M": "Male", "F": "Female"},
}
c = read("customers")
note("customers", "Customer listed twice", c.duplicated("user_id").sum(), "Kept one row",
     "The copies differ only in how the city is written")
c = c.drop_duplicates("user_id")
c = c.drop(columns="email")  # personal data, not needed

for column, fixes in SPELLING.items():
    clean = c[column].str.strip().str.title().replace(fixes)
    note("customers", f"{column} written in different ways", (clean != c[column]).sum(), "One spelling",
         f"{c[column].nunique()} spellings became {clean.nunique()} values")
    c[column] = clean

note("customers", "Empty signup_channel", (c["signup_channel"] == "").sum(), "Set to 'Unknown'",
     "Guessing would bias the channel comparison")
c["signup_channel"] = c["signup_channel"].replace("", "Unknown")

birth_year = c["birth_year"].astype(int)
real = birth_year.between(1930, 2010)
note("customers", "Impossible birth_year (0, 1900, 2024)", (~real).sum(), "Set to empty", "Not real ages")
c["birth_year"] = birth_year.where(real).astype("Int64")

note("customers", "Date written as DD/MM/YYYY", c["signup_date"].str.contains("/").sum(), "One date format",
     "Both formats are clear")
c["signup_date"] = to_date(c["signup_date"], "%Y-%m-%d", "%d/%m/%Y")

# ---------- 3. TRANSACTIONS: spelling and empty values ----------
t = read("wallet_transactions")

clean = t["product_category"].str.replace("3", "e").str.split().str.join(" ").str.title()  # "Trav3l" -> "Travel"
note("transactions", "product_category written in different ways", (clean != t["product_category"]).sum(),
     "One spelling", f"{t['product_category'].nunique()} spellings became {clean.nunique()} values")
t["product_category"] = clean

clean = t["transaction_status"].str.strip().str.title().replace({"Success": "Successful", "Declined": "Failed"})
note("transactions", "transaction_status written in different ways", (clean != t["transaction_status"]).sum(),
     "One spelling", "Otherwise some real sales would be missed")
t["transaction_status"] = clean

empty = t["merchant_id"] == ""
merchant_ids = dict(zip(m["merchant_name"].str.lower(), m["merchant_id"]))
t.loc[empty, "merchant_id"] = t["merchant_name"].str.strip().str.lower().map(merchant_ids)
note("transactions", "Empty merchant_id", empty.sum(), "Filled using merchant_name",
     "Without the ID there is no commission rate")
t = t.drop(columns="merchant_name")  # the clean name is in the merchants table

for column in ["payment_method", "location"]:
    note("transactions", f"Empty {column}", (t[column] == "").sum(), "Set to 'Unknown'", "The sale is still valid")
    t[column] = t[column].replace("", "Unknown")

# ---------- 4. TRANSACTIONS: rows to remove ----------
rows = t["user_id"].str.startswith("TEST")
note("transactions", "Test accounts", rows.sum(), "Removed", "Not real customers")
t = t[~rows]

rows = t.duplicated()
note("transactions", "Exact copy of another row", rows.sum(), "Removed", "Exported twice")
t = t[~rows]

rows = t.duplicated("transaction_id", keep=False) & (t["transaction_status"] == "Pending")
note("transactions", "Same ID as Pending and Successful", rows.sum(), "Removed the Pending row",
     "One payment that was completed later")
t = t[~rows]

rows = t.duplicated(t.columns.drop("transaction_id"))
note("transactions", "Same payment under a new ID", rows.sum(), "Removed",
     "Every other column is identical, and the dated copies are all on 14-16 Sep 2026: an export error")
t = t[~rows].copy()

# ---------- 5. TRANSACTIONS: amounts ----------
# Every successful sale earns 1 loyalty point per 10 SAR, so points show the real size of the sale.
t["loyalty_points"] = t["loyalty_points"].astype(int)
t["transaction_fee"] = t["transaction_fee"].astype(float)
t["cashback"] = t["cashback"].astype(float)
points = t["loyalty_points"]
sold = t["transaction_status"] == "Successful"
t["amount_source"] = "As reported"

text = t["product_amount"]
note("transactions", "Amount has text ('SAR 48.19')", text.str.contains("SAR").sum(), "Removed the text",
     "Needed for calculations")
note("transactions", "Amount has a comma ('1,040.41')", text.str.contains(",").sum(), "Removed the comma",
     "Needed for calculations")
amount = pd.to_numeric(text.str.replace("SAR", "").str.replace(",", ""), errors="coerce")

rows = amount < 0
note("transactions", "Negative amount", rows.sum(), "Made positive",
     "Points match the positive value, and refunds have their own status")
amount = amount.abs()
t.loc[rows, "amount_source"] = "Sign fixed"

rows = amount.isna() | (amount == 9999999)
note("transactions", "No real amount (empty or 9,999,999), successful", (rows & sold).sum(),
     "Estimated as points x 10 + 5", "At most 5 SAR away from the real amount")
note("transactions", "No real amount, not successful", (rows & ~sold).sum(), "Left empty", "No effect on revenue")
amount[rows] = np.nan
amount[rows & sold] = points * 10 + 5
t.loc[rows, "amount_source"] = "Missing"
t.loc[rows & sold, "amount_source"] = "Estimated"

rows = sold & (points != amount // 10)  # points do not match: the amount is 100 times too large
amount[rows] = amount / 100
largest_sale = t["product_category"].map(amount[sold].groupby(t["product_category"]).max())
rows_not_sold = ~sold & (amount > 2 * largest_sale)  # no points here, so compare with the largest real sale
amount[rows_not_sold] = amount / 100
rows = rows | rows_not_sold
note("transactions", "Amount 100 times too large", rows.sum(), "Divided by 100",
     "Halalas saved as riyals; after dividing, the points match")
t.loc[rows, "amount_source"] = "Divided by 100"
t["product_amount"] = amount.round(2)

# ---------- 6. TRANSACTIONS: dates ----------
text = t["transaction_datetime"]
date = to_date(text, "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M")
note("transactions", "Date written as DD/MM/YYYY", text.str.match(r"\d\d/").sum(), "One date format",
     "The second number is never above 12, so it is the month")
note("transactions", "Date is 'N/A'", (text == "N/A").sum(), "Set to empty, row kept",
     "Counted in totals, not in monthly results")
rows = date >= "2026-12-01"
note("transactions", "Date in 2029", rows.sum(), "Set to empty, row kept", "The data ends in November 2026")
t["transaction_datetime"] = date.mask(rows)

note("transactions", "user_id not in customers", (~t["user_id"].isin(c["user_id"])).sum(), "Kept",
     "Real sales, but not used in customer results")

# ---------- 7. CHECKS: the script stops here if something is wrong ----------
sales = t[t["transaction_status"] == "Successful"]
assert t["transaction_id"].is_unique
assert t["merchant_id"].isin(m["merchant_id"]).all()
assert (sales["product_amount"] // 10 == sales["loyalty_points"]).all()

# ---------- 8. SAVE ----------
os.makedirs("data/clean", exist_ok=True)
quality_log = pd.DataFrame(log, columns=["table", "issue", "rows", "action", "why"])
tables = {"merchants": m, "customers": c, "transactions": t, "data_quality_log": quality_log}

db = duckdb.connect("data/clean/wallet.duckdb")
for name, table_data in tables.items():
    table_data.to_csv(f"data/clean/{name}.csv", index=False, encoding="utf-8-sig")
    db.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM table_data")
    print(name, len(table_data))
db.close()
