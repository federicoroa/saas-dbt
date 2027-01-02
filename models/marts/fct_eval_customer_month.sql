-- Backward-compatible relation for existing evaluation SQL and MCP clients.
select * from {{ ref('fct_customer_month') }}
