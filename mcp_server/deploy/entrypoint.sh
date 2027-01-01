#!/usr/bin/env bash
set -euo pipefail
cd /app
dbt parse --profiles-dir "$DBT_PROFILES_DIR"
exec python mcp_server/server.py
