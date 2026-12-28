-- Step 2: SQL analysis (DuckDB). Amounts are in SAR.
-- Sales without a valid date are in the totals, but not in monthly or 2026 results.

-- One table of successful sales with their net revenue. All queries use it.
CREATE OR REPLACE VIEW sales AS
SELECT t.*,
       m.merchant_name,
       t.transaction_fee + t.product_amount * m.mdr_rate - t.cashback AS net_revenue
FROM transactions t
JOIN merchants m ON t.merchant_id = m.merchant_id
WHERE t.transaction_status = 'Successful';


-- Q1. Monthly TPV and net revenue, June to November 2026
SELECT strftime(transaction_datetime, '%Y-%m') AS month,
       ROUND(SUM(product_amount))              AS tpv,
       ROUND(SUM(net_revenue))                 AS net_revenue
FROM sales
WHERE transaction_datetime >= '2026-06-01'
GROUP BY month
ORDER BY month;


-- Q2. TPV and net revenue by product category
SELECT product_category,
       ROUND(SUM(product_amount)) AS tpv,
       ROUND(SUM(net_revenue))    AS net_revenue
FROM sales
GROUP BY product_category
ORDER BY net_revenue DESC;


-- Q3. Top 3 merchants by net revenue in each category, 2026
-- RANK is the window function. QUALIFY filters on its result.
SELECT product_category,
       RANK() OVER (PARTITION BY product_category ORDER BY SUM(net_revenue) DESC) AS position,
       merchant_name,
       ROUND(SUM(net_revenue)) AS net_revenue
FROM sales
WHERE year(transaction_datetime) = 2026
GROUP BY product_category, merchant_name
QUALIFY position <= 3
ORDER BY product_category, position;


-- Q4. Signups, active customers and net revenue per signup, by channel
-- Active = at least one successful sale. LEFT JOIN keeps customers who never bought.
SELECT c.signup_channel,
       COUNT(DISTINCT c.user_id)                                  AS signups,
       COUNT(DISTINCT s.user_id)                                  AS active_customers,
       ROUND(SUM(s.net_revenue) / COUNT(DISTINCT c.user_id), 2)   AS net_revenue_per_signup
FROM customers c
LEFT JOIN sales s ON c.user_id = s.user_id
GROUP BY c.signup_channel
ORDER BY net_revenue_per_signup DESC;


-- Q5. The 5 worst days by failure rate for a payment method (at least 10 attempts)
-- Attempts = all payments, whatever their status.
SELECT CAST(transaction_datetime AS DATE)                                AS day,
       payment_method,
       COUNT(*)                                                          AS attempts,
       COUNT_IF(transaction_status = 'Failed')                           AS failed,
       ROUND(100 * COUNT_IF(transaction_status = 'Failed') / COUNT(*), 1) AS failure_rate_pct
FROM transactions
WHERE transaction_datetime IS NOT NULL
  AND payment_method <> 'Unknown'
GROUP BY day, payment_method
HAVING COUNT(*) >= 10
ORDER BY failure_rate_pct DESC
LIMIT 5;
