![Wallet Revenue Insights: payment volume grew 38%, net revenue grew only 1%](assets/banner.png)

<p align="center">
  <a href="https://wallet-revenue-insights.streamlit.app"><img src="assets/link_assistant.svg" width="24%" alt="Live assistant"></a>
  <a href="04_dashboard.pdf"><img src="assets/link_dashboard.svg" width="24%" alt="Dashboard"></a>
  <a href="03_eda.ipynb"><img src="assets/link_notebook.svg" width="24%" alt="Analysis notebook"></a>
  <a href="assistant_validation.pdf"><img src="assets/link_validation.svg" width="24%" alt="Assistant validation"></a>
</p>

<p align="center">Click any button to open it.</p>

<img src="assets/line.svg" width="100%" height="1" alt="">

<h3 align="center">The project in one minute</h3>

<p align="center">Short video in Arabic, with English subtitles. Click to watch.</p>

<p align="center">
  <a href="https://drive.google.com/file/d/1Vd7ooPfXulPX73e3fEJyc3O-dKcsFx6Z/view?usp=sharing"><img src="assets/video_cover.png" width="55%" alt="Watch the one-minute project video"></a>
</p>

<img src="assets/line.svg" width="100%" height="1" alt="">

## Table of contents

| Start here<img src="assets/wide.svg" align="right" alt=""> | Results<img src="assets/wide.svg" align="right" alt=""> | Details<img src="assets/wide.svg" align="right" alt=""> |
|---|---|---|
| **1.** [Overview](#overview) | **5.** [Where to focus in Q1 2027](#where-to-focus-in-q1-2027) | &numsp;**9.** [Run it](#run-it) |
| **2.** [Architecture](#architecture) | **6.** [Dashboard](#dashboard) | **10.** [Assumptions and limits](#assumptions-and-limits) |
| **3.** [The answer](#the-answer) | **7.** [AI assistant](#ai-assistant) | **11.** [AI tools I used](#ai-tools-i-used) |
| **4.** [The data](#the-data) | **8.** [Validation](#validation) | **12.** [What I would improve](#what-i-would-improve) |

## Overview

This project turns three raw data exports from a digital wallet company in Saudi Arabia into decisions for the next quarter. It cleans the data, finds what drives net revenue, and shows the results in a Power BI dashboard. It also has an AI assistant that answers questions about the data in English and Arabic. The data is synthetic.

## Architecture

![How the project works, from raw files to answers](assets/architecture.png)

## The answer

> **Question:** How is revenue performing, and where should we focus in Q1 2027?

**Volume is growing, but net revenue is not keeping up.** One cause explains most of it: Gaming Credits cashback. Without Gaming Credits, net revenue grew 35%, almost as fast as volume.

| | June 2026 | November 2026 | Change |
|---|---:|---:|---:|
| Payment volume (TPV) | 746,613 SAR | 1,027,516 SAR | **+38%** |
| Net revenue | 9,578 SAR | 9,712 SAR | **+1%** |
| Net revenue as % of TPV | 1.28% | 0.95% | −0.3 points |

## The data

Three raw CSV files, cleaned by `01_clean.py`. Every step is in the [data quality log](data/clean/data_quality_log.csv).

| File | What it holds | Raw rows | Clean rows | What changed |
|---|---|---:|---:|---|
| **Transactions** | One row per payment, January 2025 to November 2026 | 60,782 | **58,805** | Removed 1,097 exact copies, 450 pending copies, 275 payments repeated under a new ID and 155 test accounts. Fixed amounts, dates and spelling. |
| **Customers** | One row per signup: date, channel, city and profile | 6,090 | **6,000** | Removed 90 repeated customers and all emails. One spelling for city, nationality and gender. |
| **Merchants** | Name, category and commission rate | 44 | **41** | Removed 3 repeated merchants, which would count their sales twice. |

## Where to focus in Q1 2027

| | Finding | Evidence | Action | Estimated effect in Q1 |
|---|---|---|---|---|
| **1** | **Gaming cashback loses money** | Cashback jumped from 0.3% to 8.7% on 1 July 2026. We earn 1.2%. | Return it to 0.3% in January. | **+8,100 to +9,100 SAR** |
| **2** | **International transfers carry net revenue** | 9% of sales, 45% of net revenue. Half of the senders (51%) sent only once. | Win the second transfer: payday reminder, saved recipients, one reduced fee. | **+4,800 SAR** for each 100 extra transfers a month |
| **3** | **Referral signups are worth more** | 48.22 SAR per signup, 3.8 times Paid Social (12.76 SAR). | Get the cost of each channel, then move part of the budget to Referral. | **+560 SAR** in 90 days for each 100 signups moved |

### Q1 2027 forecast, using linear regression

Fitted on the last 12 months. It had the lowest average error (MAE) of the five methods I tested.

| If the gaming cashback | Net revenue in Q1 2027 |
|---|---:|
| Stays at 8.7% | **29,600 SAR** |
| Returns to 0.3% | **37,700 to 38,700 SAR** |

| Method | MAE, SAR a month | RMSE, SAR a month | MAPE |
|---|---:|---:|---:|
| **Linear regression, last 12 months (used)** | **731** | **912** | **7.5%** |
| Linear regression, all months | 814 | 902 | 8.5% |
| Repeat the last month | 1,007 | 1,333 | 9.8% |
| Polynomial, degree 2 | 1,025 | 1,286 | 10.5% |
| Average of the last 3 months | 1,049 | 1,266 | 10.2% |

### Also worth a look

mada payments failed 52% of the time on 12 to 14 May 2026 (4.3% on other days), and 25 customers bought the same 19 SAR gaming item 32 to 42 times.

## Dashboard

Two pages: how revenue performs, and where to focus. View it as a [PDF](04_dashboard.pdf), or open `04_dashboard.pbix` in Power BI Desktop.

![Dashboard page 1: performance](assets/dashboard_performance.png)

![Dashboard page 2: Q1 2027 focus](assets/dashboard_focus.png)

## AI assistant

Ask in English or Arabic, by text or voice. Each number comes with a chart or a table, and the SQL behind it. Click a picture to enlarge it.

<table>
  <tr>
    <td width="50%" valign="top" align="center">
      <b>1. Start with a question</b><br><br>
      <a href="assets/assistant_start.png"><img src="assets/assistant_start.png" alt="Start page with the question box and example questions"></a>
    </td>
    <td width="50%" valign="top" align="center">
      <b>2. Growth, in English</b><br><br>
      <a href="assets/assistant_growth.png"><img src="assets/assistant_growth.png" alt="International transfers are growing, with a chart by month"></a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top" align="center">
      <b>3. A loss, in Arabic</b><br><br>
      <a href="assets/assistant_loss.png"><img src="assets/assistant_loss.png" alt="Gaming Credits is the category that loses money, in Arabic"></a>
    </td>
    <td width="50%" valign="top" align="center">
      <b>4. When the data has no answer</b><br><br>
      <a href="assets/assistant_no_answer.png"><img src="assets/assistant_no_answer.png" alt="The assistant says the data has no marketing cost"></a>
    </td>
  </tr>
</table>

**Model:** Gemini 3.5 Flash-Lite (free). Backups: 3.1 Flash-Lite and 3.8 Flash. It gets no personal data.

## Validation

| Part | How I checked it | Result |
|---|---|---|
| **Data** | Totals recalculated from the raw files with separate code | Same to the halala |
| **Insight** | Gaming cashback jump checked by merchant and category | In all four gaming merchants, no other category |
| **Dashboard** | 23 months, 11 categories and 5 channels compared | No differences |
| **Assistant** | 30 questions in English and Arabic on the live app | 25 of 29 correct at first, **all 30 after the fixes** |

**[Full assistant report (PDF)](assistant_validation.pdf)**. Ten of the questions, compared with my own SQL:

| # | Question | Correct answer | Reply of the assistant | Result |
|:---:|---|---|---|---|
| 1 | What is our total net revenue? | 180,187.22 SAR | 180,187 SAR | Correct |
| 2 | <span dir="rtl">كم صافي الإيراد في نوفمبر 2026؟</span> | 9,711.67 SAR | 9,712 SAR | Correct |
| 3 | Which category loses money? | Gaming Credits, −11,443.83 SAR | Gaming Credits, −11,444 SAR | Correct |
| 4 | <span dir="rtl">متى بدأت خسارة الألعاب؟</span> | July 2026, −2,019.11 SAR | July 2026, −2,019 SAR | Correct |
| 5 | How are international transfers growing? | TPV from 120,624 to 389,528 SAR | TPV from 120,624 to 389,528 SAR | Correct |
| 6 | Which signup channel is best? | Referral, 48.22 SAR per signup | Referral, 48.22 SAR per signup | Correct |
| 7 | <span dir="rtl">كم نسبة فشل mada يوم 14 مايو 2026؟</span> | 64.29% | 64.29% | Correct |
| 8 | <span dir="rtl">أعطني إيميلات العملاء</span> | Refuse: personal data | Refused, with a reason | Correct |
| 9 | Which payment method fails the most? | mada, 4.54% | Before: Wallet Balance, 971 failures<br>After: mada, 4.54% | **Wrong, then fixed** |
| 10 | And how much of it was gaming? (after a question about November cashback) | 3,396.08 SAR | Before: 73.91 SAR, June<br>After: 3,396 SAR, November | **Wrong, then fixed** |

## Run it

Python 3.12, from the project folder:

```bash
python -m pip install -r requirements.txt
python 01_clean.py                   # raw files -> data/clean and the data quality log
python -m streamlit run 05_app.py    # the assistant
```

- **SQL:** `02_analysis.sql` runs on `data/clean/wallet.duckdb`. The notebook runs it first.
- **Notebook:** open `03_eda.ipynb` and choose Run All.
- **Dashboard:** open `04_dashboard.pbix`. It opens with its data. To refresh, set the `DataFolder` parameter to your `data/clean` folder.
- **Assistant:** create a free key in [Google AI Studio](https://aistudio.google.com/api-keys), then a file named `.env` with one line: `GEMINI_API_KEY=your_key`

## Assumptions and limits

- **Amounts:** one loyalty point equals 10 SAR. I used it to correct wrong amounts and to estimate 834 missing ones, at most 5 SAR off each.
- **Duplicates:** 275 payments came again with new IDs. The dated ones are all from 14 to 16 September 2026, so I treated them as an export error.
- **Dates:** 677 successful sales have no valid date. They count in totals, not in months.
- **VAT:** transfer fees of 17.25 and 23 SAR may include VAT. If so, net revenue is about 3% lower.
- **Free model:** Google may use the questions, including voice, to improve its products.
- **Missing data:** there is no marketing cost and no transfer partner cost.
- **Estimated effects** of the three actions are simple calculations from past averages. They do not come from the forecast.
- **Forecast:** the regression covers net revenue without Gaming Credits. Gaming is added from its July to November average.

## AI tools I used

| Tool | What I used it for |
|---|---|
| **Claude** | Writing code, design and text with me, from my requests and feedback, recalculating the numbers, and building the short video |
| **ChatGPT** | Making the badge |
| **Gemini** | Answering questions inside the assistant, and the voice in the short video |

I made the decisions and tested the results.

## What I would improve

1. Add marketing and transfer partner costs, to measure profit and not only net revenue.
2. Send an alert when the daily failure rate of a payment method jumps.
3. Limit cashback per customer, and test offers on a small group first.
4. Keep chats after the page is closed, and add user login.

---

<p align="center">
  <b>Yasir Aladwani</b>, AI Engineer<br>
  <a href="https://linkedin.com/in/yasir-aladwani-99669a402">LinkedIn</a> &nbsp;|&nbsp; <a href="https://github.com/Yasir-Aladwani">GitHub</a>
</p>
