{{ config(materialized='table') }}
select date_day
from unnest(generate_date_array(date '2000-01-01', date_add(current_date(), interval 365 day))) as date_day
