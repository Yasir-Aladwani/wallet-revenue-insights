# Step 5: data assistant.   Run with:  streamlit run 05_app.py
# Gemini writes the SQL and the sentence. DuckDB calculates every number.
import base64
import html
import re
from pathlib import Path
from typing import Literal

import altair as alt
import duckdb
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from google import genai
from pydantic import BaseModel

MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]  # all free; the next one is used when one is busy
MAX_ROWS = 100  # rows sent to the model and shown on the page
SKY, CORAL, BLUE = "#5CB8F2", "#FF7F5C", "#5A78C9"
ARABIC_MONTHS = "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()


# ---------- 1. DATA ----------
@st.cache_resource
def load_data():
    """Copy the clean data into memory, without personal fields. The real files are never touched."""
    db = duckdb.connect()
    db.execute("ATTACH 'data/clean/wallet.duckdb' AS w (READ_ONLY)")
    db.execute("""
        CREATE TABLE customers AS  -- a random number replaces user_id
        SELECT ROW_NUMBER() OVER (ORDER BY HASH(user_id)) AS customer_no, user_id,
               signup_date::DATE AS signup_date, signup_channel, city
        FROM w.customers;

        CREATE TABLE payments AS  -- every attempt, whatever its status
        SELECT t.transaction_datetime::DATE AS date, STRFTIME(t.transaction_datetime, '%Y-%m') AS month,
               t.transaction_status AS status, t.product_category, m.merchant_name, t.product_amount AS amount,
               t.payment_method, t.device_type, t.location, t.transaction_fee, t.cashback,
               t.product_amount * m.mdr_rate AS mdr_revenue, c.customer_no, c.signup_channel, c.city
        FROM w.transactions t
        JOIN w.merchants m USING (merchant_id)
        LEFT JOIN customers c USING (user_id);

        CREATE TABLE sales AS  -- successful payments only, with net revenue
        SELECT * EXCLUDE (status), transaction_fee + mdr_revenue - cashback AS net_revenue
        FROM payments WHERE status = 'Successful';

        CREATE OR REPLACE TABLE customers AS  -- customers who never bought have 0
        SELECT c.* EXCLUDE (user_id), COUNT(s.customer_no) AS total_sales, COALESCE(SUM(s.net_revenue), 0) AS total_net_revenue
        FROM customers c LEFT JOIN sales s USING (customer_no) GROUP BY ALL;

        DETACH w;
        SET enable_external_access = false;  -- from here, SQL cannot open any file
    """)
    return db


def run_sql(sql):
    """Run one SELECT. Anything else is refused."""
    statements = duckdb.extract_statements(sql)
    if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
        raise PermissionError("Only one SELECT is allowed")
    return load_data().cursor().execute(sql).df().head(MAX_ROWS)


@st.cache_data
def describe_data():
    """Tables, columns and possible values. This is all the model knows about the data."""
    text = ""
    for table in ["sales", "payments", "customers"]:
        text += f"\nTable {table}\n"
        for column, kind in run_sql(f"SELECT column_name, column_type FROM (DESCRIBE {table})").values:
            values = run_sql(f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL ORDER BY 1")[column]
            few = kind == "VARCHAR" and len(values) < 50
            text += f"- {column} ({kind})" + (f": {', '.join(values)}" if few else "") + "\n"
    return text


# ---------- 2. MODEL ----------
class Plan(BaseModel):
    question: str
    can_answer: bool
    chart: str
    focus: str
    sql: str
    reason: str


class Answer(BaseModel):
    headline: str
    insight: str
    is_loss: bool
    unit: Literal["SAR", "%", "count"]
    chart_title: str
    highlight: str


PLAN_RULES = """You turn questions about a Saudi digital wallet company into one DuckDB SELECT.
{data}
Meaning of the words
- sales has successful payments only. Use it for revenue, TPV, sales, cashback and customers who bought.
- payments has every attempt. Use it only for failures, refunds and statuses. Failure rate = Failed / all attempts.
- To say which one fails the most or the least, compare the failure rate in %, never the number of failures.
- "Most used" means the number of payments: COUNT(*), not the amount.
- TPV or volume = SUM(amount). Net revenue = SUM(net_revenue). Commission = mdr_revenue. Amounts are in SAR.
- customers has every signup, also those who never bought. To compare signup channels (best, worst), use net revenue per signup:
  SELECT signup_channel, ROUND(AVG(total_net_revenue), 2) AS net_revenue_per_signup FROM customers
  WHERE signup_channel <> 'Unknown' GROUP BY 1 ORDER BY 2 DESC. Never join customers with sales for it.
- The data covers January 2025 to November 2026. Rows without a date have an empty date and month.
Rules for the SQL
- Calculate everything in SQL, also percentages and differences. Round to 2 decimals.
- Every answer has a chart, so do not return one number alone. First column: the name or the month.
  Second column: the number. Add a third column only if the user asks for two numbers.
- One month: return the 6 months that end with it, sorted by month. Example for TPV in November 2026:
  SELECT month, ROUND(SUM(amount), 2) AS tpv FROM sales WHERE month BETWEEN '2026-06' AND '2026-11' GROUP BY month ORDER BY month
- One category, channel, city or payment method: return all of them with the same filters, the largest first.
  Also for the best, the worst or the one that loses money: no LIMIT 1 and no filter on the winner.
- When something started or changed: return all the months, with month IS NOT NULL.
- No month in the question means the whole period, not the last month.
- A total, also "how many": return the groups that make it up, and the total in a last column named total. Example for total TPV:
  SELECT product_category, ROUND(SUM(amount), 2) AS tpv, ROUND(SUM(SUM(amount)) OVER (), 2) AS total FROM sales GROUP BY 1 ORDER BY 2 DESC
  Example for how many failed: SELECT payment_method, COUNT(*) AS failed, SUM(COUNT(*)) OVER () AS total
  FROM payments WHERE status = 'Failed' GROUP BY 1 ORDER BY 2 DESC
- Leave out signup_channel 'Unknown' when you compare channels.
- A follow-up keeps the filters of the earlier SQL (category, channel, month) unless the user changes them.
  "It", "same month" or "عليها" mean what the earlier question was about.
Rules for the other fields
- question: the user's question in the user's language. If it is a recording, write what was said.
- can_answer: false if the data does not have it, if it is not about this data, if it asks for personal details
  of customers, or if it asks to change or delete data. Then leave sql empty.
- chart: before you write the SQL, say which months or groups the chart compares.
- focus: the value of the first column that the question is about, copied from the data, such as 2026-11 or mada.
  A follow-up keeps the month of the earlier question. Empty for a total, a comparison, or when the result decides (best, worst, started).
- reason: only when can_answer is false. In the user's language, say in one or two short sentences what is
  missing, and suggest a close question that the data can answer."""

ANSWER_RULES = """You explain a query result to a business user, in the language of the question.
- headline: the answer in one short sentence. Put **two stars** around the key number with its unit.
- insight: one short sentence about another row of the result. Do not repeat the headline.
- Use only numbers that are in the result. Do not calculate new ones. You may round them.
- Write numbers like 11,444 SAR, or 11,444 ريال in Arabic. Always use the digits 0-9. No decimals from 1,000 up.
  Below 1,000 keep the decimals of the result, such as 12.76 SAR.
- No full stop at the end of the headline.
- Do not guess reasons that the result does not show.
- Write the year with every month, such as November 2026.
- Name the category, channel or merchant in the headline if the SQL filters on one.
- For growth, the headline gives the first and the last month with their numbers. Highlight the last month.
- When something started, highlight the first month and name it in the headline.
- In Arabic, write TPV as إجمالي المدفوعات (TPV).
- Always call net_revenue "net revenue" (صافي الإيراد), also when the user says revenue, total revenue or إجمالي الإيرادات.
- Keep the names of categories, channels and merchants as they are, also in Arabic.
- If the question is about one month or name, the headline is about that row only. If the result has a total and the question
  asks for it, the headline is about the total.
- For counts, write what is counted, such as **2,413** failed transactions. Never write the word "count".
- unit: the unit of the numbers.
- is_loss: true if the key number is a loss or a decrease.
- chart_title: what the numbers show and their unit, in the language of the question.
- highlight: the value in the first column that the headline is about, copied exactly."""


@st.cache_resource
def gemini():
    load_dotenv()  # reads GEMINI_API_KEY from .env
    return genai.Client(http_options={"timeout": 20_000, "retry_options": {"attempts": 1}})  # 20 seconds at most for each model


def ask_model(rules, content, shape):
    for model in MODELS:
        try:
            reply = gemini().interactions.create(
                model=model, system_instruction=rules, input=content, store=False,
                generation_config={"thinking_level": "low"},
                response_format={"type": "text", "mime_type": "application/json", "schema": shape.model_json_schema()})
            print("Answered by:", model)
            return shape.model_validate_json(reply.output_text)
        except Exception as error:
            print("Error:", model, ascii(error))
            if model == MODELS[-1]:
                raise


def numbers_are_real(text, result, known):
    """True if every number in the text is in the result, or in the question or the SQL."""
    cells = [abs(float(v)) for v in result.select_dtypes("number").to_numpy().ravel() if pd.notna(v)]
    for number in re.findall(r"\d[\d,]*\.?\d*", text):
        value = float(number.replace(",", ""))
        rounded = any(abs(value - cell) <= max(0.5, cell * 0.005) for cell in cells)
        if not rounded and value != len(result) and number.strip(",.") not in known:
            return False
    return True


def is_chart(result):
    """One column of names or months, and one column of numbers."""
    result = result.drop(columns="total", errors="ignore")
    numbers = result.select_dtypes("number").columns
    return len(result.columns) == 2 and list(numbers) == [result.columns[1]] and 2 <= len(result) <= 31


def compare(result, reply, arabic, focus):
    """The code, not the model, finds the row of the headline and compares it with another row."""
    names, values = result.iloc[:, 0].astype(str).tolist(), result.iloc[:, 1].tolist()

    def numbers_in(text):
        return [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*\.?\d*", text)]

    def same(value, number):
        return abs(abs(value) - number) <= 0.51 * (abs(value) >= 1000) + 0.006

    def label(i):  # the name and the number of a row, as the user reads them
        name, unit = names[i], {"SAR": " ريال" if arabic else " SAR", "%": "%", "count": ""}[reply.unit]
        if re.fullmatch(r"\d{4}-\d\d", name):
            month = pd.Timestamp(name)
            name = f"{ARABIC_MONTHS[month.month - 1]} {month.year}" if arabic else f"{month:%B %Y}"
        return name, f"{values[i] + 1e-6:,.{0 if abs(values[i]) >= 1000 or reply.unit == 'count' else 2}f}{unit}"

    if focus in names and pd.notna(values[names.index(focus)]):  # the user asked about this row
        reply.highlight = focus
        if not any(same(values[names.index(focus)], n) for n in numbers_in(reply.headline)):  # the headline is about another row
            reply.headline = "{}: **{}**".format(*label(names.index(focus)))
    shown = numbers_in(" ".join(re.findall(r"\*\*(.+?)\*\*", reply.headline)))[-1:]  # the key number of the headline
    total = "total" in result and bool(shown) and same(result["total"].iloc[0], shown[0])
    rows = [i for i, v in enumerate(values) if shown and same(v, shown[0])]
    row = names.index(reply.highlight) if reply.highlight in names else None
    if total:  # the headline is about the total: name the largest group
        largest = max(range(len(values)), key=lambda i: values[i])
        reply.is_loss = bool(result["total"].iloc[0] < 0)
        reply.highlight, reply.insight = names[largest], ("الأكبر: {} ({})." if arabic else "Largest: {} ({}).").format(*label(largest))
        return
    if row not in rows:
        row = rows[0] if rows else row
    reply.insight = ""
    if row is None or pd.isna(values[row]):
        return
    reply.highlight, value = names[row], values[row]
    if reply.unit != "%":
        reply.is_loss = value < 0
    if re.fullmatch(r"\d{4}-\d\d", names[row]):  # a month: the row before it
        other = row - 1 if row else 1
    else:  # a name: the next one in the ranking
        order = sorted((i for i, v in enumerate(values) if pd.notna(v)), key=lambda i: -values[i])
        place = order.index(row)
        other = order[place - 1] if place == len(order) - 1 else order[place + 1]
    if pd.isna(values[other]) or any(same(values[other], n) for n in numbers_in(reply.headline)):
        return  # nothing to compare with, or the headline already says it
    word = ("أعلى من", "أقل من", "مثل") if arabic else ("Higher than", "Lower than", "The same as")
    word = word[0] if value > values[other] else word[1] if value < values[other] else word[2]
    reply.insight = "{} {} ({}).".format(word, *label(other))


def answer(question, audio=None):
    """Question -> SQL -> result -> sentence."""
    answered = [h for h in current_chat() if "sql" in h]  # a failed question has nothing to remember
    earlier = "\n".join(f"Q: {h['question']}\nSQL: {h['sql']}" for h in answered[-4:])
    content = [{"type": "text", "text": f"Earlier questions:\n{earlier}\n\nNew question: {question or '(recording)'}"}]
    if audio:
        content.append({"type": "audio", "mime_type": "audio/wav", "data": base64.b64encode(audio).decode()})
    rules = PLAN_RULES.format(data=describe_data())
    plan = None
    for _ in range(2):  # a second try if the SQL fails, or if there is nothing to compare with
        new = ask_model(rules, content, Plan)
        if not new.can_answer:
            if plan is None:
                return {"question": new.question, "headline": "", "insight": new.reason}
            break
        try:
            result, plan = run_sql(new.sql), new
            if len(result) > 1:
                result = result[result.iloc[:, 0].notna()].copy()  # leave out the row without a date or a name
            if len(result) > 1:
                break
            hint = f"It returns {len(result)} rows. Return the other months or groups too, so the user can compare."
        except duckdb.Error as error:
            problem, hint = error, f"It failed: {error}"
        content.append({"type": "text", "text": f"Your SQL:\n{new.sql}\n{hint}"})
    if plan is None:
        raise problem
    for column in result.select_dtypes("datetime"):
        result[column] = result[column].dt.strftime("%Y-%m-%d")
    if len(result.columns) > 1 and pd.api.types.is_integer_dtype(result.dtypes.iloc[0]):
        result = result.astype({result.columns[0]: str})  # a year is a name, not an amount
    if result.empty:
        return {"question": plan.question, "headline": "", "insight":
                "ما فيه بيانات تطابق السؤال." if is_arabic(plan.question) else "No data matches this question."}

    focus = plan.focus if plan.focus in plan.question + plan.sql else ""  # not a guess of the model
    text = f"Question: {plan.question}\nThe question is about: {focus or 'the whole result'}\nSQL: {plan.sql}\nResult:\n{result.to_csv(index=False)}"
    reply = ask_model(ANSWER_RULES, text, Answer)
    known = plan.question + plan.sql + " ".join(map(str, result.select_dtypes(exclude="number").to_numpy().ravel()))
    if not numbers_are_real(reply.insight, result, known):
        reply.insight = ""
    if not numbers_are_real(reply.headline, result, known):
        reply.headline = reply.chart_title
    reply.headline = re.sub(r"\d{1,3}(,\d{3})+\.\d+", lambda n: f"{float(n[0].replace(',', '')) + 1e-6:,.0f}", reply.headline)
    if is_arabic(plan.question):
        reply.headline, reply.chart_title = reply.headline.replace("SAR", "ريال"), reply.chart_title.replace("SAR", "ريال")
    if is_chart(result):
        compare(result, reply, is_arabic(plan.question), focus)
    return {**reply.model_dump(), "question": plan.question, "sql": plan.sql, "result": result}


# ---------- 3. PAGE ----------
# The drawing behind the start page. The words TPV, NET and GAP are replaced with the real monthly points.
LINES = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 390" preserveAspectRatio="none">
  <defs>
    <linearGradient id="gap" x2="1"><stop stop-color="#ff7f5c" stop-opacity="0"/><stop offset=".72" stop-color="#ff7f5c" stop-opacity=".25"/><stop offset="1" stop-color="#ff7f5c" stop-opacity=".75"/></linearGradient>
    <linearGradient id="fade" x2="1"><stop stop-color="#fff" stop-opacity=".05"/><stop offset=".6" stop-color="#fff" stop-opacity=".6"/><stop offset="1" stop-color="#fff"/></linearGradient>
    <mask id="soft"><rect width="1600" height="390" fill="url(#fade)"/></mask>
    <clipPath id="draw"><rect width="1600" height="390"><animate attributeName="width" from="0" to="1600" dur="1.6s" calcMode="spline" keySplines=".2 .7 .2 1" keyTimes="0;1"/></rect></clipPath>
  </defs>
  <g clip-path="url(#draw)">
    <polygon points="GAP" fill="url(#gap)"/>
    <g mask="url(#soft)" fill="none" stroke-width="4" stroke-linejoin="round" stroke-linecap="round">
      <polyline points="TPV" stroke="#1b2559" vector-effect="non-scaling-stroke"/>
      <polyline points="NET" stroke="#f0522b" vector-effect="non-scaling-stroke"/>
    </g>
  </g>
</svg>"""


def current_chat():
    return st.session_state.chats[st.session_state.open]


def is_arabic(text):
    return bool(re.search("[\u0600-\u06ff]", text))


def image(data, kind):
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}"


def revenue_lines():
    """The lines behind the start page: TPV and net revenue by month, June 2026 = 100."""
    months = run_sql("""SELECT month, SUM(amount) AS tpv, SUM(net_revenue) AS net
                        FROM sales WHERE month IS NOT NULL GROUP BY month ORDER BY month""").set_index("month")
    index = months / months.loc["2026-06"] * 100
    points = {name: [f"{i * 1450 / (len(index) - 1):.0f},{380 - (value - 45) * 3.6:.0f}"
                     for i, value in enumerate(index[name])] for name in index}
    svg = LINES.replace("TPV", " ".join(points["tpv"])).replace("NET", " ".join(points["net"]))
    svg = svg.replace("GAP", " ".join(points["tpv"] + points["net"][::-1]))
    st.html(f'<div class="lines"><img src="{image(svg.encode(), "svg+xml")}" alt="">'
            f'<span style="top:{(380 - (index.tpv.iloc[-1] - 45) * 3.6) / 3.9 - 2.5}%">TPV</span>'
            f'<span style="top:{(380 - (index.net.iloc[-1] - 45) * 3.6) / 3.9 - 2.5}%">Net revenue</span></div>')
    return index.loc["2026-11"] - 100


def show_result(result, title, highlight, i):
    """Months become columns, names become bars, one number needs no chart, the rest is a table."""
    result = result.drop(columns="total", errors="ignore")
    names, numbers = result.select_dtypes(exclude="number").columns, result.select_dtypes("number").columns
    if result.size == 1:
        return
    with st.container(key=f"tile_rtl{i}" if is_arabic(title) else f"tile{i}"):
        if not is_chart(result):
            st.html(f'<div class="tile-title">{html.escape(title)}</div>')
            result = result.rename(columns=lambda name: name.replace("_", " ").capitalize())
            decimals = {c: "{:,.0f}" if (result[c] % 1 == 0).all() else "{:,.2f}" for c in result.select_dtypes("number")}
            st.dataframe(result.style.format(decimals), hide_index=True)
            return
        x, y = names[0], numbers[0]
        data = pd.DataFrame({"x": result[x].astype(str), "y": result[y]})
        time = data.x.str.match(r"\d{4}-\d\d").all()
        best = data.index[-1] if time else data.y.idxmax()
        best = data.index[data.x == highlight][0] if highlight in data.x.values else best
        data["end"] = data.y.clip(lower=0)
        data["color"] = [CORAL if v < 0 else SKY if i == best else BLUE for i, v in data.y.items()]
        digits = 0 if data.y.abs().max() >= 1000 else 2
        many = time and len(data) > 12  # too many months for a number on each column
        data["label"] = ["" if many and i not in (best, data.index[0], data.index[-1]) else f"{v + 1e-6:,.{digits}f}".removesuffix(".00") for i, v in data.y.items()]
        axis = alt.Axis(title=None, labelColor="white", labelFontSize=13, domain=False, ticks=False, labelPadding=10,
                        labelLimit=220, labelAngle=0, labelOverlap=bool(time))
        chart, color = alt.Chart(data), alt.Color("color", scale=None)
        if time:
            data["x"] = pd.to_datetime(data.x).dt.strftime("%b %y" if data.x.str.len().max() == 7 else "%d %b")
            base, height = chart.encode(x=alt.X("x", sort=None, axis=axis)), 265
            bars = base.mark_bar(cornerRadius=4, size=min(46, 560 // len(data))).encode(y=alt.Y("y", axis=None), color=color)
            text = base.mark_text(dy=-11, color="white", fontSize=13, fontWeight=600).encode(y="end", text="label")
        else:
            base, height = chart.encode(y=alt.Y("x", sort=None, axis=axis)), 25 * len(data) + 45
            bars = base.mark_bar(cornerRadius=3, size=15).encode(x=alt.X("y", axis=None), color=color)
            text = base.mark_text(align="left", dx=8, color="white", fontSize=13, fontWeight=600).encode(x="end", text="label")
        heading = alt.Title(f"\u2067{title}\u2069" if is_arabic(title) else title, color="white", font="Inter, IBM Plex Sans Arabic, sans-serif", fontSize=16, fontWeight=600,
                            offset=18, anchor="end" if is_arabic(title) else "start", frame="bounds")
        chart = (bars + text).properties(height=height, background="#1b2559", title=heading,
                                         padding={"left": 8, "right": 16, "top": 8, "bottom": 12}).configure_view(strokeWidth=0)
        st.altair_chart(chart, theme=None, width="stretch")


def arrow(item):
    return "flat" if not item["headline"] else "down" if item["is_loss"] else "up"


def show_answer(item, i):
    no_answer = "ما أقدر أجاوب على هذا" if is_arabic(item["question"]) else "I cannot answer this"
    headline = html.escape(item["headline"] or item.get("problem", no_answer))
    headline = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", headline)
    st.html(f'<div class="text" dir="{"rtl" if is_arabic(item["question"]) else "ltr"}">'
            f'<div class="asked">{html.escape(item["question"])}</div><div class="headline {arrow(item)}">{headline}</div>'
            f'<div class="insight">{html.escape(item["insight"])}</div></div>')
    if "sql" in item:
        show_result(item["result"], item["chart_title"], item["highlight"], i)
        with st.expander("See the SQL behind this answer"):
            st.code(item["sql"], "sql", wrap_lines=True)


def explain(error, arabic):
    """A clear message for each kind of problem."""
    text = f"{type(error).__name__} {error}".lower()
    if isinstance(error, PermissionError):
        message = ("I can only read the data", "It cannot be changed or deleted from here.",
                   "أقدر أقرأ البيانات فقط", "ما ينفع تعديلها أو حذفها من هنا.")
    elif isinstance(error, duckdb.Error):
        message = ("I could not calculate this", "Please ask again in other words.",
                   "ما قدرت أحسب هذا", "اسأل مرة ثانية بصيغة مختلفة.")
    elif "429" in text:
        message = ("The free limit of Gemini is reached", "Wait a minute, then ask again.",
                   "وصلنا حد Gemini المجاني", "انتظر دقيقة ثم اسأل مرة ثانية.")
    elif "503" in text or "timeout" in text or "timed out" in text:
        message = ("Gemini is busy right now", "Wait a minute, then ask again.",
                   "Gemini عليه ضغط الآن", "انتظر دقيقة ثم اسأل مرة ثانية.")
    else:
        message = ("Something went wrong", "Check the internet and the Gemini key, then ask again.",
                   "صار خطأ", "تأكد من الإنترنت ومفتاح Gemini ثم اسأل مرة ثانية.")
    problem, insight = message[2:] if arabic else message[:2]
    return {"headline": "", "problem": problem, "insight": insight}


def ask(question="", audio=None):
    st.session_state.waiting = (question, audio)


def new_chat():
    st.session_state.chats.append([])
    st.session_state.open = len(st.session_state.chats) - 1


def question_box(hint, disabled=False):
    typed = st.chat_input(hint, accept_audio=True, disabled=disabled)
    if typed:
        ask(typed.text, typed.audio.getvalue() if typed.audio else None)
        st.rerun()


st.set_page_config("Wallet Revenue Insights", "assets/badge.png", layout="wide")
st.html(Path("assets/style.css"))
BADGE = image(Path("assets/badge.png").read_bytes(), "png")
state = st.session_state
state.setdefault("chats", [[]])  # each chat is a list of answers
state.setdefault("open", 0)
chat = current_chat()
waiting = state.pop("waiting", None)

with st.container(key="nav", horizontal=True):
    st.html(f'<div class="brand"><img src="{BADGE}" alt="">Wallet Revenue Insights</div>' if chat or waiting else "<i></i>", width="content")
    with st.container(horizontal=True, width="content"):
        if chat:
            st.button("New chat", on_click=new_chat)
        if any(state.chats):
            with st.popover(f"Your chats ({sum(map(bool, state.chats))})"):
                for i, old in reversed(list(enumerate(state.chats))):  # the newest first
                    if old:
                        st.button(old[0]["question"], key=f"chat{i}", on_click=state.update, args=({"open": i},))
        with st.popover("About the data"):
            st.write("Successful sales and payment attempts from January 2025 to November 2026, in SAR. "
                     "The assistant can only read the data, and it has no personal details of customers.")

if chat or waiting:
    st.html(f'<div class="side wallet"></div><div class="side {arrow(chat[-1]) if chat and not waiting else ""}"></div>')
    question_box("Ask a follow-up question", disabled=bool(waiting))
    with st.container(key="answer"):
        for i, item in enumerate(chat):
            show_answer(item, i)
        if waiting:
            question, audio = waiting
            st.html("<style>[data-stale=true] { display: none }</style>")  # hide the start page while the answer is prepared
            st.html(f'<div class="text" dir="auto"><div class="asked">{html.escape(question or "Voice question")}</div></div>')
            with st.spinner("Checking the data", show_time=True):
                try:
                    item = answer(question, audio)
                except Exception as error:
                    print("Error:", ascii(error))
                    item = {"question": question or "Voice question", **explain(error, is_arabic(question))}
            chat.append(item)
            st.rerun()
else:
    growth = revenue_lines()
    st.html(f'<div class="hero"><img src="{BADGE}" alt=""><h1>Wallet Revenue Insights</h1><p>June to November 2026: volume '
            f'<b>{growth.tpv:+.0f}%</b>, net revenue <b class="flat">{growth.net:+.0f}%</b>. Ask why.</p></div>')
    with st.container(key="ask"):
        question_box("Type or record a question")
    with st.container(key="examples", horizontal=True):
        for example in ["Which category loses money?", "Which signup channel is best?",
                        "How are international transfers growing?", "كم صافي الإيراد في نوفمبر 2026؟"]:
            st.button(example, on_click=ask, args=(example,))
