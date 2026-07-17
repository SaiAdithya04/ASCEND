-- ============================================================
-- ASCEND — FEATURE ENGINEERING LAYER
-- ASCEND_DB.FEATURES
-- Run after Silver is populated.
-- All features are refreshed manually by re-running CTAS statements.
-- ============================================================
USE DATABASE ASCEND_DB;
CREATE SCHEMA IF NOT EXISTS ASCEND_DB.FEATURES;
USE SCHEMA ASCEND_DB.FEATURES;


-- ============================================================
-- 1. SUPPLIER RISK FEATURES
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.FEATURES.SUPPLIER_RISK_FEATURES AS
WITH base AS (
    SELECT
        hs.SUPPLIER_ID,
        sd.SUPPLIER_NAME,
        sd.COUNTRY,
        sd.REGION,
        sd.CATEGORY,
        sd.RISK_TIER,
        sd.RISK_SCORE,
        sd.ON_TIME_DELIVERY_PCT,
        sd.QUALITY_SCORE,
        sd.LEAD_TIME_DAYS,
        sd.IS_ACTIVE,

        -- Disruption history in last 90 days
        COUNT(DISTINCT de.DISRUPTION_ID)                            AS DISRUPTION_COUNT_90D,
        SUM(de.FINANCIAL_IMPACT_USD)                                AS TOTAL_FINANCIAL_IMPACT_90D,
        AVG(de.DISRUPTION_SEVERITY)                                 AS AVG_DISRUPTION_SEVERITY_90D,
        MAX(de.DISRUPTION_SEVERITY)                                 AS MAX_DISRUPTION_SEVERITY_90D,

        -- PO delivery performance
        COUNT(DISTINCT po.PO_ID)                                    AS PO_COUNT_90D,
        AVG(po.DELIVERY_DELAY_DAYS)                                 AS AVG_DELIVERY_DELAY_DAYS,
        SUM(CASE WHEN po.DELIVERY_DELAY_DAYS > 0 THEN 1 ELSE 0 END)
            / NULLIF(COUNT(po.PO_ID), 0)                            AS LATE_DELIVERY_RATE,
        AVG(po.DELAY_PROBABILITY)                                   AS AVG_DELAY_PROBABILITY,

        -- Contract SLA breach
        SUM(CASE
            WHEN po.DELIVERY_DELAY_DAYS > sc.SLA_LEAD_TIME_DAYS THEN 1 ELSE 0
        END) / NULLIF(COUNT(po.PO_ID), 0)                           AS SLA_BREACH_RATE,

        -- Spend concentration
        SUM(po.TOTAL_VALUE_USD)                                     AS TOTAL_SPEND_90D,

        -- Risk tier as numeric
        CASE sd.RISK_TIER
            WHEN 'CRITICAL' THEN 4
            WHEN 'HIGH'     THEN 3
            WHEN 'MEDIUM'   THEN 2
            WHEN 'LOW'      THEN 1
            ELSE 0
        END                                                         AS RISK_TIER_NUMERIC,

        CURRENT_TIMESTAMP()                                         AS FEATURE_TS

    FROM ASCEND_DB.SILVER.HUB_SUPPLIER             hs
    JOIN ASCEND_DB.SILVER.SAT_SUPPLIER_DETAILS      sd  ON hs.HK_SUPPLIER = sd.HK_SUPPLIER
                                                       AND sd.EFFECTIVE_TO IS NULL
    LEFT JOIN ASCEND_DB.BRONZE.DISRUPTION_EVENTS    de  ON de.SUPPLIER_ID = hs.SUPPLIER_ID
                                                       AND de.DETECTED_TS >= DATEADD(DAY, -90, CURRENT_TIMESTAMP())
    LEFT JOIN ASCEND_DB.BRONZE.PURCHASE_ORDERS      po  ON po.SUPPLIER_ID = hs.SUPPLIER_ID
                                                       AND po.CREATED_DATE >= DATEADD(DAY, -90, CURRENT_TIMESTAMP())
    LEFT JOIN ASCEND_DB.BRONZE.SUPPLIER_CONTRACTS   sc  ON sc.SUPPLIER_ID = hs.SUPPLIER_ID
                                                       AND sc.STATUS = 'ACTIVE'
    GROUP BY ALL
),
scored AS (
    SELECT *,
        -- Composite risk score (0–100): weighted blend
        ROUND(
            (COALESCE(RISK_SCORE, 50) * 0.25)
          + (COALESCE(AVG_DISRUPTION_SEVERITY_90D, 0) * 20 * 0.20)
          + (COALESCE(LATE_DELIVERY_RATE, 0) * 100 * 0.20)
          + (COALESCE(SLA_BREACH_RATE, 0) * 100 * 0.15)
          + (COALESCE(AVG_DELAY_PROBABILITY, 0) * 100 * 0.10)
          + (COALESCE(DISRUPTION_COUNT_90D, 0) * 2 * 0.10)
        , 2) AS COMPOSITE_RISK_SCORE
    FROM base
)
SELECT * FROM scored;


-- ============================================================
-- 2. DELAY & DISRUPTION SIGNAL FEATURES
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.FEATURES.DELAY_DISRUPTION_FEATURES AS
SELECT
    st.SHIPMENT_ID,
    st.PO_ID,
    st.CARRIER,
    st.TRANSPORT_MODE,
    st.STATUS                                                       AS SHIPMENT_STATUS,
    st.ORIGIN_PORT,
    st.DESTINATION_PORT,
    DATEDIFF(DAY, st.DEPARTURE_TS, CURRENT_TIMESTAMP())            AS DAYS_IN_TRANSIT,
    st.DELAY_DAYS,
    st.DELAY_PROBABILITY,
    st.DISRUPTION_FLAG,

    -- Historical carrier performance
    AVG(st.DELAY_DAYS) OVER (
        PARTITION BY st.CARRIER
    )                                                               AS CARRIER_AVG_DELAY_DAYS,

    AVG(st.DELAY_PROBABILITY) OVER (
        PARTITION BY st.CARRIER
    )                                                               AS CARRIER_AVG_DELAY_PROB,

    -- Route risk: same origin-destination pair
    AVG(st.DELAY_DAYS) OVER (
        PARTITION BY st.ORIGIN_PORT, st.DESTINATION_PORT
    )                                                               AS ROUTE_AVG_DELAY_DAYS,

    -- Linked disruption severity
    COALESCE(de.DISRUPTION_SEVERITY, 0)                            AS LINKED_DISRUPTION_SEVERITY,
    de.DISRUPTION_TYPE,
    de.ROOT_CAUSE,
    COALESCE(de.GEOPOLITICAL_FLAG, FALSE)                          AS GEOPOLITICAL_FLAG,

    -- PO urgency
    po.IS_EMERGENCY_PO,
    po.TOTAL_VALUE_USD                                              AS PO_VALUE_USD,
    DATEDIFF(DAY, CURRENT_TIMESTAMP(), po.REQUESTED_DELIVERY_DATE) AS DAYS_UNTIL_DEADLINE,

    -- Transport mode encoded
    CASE st.TRANSPORT_MODE
        WHEN 'AIR'    THEN 1
        WHEN 'SEA'    THEN 2
        WHEN 'RAIL'   THEN 3
        WHEN 'ROAD'   THEN 4
        ELSE 5
    END                                                             AS TRANSPORT_MODE_ENC,

    CURRENT_TIMESTAMP()                                             AS FEATURE_TS

FROM ASCEND_DB.BRONZE.SHIPMENT_TRACKING st
LEFT JOIN ASCEND_DB.BRONZE.PURCHASE_ORDERS      po ON po.PO_ID = st.PO_ID
LEFT JOIN ASCEND_DB.BRONZE.DISRUPTION_EVENTS    de ON de.PO_ID = st.PO_ID
                                                   AND de.STATUS != 'RESOLVED'
;


-- ============================================================
-- 3. INVENTORY HEALTH FEATURES
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.FEATURES.INVENTORY_HEALTH_FEATURES AS
SELECT
    il.INVENTORY_ID,
    il.MATERIAL_ID,
    il.PLANT_CODE,
    il.STORAGE_LOCATION,
    il.UNRESTRICTED_QTY,
    il.IN_TRANSIT_QTY,
    il.TOTAL_VALUE_USD,
    il.DAYS_OF_SUPPLY,
    il.INVENTORY_TURNS,
    il.STOCKOUT_FLAG,
    il.PREDICTED_STOCKOUT_DAYS,
    il.ANOMALY_SCORE,
    il.REORDER_TRIGGERED,

    mm.CRITICALITY,
    mm.SAFETY_STOCK_QTY,
    mm.REORDER_POINT,
    mm.MAX_STOCK_QTY,
    mm.LEAD_TIME_DAYS                                               AS MATERIAL_LEAD_TIME_DAYS,
    mm.DEMAND_VOLATILITY,
    mm.PRODUCTION_CRITICALITY,
    mm.UNIT_COST_USD,

    -- Safety stock gap (negative = below safety stock)
    (il.UNRESTRICTED_QTY - mm.SAFETY_STOCK_QTY)                   AS SAFETY_STOCK_GAP,

    -- Cover ratio: how many days above reorder point
    (il.UNRESTRICTED_QTY - mm.REORDER_POINT)
        / NULLIF(mm.REORDER_POINT, 0)                              AS COVER_RATIO,

    -- Exposure value: cost impact if stockout today
    (mm.SAFETY_STOCK_QTY - il.UNRESTRICTED_QTY)
        * mm.UNIT_COST_USD                                          AS STOCKOUT_EXPOSURE_USD,

    -- ABC encoded
    CASE il.ABC_CLASS
        WHEN 'A' THEN 3
        WHEN 'B' THEN 2
        WHEN 'C' THEN 1
        ELSE 0
    END                                                             AS ABC_CLASS_ENC,

    -- Criticality encoded
    CASE mm.CRITICALITY
        WHEN 'CRITICAL' THEN 3
        WHEN 'HIGH'     THEN 2
        WHEN 'MEDIUM'   THEN 1
        ELSE 0
    END                                                             AS CRITICALITY_ENC,

    CURRENT_TIMESTAMP()                                             AS FEATURE_TS

FROM ASCEND_DB.BRONZE.INVENTORY_LEVELS  il
JOIN ASCEND_DB.BRONZE.MATERIAL_MASTER   mm ON mm.MATERIAL_ID = il.MATERIAL_ID;


-- ============================================================
-- 4. PRODUCTION KPI FEATURES
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.FEATURES.PRODUCTION_KPI_FEATURES AS
SELECT
    apo.PRODUCTION_ORDER_ID,
    apo.AIRCRAFT_TYPE,
    apo.ASSEMBLY_LEVEL,
    apo.MATERIAL_ID,
    apo.PLANT_CODE,
    apo.STATUS,
    apo.PLANNED_QTY,
    apo.PRODUCED_QTY,
    apo.SCRAP_QTY,
    apo.DELAY_DAYS,
    apo.PRODUCTION_CRITICALITY,
    apo.DISRUPTION_IMPACTED,
    apo.RESCHEDULED_FLAG,

    -- Efficiency ratios
    COALESCE(apo.ACTUAL_HOURS, 0)
        / NULLIF(apo.PLANNED_HOURS, 0)                             AS HOURS_EFFICIENCY_RATIO,

    (apo.PLANNED_QTY - apo.PRODUCED_QTY)
        / NULLIF(apo.PLANNED_QTY, 0)                               AS QTY_SHORTFALL_RATE,

    apo.SCRAP_QTY
        / NULLIF(apo.PLANNED_QTY, 0)                               AS SCRAP_RATE,

    COALESCE(apo.ACTUAL_COST_USD, 0)
        / NULLIF(apo.PLANNED_COST_USD, 1)                          AS COST_OVERRUN_RATIO,

    -- MES machine anomaly summary for this order
    AVG(ms.ANOMALY_SCORE)                                          AS AVG_MACHINE_ANOMALY_SCORE,
    MAX(ms.ANOMALY_SCORE)                                          AS MAX_MACHINE_ANOMALY_SCORE,
    SUM(ms.DOWNTIME_MIN)                                           AS TOTAL_DOWNTIME_MIN,
    AVG(ms.UTILIZATION_PCT)                                        AS AVG_UTILIZATION_PCT,
    SUM(CASE WHEN ms.IS_ANOMALY = TRUE THEN 1 ELSE 0 END)         AS ANOMALY_SIGNAL_COUNT,
    AVG(ms.DEFECT_PROBABILITY)                                     AS AVG_DEFECT_PROBABILITY,

    CURRENT_TIMESTAMP()                                             AS FEATURE_TS

FROM ASCEND_DB.BRONZE.AIRCRAFT_PRODUCTION_ORDERS apo
LEFT JOIN ASCEND_DB.BRONZE.MES_MACHINE_SIGNALS   ms
    ON ms.PRODUCTION_ORDER_ID = apo.PRODUCTION_ORDER_ID
GROUP BY ALL;


-- ============================================================
-- MANUAL REFRESH: Re-run the CTAS statements above to refresh
-- (replaces scheduled Tasks that ran every 5 minutes)
-- ============================================================


SELECT 'SUPPLIER_RISK_FEATURES' AS TABLE_NAME, COUNT(*) AS ROW_COUNT 
FROM SUPPLIER_RISK_FEATURES

UNION ALL

SELECT 'DELAY_DISRUPTION_FEATURES', COUNT(*) 
FROM DELAY_DISRUPTION_FEATURES

UNION ALL

SELECT 'INVENTORY_HEALTH_FEATURES', COUNT(*) 
FROM INVENTORY_HEALTH_FEATURES

UNION ALL

SELECT 'PRODUCTION_KPI_FEATURES', COUNT(*) 
FROM PRODUCTION_KPI_FEATURES

ORDER BY TABLE_NAME;