-- Phase 3: Shared data views inside ASCEND_NATIVE_APP__PKG for Native App V2
-- Co-authored with CoCo

-- =============================================================================
-- RUN ORDER: Execute sequentially (top to bottom).
-- ROLE REQUIRED: ACCOUNTADMIN
-- PREREQUISITE: ASCEND_NATIVE_APP__PKG must exist (Phase 2).
--               ASCEND_DB Gold/Features tables must be populated.
-- =============================================================================
-- ARCHITECTURE:
--   Shared views live INSIDE the application package (ASCEND_NATIVE_APP__PKG).
--   They reference ASCEND_DB tables via REFERENCE_USAGE grant.
--   The installed app's setup.sql will create proxy views in a CORE schema
--   that read from these shared views. Streamlit queries CORE only.
--
--   Provider Account:
--     ASCEND_DB (Gold/Features) ──REFERENCE_USAGE──> ASCEND_NATIVE_APP__PKG.SHARED_DATA
--
--   Consumer Account (after install):
--     ASCEND_NATIVE_APP.CORE.V_DISRUPTIONS ──reads──> shared_data.DISRUPTIONS
--     Streamlit ──queries──> CORE.V_DISRUPTIONS
-- =============================================================================
-- REFRESH STRATEGY:
--   The shared views are live references to ASCEND_DB tables. They always
--   return the latest state of the underlying Gold/Features tables.
--   No separate refresh mechanism is needed for the views themselves.
--   Gold/Features tables are currently refreshed by manual CTAS re-runs.
-- =============================================================================

USE ROLE ACCOUNTADMIN;


-- =============================================================================
-- STEP 1: GRANT REFERENCE_USAGE ON ASCEND_DB
-- Description: Allows the application package to create views that reference
--              objects in ASCEND_DB without sharing ASCEND_DB directly.
--              This is the officially documented pattern for cross-database
--              references in Native App shared content.
-- Doc: https://docs.snowflake.com/en/developer-guide/native-apps/preparing-data-content
-- =============================================================================

GRANT REFERENCE_USAGE ON DATABASE ASCEND_DB
    TO SHARE IN APPLICATION PACKAGE ASCEND_NATIVE_APP__PKG;


-- =============================================================================
-- STEP 2: CREATE SHARED_DATA SCHEMA INSIDE THE APPLICATION PACKAGE
-- Description: Provider-facing API schema owned by the application package.
--              Contains secure views that abstract Gold/Features internals.
--              Consumers access this via proxy views in the setup script.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS ASCEND_NATIVE_APP__PKG.SHARED_DATA
    COMMENT = 'Provider-facing shared data API. Contains secure views over ASCEND_DB Gold/Features tables. Consumers access via proxy views in the CORE schema.';


-- =============================================================================
-- STEP 3: VIEW 1 — DISRUPTIONS
-- Purpose: Active disruptions with enriched supplier/material context and RAG status.
-- Source: ASCEND_DB.GOLD.DISRUPTION_DASHBOARD
-- UI Pages (via CORE proxy): Control Tower, Disruptions, SAP Integration
-- =============================================================================

CREATE OR REPLACE SECURE VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.DISRUPTIONS
    COMMENT = 'Active disruptions with supplier/material context, ML predictions, and RAG status. Source: ASCEND_DB.GOLD.DISRUPTION_DASHBOARD'
AS
SELECT
    DISRUPTION_ID,
    DISRUPTION_TYPE,
    SEVERITY,
    DISRUPTION_SEVERITY,
    STATUS,
    DETECTED_TS,
    ESTIMATED_DELAY_DAYS,
    FINANCIAL_IMPACT_USD,
    SUPPLIER_NAME,
    SUPPLIER_COUNTRY,
    MATERIAL_DESC,
    CRITICALITY,
    DAYS_OF_SUPPLY,
    ML_PREDICTED_STOCKOUT_DAYS,
    RAG_STATUS,
    CORTEX_SUMMARY,
    MART_REFRESH_TS
FROM ASCEND_DB.GOLD.DISRUPTION_DASHBOARD
;


-- =============================================================================
-- STEP 4: VIEW 2 — AI_RECOMMENDATIONS
-- Purpose: AI-generated recommendations with action status and approval tracking.
-- Source: ASCEND_DB.GOLD.AI_RECOMMENDATIONS_MART
-- UI Pages (via CORE proxy): Control Tower, AI Recommendations, Autonomous Actions
-- =============================================================================

CREATE OR REPLACE SECURE VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.AI_RECOMMENDATIONS
    COMMENT = 'AI recommendations with approval workflow and autonomous action status. Source: ASCEND_DB.GOLD.AI_RECOMMENDATIONS_MART'
AS
SELECT
    RECOMMENDATION_ID,
    DISRUPTION_ID,
    RECOMMENDATION_TYPE,
    PRIORITY,
    STATUS,
    CONFIDENCE_SCORE,
    ESTIMATED_SAVINGS_USD,
    ESTIMATED_DELAY_REDUCTION_DAYS,
    ESTIMATED_COST_PREMIUM_USD,
    NET_BENEFIT_USD,
    REASONING_SUMMARY,
    REROUTE_RECOMMENDATION,
    AI_MODEL,
    ACTION_PRIORITY,
    HUMAN_APPROVED,
    APPROVED_BY,
    CURRENT_SUPPLIER_NAME,
    RECOMMENDED_SUPPLIER_NAME,
    RECOMMENDED_SUPPLIER_RISK,
    DISRUPTION_TYPE,
    SEVERITY,
    ACTION_TYPE,
    ACTION_STATUS,
    SAP_DOCUMENT_NO,
    DELAY_SAVED_DAYS,
    VALUE_IMPACTED_USD,
    CREATED_TS,
    IS_EXPIRED,
    MART_REFRESH_TS
FROM ASCEND_DB.GOLD.AI_RECOMMENDATIONS_MART
;


-- =============================================================================
-- STEP 5: VIEW 3 — SUPPLIER_RISK
-- Purpose: Ranked supplier risk scorecard with alternate supplier options.
-- Source: ASCEND_DB.GOLD.SUPPLIER_RISK_SCORECARD
-- UI Pages (via CORE proxy): Control Tower, Suppliers
-- =============================================================================

CREATE OR REPLACE SECURE VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.SUPPLIER_RISK
    COMMENT = 'Ranked supplier risk scorecard with composite scoring and alternates. Source: ASCEND_DB.GOLD.SUPPLIER_RISK_SCORECARD'
AS
SELECT
    SUPPLIER_ID,
    SUPPLIER_NAME,
    COUNTRY,
    REGION,
    CATEGORY,
    RISK_TIER,
    COMPOSITE_RISK_SCORE,
    ON_TIME_DELIVERY_PCT,
    QUALITY_SCORE,
    LEAD_TIME_DAYS,
    LATE_DELIVERY_RATE,
    SLA_BREACH_RATE,
    DISRUPTION_COUNT_90D,
    TOTAL_FINANCIAL_IMPACT_90D,
    TOTAL_SPEND_90D,
    ACTIVE_PO_COUNT,
    ACTIVE_DISRUPTION_COUNT,
    ALT_SUPPLIER_NAME,
    ALT_SUPPLIER_COUNTRY,
    ALT_RISK_SCORE,
    ALT_LEAD_TIME_DAYS,
    ALT_ON_TIME_DELIVERY_PCT,
    RISK_RANK,
    MART_REFRESH_TS
FROM ASCEND_DB.GOLD.SUPPLIER_RISK_SCORECARD
;


-- =============================================================================
-- STEP 6: VIEW 4 — INVENTORY
-- Purpose: Inventory health metrics per material/plant.
-- Source: ASCEND_DB.FEATURES.INVENTORY_HEALTH_FEATURES
-- UI Pages (via CORE proxy): Control Tower, Inventory
-- =============================================================================

CREATE OR REPLACE SECURE VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.INVENTORY
    COMMENT = 'Inventory health metrics per material/plant. Source: ASCEND_DB.FEATURES.INVENTORY_HEALTH_FEATURES'
AS
SELECT
    MATERIAL_ID,
    PLANT_CODE,
    UNRESTRICTED_QTY,
    IN_TRANSIT_QTY,
    DAYS_OF_SUPPLY,
    INVENTORY_TURNS,
    SAFETY_STOCK_GAP,
    STOCKOUT_EXPOSURE_USD,
    MATERIAL_LEAD_TIME_DAYS,
    DEMAND_VOLATILITY,
    PRODUCTION_CRITICALITY,
    ABC_CLASS_ENC,
    CRITICALITY_ENC,
    FEATURE_TS AS MART_REFRESH_TS
FROM ASCEND_DB.FEATURES.INVENTORY_HEALTH_FEATURES
;


-- =============================================================================
-- STEP 7: VIEW 5 — LOGISTICS
-- Purpose: Shipment ML predictions merged with route/carrier delay features.
-- Source: ASCEND_DB.GOLD.SHIPMENT_DELAY_PREDICTIONS + ASCEND_DB.FEATURES.DELAY_DISRUPTION_FEATURES
-- UI Pages (via CORE proxy): Logistics
-- =============================================================================

CREATE OR REPLACE SECURE VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.LOGISTICS
    COMMENT = 'Shipment predictions merged with route/carrier features. Source: GOLD.SHIPMENT_DELAY_PREDICTIONS + FEATURES.DELAY_DISRUPTION_FEATURES'
AS
SELECT
    sp.SHIPMENT_ID,
    sp.PO_ID,
    sp.CARRIER,
    sp.TRANSPORT_MODE,
    sp.SHIPMENT_STATUS,
    sp.DELAY_DAYS,
    sp.DAYS_IN_TRANSIT,
    sp.ML_DELAY_PREDICTED,
    sp.ML_DELAY_PROBABILITY,
    sp.SUPPLIER_NAME,
    ddf.ORIGIN_PORT,
    ddf.DESTINATION_PORT,
    ddf.DELAY_PROBABILITY,
    ddf.DISRUPTION_FLAG,
    ddf.CARRIER_AVG_DELAY_DAYS,
    ddf.CARRIER_AVG_DELAY_PROB,
    ddf.ROUTE_AVG_DELAY_DAYS,
    ddf.LINKED_DISRUPTION_SEVERITY,
    ddf.DISRUPTION_TYPE,
    ddf.GEOPOLITICAL_FLAG,
    ddf.IS_EMERGENCY_PO,
    ddf.PO_VALUE_USD,
    ddf.DAYS_UNTIL_DEADLINE,
    sp.MART_REFRESH_TS
FROM ASCEND_DB.GOLD.SHIPMENT_DELAY_PREDICTIONS sp
LEFT JOIN ASCEND_DB.FEATURES.DELAY_DISRUPTION_FEATURES ddf
    ON ddf.SHIPMENT_ID = sp.SHIPMENT_ID
;


-- =============================================================================
-- STEP 8: VIEW 6 — KPI_SUMMARY
-- Purpose: Operational KPI metrics with RAG status and AI-generated alerts.
-- Source: ASCEND_DB.GOLD.KPI_OPS_SUMMARY
-- UI Pages (via CORE proxy): Control Tower, KPI Analytics
-- =============================================================================

CREATE OR REPLACE SECURE VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.KPI_SUMMARY
    COMMENT = 'Operational KPI metrics with RAG status and AI alerts. Source: ASCEND_DB.GOLD.KPI_OPS_SUMMARY'
AS
SELECT
    KPI_ID,
    KPI_NAME,
    KPI_CATEGORY,
    PERIOD_DATE,
    PERIOD_TYPE,
    PLANT_CODE,
    AIRCRAFT_TYPE,
    ACTUAL_VALUE,
    TARGET_VALUE,
    VARIANCE_PCT,
    TREND,
    RAG_STATUS,
    BENCHMARK_VALUE,
    YOY_CHANGE_PCT,
    CORTEX_KPI_ALERT_TEXT,
    SUPPLIER_NAME,
    MART_REFRESH_TS
FROM ASCEND_DB.GOLD.KPI_OPS_SUMMARY
;


-- =============================================================================
-- STEP 9: GRANT SCHEMA AND VIEWS TO APPLICATION PACKAGE SHARE
-- Description: These grants make the shared content visible to the installed app.
--              The setup script will then create proxy views in a versioned schema
--              and expose those proxy views to consumers via application roles.
-- =============================================================================

-- Grant schema usage
GRANT USAGE ON SCHEMA ASCEND_NATIVE_APP__PKG.SHARED_DATA
    TO SHARE IN APPLICATION PACKAGE ASCEND_NATIVE_APP__PKG;

-- Grant SELECT on each shared view
GRANT SELECT ON VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.DISRUPTIONS
    TO SHARE IN APPLICATION PACKAGE ASCEND_NATIVE_APP__PKG;

GRANT SELECT ON VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.AI_RECOMMENDATIONS
    TO SHARE IN APPLICATION PACKAGE ASCEND_NATIVE_APP__PKG;

GRANT SELECT ON VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.SUPPLIER_RISK
    TO SHARE IN APPLICATION PACKAGE ASCEND_NATIVE_APP__PKG;

GRANT SELECT ON VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.INVENTORY
    TO SHARE IN APPLICATION PACKAGE ASCEND_NATIVE_APP__PKG;

GRANT SELECT ON VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.LOGISTICS
    TO SHARE IN APPLICATION PACKAGE ASCEND_NATIVE_APP__PKG;

GRANT SELECT ON VIEW ASCEND_NATIVE_APP__PKG.SHARED_DATA.KPI_SUMMARY
    TO SHARE IN APPLICATION PACKAGE ASCEND_NATIVE_APP__PKG;


-- =============================================================================
-- STEP 10: VERIFICATION — Compile & Row Count Check
-- =============================================================================

-- 10a: Confirm all views exist in the package
SHOW VIEWS IN SCHEMA ASCEND_NATIVE_APP__PKG.SHARED_DATA;

-- 10b: Confirm grants on the package share
SHOW GRANTS TO SHARE IN APPLICATION PACKAGE ASCEND_NATIVE_APP__PKG;

-- 10c: Row count verification (confirms views compile and return data)
SELECT 'DISRUPTIONS' AS VIEW_NAME, COUNT(*) AS ROW_COUNT
FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.DISRUPTIONS
UNION ALL
SELECT 'AI_RECOMMENDATIONS', COUNT(*)
FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.AI_RECOMMENDATIONS
UNION ALL
SELECT 'SUPPLIER_RISK', COUNT(*)
FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.SUPPLIER_RISK
UNION ALL
SELECT 'INVENTORY', COUNT(*)
FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.INVENTORY
UNION ALL
SELECT 'LOGISTICS', COUNT(*)
FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.LOGISTICS
UNION ALL
SELECT 'KPI_SUMMARY', COUNT(*)
FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.KPI_SUMMARY
ORDER BY VIEW_NAME;

-- 10d: Row count comparison (shared vs source)
SELECT
    (SELECT COUNT(*) FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.DISRUPTIONS)        AS SHARED_COUNT,
    (SELECT COUNT(*) FROM ASCEND_DB.GOLD.DISRUPTION_DASHBOARD)                  AS SOURCE_COUNT,
    'DISRUPTIONS'                                                                AS VIEW_NAME;

SELECT
    (SELECT COUNT(*) FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.AI_RECOMMENDATIONS) AS SHARED_COUNT,
    (SELECT COUNT(*) FROM ASCEND_DB.GOLD.AI_RECOMMENDATIONS_MART)               AS SOURCE_COUNT,
    'AI_RECOMMENDATIONS'                                                         AS VIEW_NAME;

SELECT
    (SELECT COUNT(*) FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.SUPPLIER_RISK)      AS SHARED_COUNT,
    (SELECT COUNT(*) FROM ASCEND_DB.GOLD.SUPPLIER_RISK_SCORECARD)               AS SOURCE_COUNT,
    'SUPPLIER_RISK'                                                              AS VIEW_NAME;

SELECT
    (SELECT COUNT(*) FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.INVENTORY)          AS SHARED_COUNT,
    (SELECT COUNT(*) FROM ASCEND_DB.FEATURES.INVENTORY_HEALTH_FEATURES)         AS SOURCE_COUNT,
    'INVENTORY'                                                                  AS VIEW_NAME;

SELECT
    (SELECT COUNT(*) FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.LOGISTICS)          AS SHARED_COUNT,
    (SELECT COUNT(*) FROM ASCEND_DB.GOLD.SHIPMENT_DELAY_PREDICTIONS)            AS SOURCE_COUNT,
    'LOGISTICS (LEFT JOIN preserves Gold count)'                                 AS VIEW_NAME;

SELECT
    (SELECT COUNT(*) FROM ASCEND_NATIVE_APP__PKG.SHARED_DATA.KPI_SUMMARY)        AS SHARED_COUNT,
    (SELECT COUNT(*) FROM ASCEND_DB.GOLD.KPI_OPS_SUMMARY)                       AS SOURCE_COUNT,
    'KPI_SUMMARY'                                                                AS VIEW_NAME;


-- =============================================================================
-- MAPPING TABLE
-- =============================================================================
-- | Shared View           | Source Objects                                             | Streamlit Pages (via CORE proxy)                         |
-- |-----------------------|------------------------------------------------------------|----------------------------------------------------------|
-- | DISRUPTIONS           | ASCEND_DB.GOLD.DISRUPTION_DASHBOARD                        | Control Tower, Disruptions, SAP Integration              |
-- | AI_RECOMMENDATIONS    | ASCEND_DB.GOLD.AI_RECOMMENDATIONS_MART                     | Control Tower, AI Recommendations, Autonomous Actions    |
-- | SUPPLIER_RISK         | ASCEND_DB.GOLD.SUPPLIER_RISK_SCORECARD                     | Control Tower, Suppliers                                 |
-- | INVENTORY             | ASCEND_DB.FEATURES.INVENTORY_HEALTH_FEATURES               | Control Tower, Inventory                                 |
-- | LOGISTICS             | GOLD.SHIPMENT_DELAY_PREDICTIONS + FEATURES.DELAY_DISRUPTION_FEATURES | Logistics                              |
-- | KPI_SUMMARY           | ASCEND_DB.GOLD.KPI_OPS_SUMMARY                             | Control Tower, KPI Analytics                             |
-- =============================================================================


-- =============================================================================
-- ISOLATION CHECKLIST
-- =============================================================================
-- [x] Views live INSIDE ASCEND_NATIVE_APP__PKG (not in a separate database)
-- [x] REFERENCE_USAGE granted on ASCEND_DB (official cross-database pattern)
-- [x] All views are SECURE VIEW
-- [x] No SELECT * — explicit column lists only
-- [x] No data cleanup logic — raw data exposed
-- [x] No modifications to ASCEND_DB
-- [x] No data duplication — views reference source tables directly
-- [x] USAGE + SELECT granted TO SHARE IN APPLICATION PACKAGE
-- [x] setup.sql not modified (proxy views created in Phase 4)
-- [x] Streamlit not modified (rewired in Phase 6)
-- [x] ASCEND_NATIVE_APP_DB still holds the stage (unchanged)
-- [x] Follows official Snowflake Native App documentation pattern
