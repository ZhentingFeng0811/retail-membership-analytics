-- Project: Retail Membership Behavior & CRM Operations
-- Engine : DuckDB
-- This script is intentionally idempotent: re-running rebuilds every layer.

SET threads = 4;
SET preserve_insertion_order = false;

CREATE OR REPLACE SCHEMA staging;
CREATE OR REPLACE SCHEMA intermediate;
CREATE OR REPLACE SCHEMA marts;
CREATE OR REPLACE SCHEMA audit;
