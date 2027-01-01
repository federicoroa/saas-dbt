-- SaaS portfolio synthetic raw data bootstrap (BigQuery Standard SQL).
-- All records are fictional. Fixed cohorts and deterministic values; no RAND().
-- Non-destructive: existing tables are never replaced. Run on an empty raw dataset.
-- If rerunning against a partially populated dataset, inspect existing schemas/data first.
-- Snapshot: 2026-12-31. Change snapshot dates consistently for a newer scenario.
-- BigQuery project and dataset match the existing dbt staging sources.

CREATE TABLE IF NOT EXISTS `warm-melody-330414.saas_dbt_portfolio_raw.raw_customers` AS
WITH ids AS (SELECT id FROM UNNEST(GENERATE_ARRAY(1, 2000)) AS id)
SELECT
  FORMAT('C%05d', id) AS customer_id,
  FORMAT('Synthetic Company %05d', id) AS company_name,
  ['technology','healthcare','retail','finance','education'][OFFSET(MOD(id,5))] AS industry,
  ['US','UK','Argentina','Canada','Germany','Australia'][OFFSET(MOD(DIV(id,5),6))] AS country,
  ['1-50','51-250','251-1000','1001+'][OFFSET(MOD(DIV(id,7),4))] AS employee_band,
  DATE_ADD(DATE '2023-01-01', INTERVAL MOD(id*17,36) MONTH) AS signup_date,
  ['starter','professional','enterprise'][OFFSET(MOD(id,3))] AS plan_tier,
  MOD(id,10) NOT IN (2,9) AS is_active
FROM ids;

CREATE TABLE IF NOT EXISTS `warm-melody-330414.saas_dbt_portfolio_raw.raw_subscriptions` AS
WITH base AS (
  SELECT *,
    CAST(SUBSTR(customer_id,2) AS INT64) AS id,
    CASE plan_tier WHEN 'starter' THEN 79
      WHEN 'professional' THEN 299 ELSE 1299 END AS base_mrr
  FROM `warm-melody-330414.saas_dbt_portfolio_raw.raw_customers`
), first_contract AS (
  SELECT *,
    DATE_ADD(signup_date, INTERVAL 6 MONTH) AS change_month,
    MOD(id,10) AS scenario
  FROM base
), contracts AS (
  SELECT
    CONCAT(customer_id,'-S1') AS subscription_id, customer_id,
    plan_tier AS plan_name, 'monthly' AS billing_cycle,
    CASE WHEN scenario = 9 THEN 'trial'
         WHEN scenario IN (0,1,2,3,4) THEN 'canceled'
         ELSE 'active' END AS status,
    CAST(IF(scenario=9,0,base_mrr + MOD(id,31)) AS NUMERIC) AS mrr,
    signup_date AS start_date,
    CASE WHEN scenario=9 THEN DATE_ADD(signup_date, INTERVAL 14 DAY)
         WHEN scenario IN (0,1,2,3,4) THEN DATE_SUB(change_month, INTERVAL 1 DAY)
         ELSE NULL END AS end_date
  FROM first_contract
  UNION ALL
  SELECT
    CONCAT(customer_id,'-S2'), customer_id, plan_tier, 'monthly', 'active',
    CAST(ROUND((base_mrr + MOD(id,31)) *
      CASE scenario WHEN 0 THEN 1.5 WHEN 1 THEN 0.7
        WHEN 3 THEN 1.1 ELSE 1.25 END,2) AS NUMERIC),
    CASE WHEN scenario=3 THEN DATE_ADD(change_month, INTERVAL 2 MONTH)
         ELSE change_month END,
    CAST(NULL AS DATE)
  FROM first_contract
  WHERE scenario IN (0,1,3,4)
)
SELECT * FROM contracts;

CREATE TABLE IF NOT EXISTS `warm-melody-330414.saas_dbt_portfolio_raw.raw_payments` AS
SELECT CONCAT(subscription_id,'-',FORMAT_DATE('%Y%m',pay_month)) AS payment_id,
  subscription_id, customer_id, pay_month AS payment_date, mrr AS amount,
  'USD' AS currency,
  ['card','bank_transfer'][OFFSET(MOD(CAST(SUBSTR(customer_id,2) AS INT64),2))] AS payment_method,
  IF(MOD(CAST(SUBSTR(customer_id,2) AS INT64)+EXTRACT(MONTH FROM pay_month),47)=0,
    'failed','paid') AS status
FROM `warm-melody-330414.saas_dbt_portfolio_raw.raw_subscriptions`
CROSS JOIN UNNEST(GENERATE_DATE_ARRAY(start_date,
  LEAST(COALESCE(end_date,DATE '2026-12-31'),DATE '2026-12-31'), INTERVAL 1 MONTH)) AS pay_month
WHERE status != 'trial' AND mrr > 0;

CREATE TABLE IF NOT EXISTS `warm-melody-330414.saas_dbt_portfolio_raw.raw_usage` AS
WITH events AS (
  SELECT customer_id, d AS event_date, feature_name,
    CAST(SUBSTR(customer_id,2) AS INT64) AS id
  FROM `warm-melody-330414.saas_dbt_portfolio_raw.raw_subscriptions`
  CROSS JOIN UNNEST(GENERATE_DATE_ARRAY(start_date,
    LEAST(COALESCE(end_date,DATE '2026-12-31'),DATE '2026-12-31'), INTERVAL 7 DAY)) AS d
  CROSS JOIN UNNEST(['core_workspace','reporting','automation','ai_assistant']) AS feature_name
  WHERE status != 'trial'
    AND (feature_name = 'core_workspace'
      OR MOD(CAST(SUBSTR(customer_id,2) AS INT64)+EXTRACT(DAYOFYEAR FROM d)
        + LENGTH(feature_name),5)<3)
    AND (feature_name != 'ai_assistant' OR d >= DATE '2025-01-01')
)
SELECT
  ROW_NUMBER() OVER (ORDER BY customer_id,event_date,feature_name) AS usage_id,
  customer_id, event_date, feature_name,
  1 + MOD(id*7+EXTRACT(DAYOFYEAR FROM event_date)+LENGTH(feature_name)*3,90) AS usage_count,
  30 + MOD(id*31+EXTRACT(DAYOFYEAR FROM event_date)*13+LENGTH(feature_name)*37,7200) AS duration_seconds
FROM events;

CREATE TABLE IF NOT EXISTS `warm-melody-330414.saas_dbt_portfolio_raw.raw_support_tickets` AS
WITH tickets AS (
  SELECT customer_id, signup_date, ticket_num,
    CAST(SUBSTR(customer_id,2) AS INT64) AS id
  FROM `warm-melody-330414.saas_dbt_portfolio_raw.raw_customers`
  CROSS JOIN UNNEST(GENERATE_ARRAY(1,MOD(CAST(SUBSTR(customer_id,2) AS INT64),6))) AS ticket_num
), dated AS (
  SELECT *, DATE_ADD(signup_date,INTERVAL MOD(id*11+ticket_num*73,
    DATE_DIFF(DATE '2026-12-31',signup_date,DAY)+1) DAY) AS created_date
  FROM tickets
), resolved AS (
  SELECT *, DATE_ADD(created_date, INTERVAL 1+MOD(id+ticket_num,7) DAY) AS resolution
  FROM dated
)
SELECT
  CONCAT(customer_id,'-T',CAST(ticket_num AS STRING)) AS ticket_id,
  customer_id,
  ['low','medium','high','urgent'][OFFSET(MOD(id+ticket_num,4))] AS priority,
  ['billing','technical','how_to','account'][OFFSET(MOD(DIV(id,3)+ticket_num,4))] AS category,
  IF(resolution>DATE '2026-12-31','open','closed') AS status,
  created_date,
  IF(resolution>DATE '2026-12-31',NULL,resolution) AS resolved_date,
  IF(resolution>DATE '2026-12-31',NULL,CAST(1+MOD(id+ticket_num,5) AS NUMERIC)) AS csat_score
FROM resolved;

-- Inventory (metadata only). Counts are intentionally not hardcoded.
SELECT table_name, table_type
FROM `warm-melody-330414.saas_dbt_portfolio_raw.INFORMATION_SCHEMA.TABLES`
ORDER BY table_name;
