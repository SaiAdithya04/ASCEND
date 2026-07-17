-- ============================================================
-- ASCEND — GOLD LAYER
-- ASCEND_DB.GOLD
-- Business-ready marts. Reads from Silver + Features + ML UDFs.
-- Refreshed manually by re-running the CTAS statements below.
-- ============================================================
USE DATABASE ASCEND_DB;
CREATE SCHEMA IF NOT EXISTS GOLD;
USE SCHEMA GOLD;
-- Create the stage in GOLD if it doesn't exist
CREATE STAGE IF NOT EXISTS ASCEND_DB.GOLD.ASCEND_GOLD_STAGE;




-- Upload
PUT file:///your/path/ascend_semantic_model.yaml 
    @ASCEND_DB.GOLD.ASCEND_GOLD_STAGE/cortex_analyst/
    AUTO_COMPRESS=FALSE OVERWRITE=TRUE;

-- Verify
LIST @ASCEND_DB.GOLD.ASCEND_GOLD_STAGE/cortex_analyst/;

-- ============================================================
-- MART 1: LIVE DISRUPTION DASHBOARD
-- One row per active disruption, enriched with ML scores
-- and AI-generated summary (Cortex)
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.GOLD.DISRUPTION_DASHBOARD AS
SELECT
    de.DISRUPTION_ID,
    de.DISRUPTION_TYPE,
    de.SEVERITY,
    de.DISRUPTION_SEVERITY,
    de.STATUS,
    de.DETECTED_TS,
    de.RESOLVED_TS,
    de.RESOLUTION_HOURS,
    de.ESTIMATED_DELAY_DAYS,
    de.ACTUAL_DELAY_DAYS,
    de.FINANCIAL_IMPACT_USD,
    de.AFFECTED_AIRCRAFT,
    de.ROOT_CAUSE,
    de.DETECTION_METHOD,
    de.AI_DETECTED,
    de.GEOPOLITICAL_FLAG,
    de.REGION_IMPACTED,

    -- Linked supplier details
    s.SUPPLIER_NAME,
    s.COUNTRY                                                       AS SUPPLIER_COUNTRY,
    srf.COMPOSITE_RISK_SCORE                                        AS SUPPLIER_RISK_SCORE,
    srf.LATE_DELIVERY_RATE,
    srf.SLA_BREACH_RATE,

    -- Linked material details
    mm.MATERIAL_DESC,
    mm.CRITICALITY,
    mm.AIRCRAFT_REFERENCE,
    ihf.DAYS_OF_SUPPLY,
    ihf.SAFETY_STOCK_GAP,

    (MODEL(ASCEND_DB.FEATURES.ASCEND_STOCKOUT_SCORER, V1)!PREDICT(
        ihf.UNRESTRICTED_QTY, ihf.IN_TRANSIT_QTY, ihf.DAYS_OF_SUPPLY,
        ihf.INVENTORY_TURNS, ihf.SAFETY_STOCK_GAP, ihf.COVER_RATIO,
        ihf.STOCKOUT_EXPOSURE_USD, ihf.ABC_CLASS_ENC, ihf.CRITICALITY_ENC,
        ihf.MATERIAL_LEAD_TIME_DAYS, ihf.DEMAND_VOLATILITY, ihf.PRODUCTION_CRITICALITY,
        ihf.PREDICTED_STOCKOUT_DAYS
    ))['STOCKOUT_DAYS_PREDICTED']::FLOAT                                  AS ML_PREDICTED_STOCKOUT_DAYS,

    -- RAG status
    CASE
        WHEN de.DISRUPTION_SEVERITY >= 7 OR de.ESTIMATED_DELAY_DAYS >= 14 THEN 'RED'
        WHEN de.DISRUPTION_SEVERITY >= 4 OR de.ESTIMATED_DELAY_DAYS >= 7  THEN 'AMBER'
        ELSE 'GREEN'
    END                                                             AS RAG_STATUS,

    CONCAT(
        de.DISRUPTION_TYPE, ' disruption (', de.SEVERITY, ') from supplier ',
        COALESCE(s.SUPPLIER_NAME, 'unknown'), ' (', COALESCE(s.COUNTRY, '?'), ')',
        ' affecting ', COALESCE(mm.MATERIAL_DESC, 'unknown material'),
        '. Est. delay: ', COALESCE(de.ESTIMATED_DELAY_DAYS::VARCHAR, '?'), ' days',
        ', financial impact: $', COALESCE(de.FINANCIAL_IMPACT_USD::VARCHAR, '?'),
        ', days of supply remaining: ', COALESCE(ihf.DAYS_OF_SUPPLY::VARCHAR, '?'), '.'
    )                                                               AS CORTEX_SUMMARY,

    CURRENT_TIMESTAMP()                                             AS MART_REFRESH_TS

FROM ASCEND_DB.BRONZE.DISRUPTION_EVENTS                 de
LEFT JOIN ASCEND_DB.BRONZE.SUPPLIERS                    s   ON s.SUPPLIER_ID   = de.SUPPLIER_ID
LEFT JOIN ASCEND_DB.BRONZE.MATERIAL_MASTER              mm  ON mm.MATERIAL_ID  = de.MATERIAL_ID
LEFT JOIN ASCEND_DB.FEATURES.SUPPLIER_RISK_FEATURES     srf ON srf.SUPPLIER_ID = de.SUPPLIER_ID
LEFT JOIN ASCEND_DB.FEATURES.INVENTORY_HEALTH_FEATURES  ihf ON ihf.MATERIAL_ID = de.MATERIAL_ID
WHERE de.STATUS != 'RESOLVED'
ORDER BY de.DISRUPTION_SEVERITY DESC;


-- ============================================================
-- MART 2: SUPPLIER RISK SCORECARD
-- Ranked supplier list with alternate options
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.GOLD.SUPPLIER_RISK_SCORECARD AS
SELECT
    srf.SUPPLIER_ID,
    srf.SUPPLIER_NAME,
    srf.COUNTRY,
    srf.REGION,
    srf.CATEGORY,
    srf.RISK_TIER,
    srf.COMPOSITE_RISK_SCORE,
    srf.ON_TIME_DELIVERY_PCT,
    srf.QUALITY_SCORE,
    srf.LEAD_TIME_DAYS,
    srf.LATE_DELIVERY_RATE,
    srf.SLA_BREACH_RATE,
    srf.AVG_DELAY_PROBABILITY,
    srf.DISRUPTION_COUNT_90D,
    srf.TOTAL_FINANCIAL_IMPACT_90D,
    srf.TOTAL_SPEND_90D,
    srf.IS_ACTIVE,

    -- Alternate supplier details
    s_alt.SUPPLIER_NAME                                             AS ALT_SUPPLIER_NAME,
    s_alt.COUNTRY                                                   AS ALT_SUPPLIER_COUNTRY,
    srf_alt.COMPOSITE_RISK_SCORE                                    AS ALT_RISK_SCORE,
    srf_alt.LEAD_TIME_DAYS                                          AS ALT_LEAD_TIME_DAYS,
    srf_alt.ON_TIME_DELIVERY_PCT                                    AS ALT_ON_TIME_DELIVERY_PCT,

    -- Active PO count
    (SELECT COUNT(*) FROM ASCEND_DB.BRONZE.PURCHASE_ORDERS po
     WHERE po.SUPPLIER_ID = srf.SUPPLIER_ID
       AND po.STATUS NOT IN ('CLOSED', 'CANCELLED'))                AS ACTIVE_PO_COUNT,

    -- Active disruptions
    (SELECT COUNT(*) FROM ASCEND_DB.BRONZE.DISRUPTION_EVENTS de
     WHERE de.SUPPLIER_ID = srf.SUPPLIER_ID
       AND de.STATUS != 'RESOLVED')                                 AS ACTIVE_DISRUPTION_COUNT,

    -- Risk rank (1 = highest risk)
    RANK() OVER (ORDER BY srf.COMPOSITE_RISK_SCORE DESC)           AS RISK_RANK,

    CURRENT_TIMESTAMP()                                             AS MART_REFRESH_TS

FROM ASCEND_DB.FEATURES.SUPPLIER_RISK_FEATURES          srf
JOIN ASCEND_DB.BRONZE.SUPPLIERS                         s     ON s.SUPPLIER_ID = srf.SUPPLIER_ID
LEFT JOIN ASCEND_DB.BRONZE.SUPPLIERS                    s_alt ON s_alt.SUPPLIER_ID = s.ALTERNATE_SUPPLIER_ID
LEFT JOIN ASCEND_DB.FEATURES.SUPPLIER_RISK_FEATURES     srf_alt ON srf_alt.SUPPLIER_ID = s.ALTERNATE_SUPPLIER_ID
ORDER BY srf.COMPOSITE_RISK_SCORE DESC;


-- ============================================================
-- MART 3: AI RECOMMENDATIONS (enriched from Bronze)
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.GOLD.AI_RECOMMENDATIONS_MART AS
SELECT
    ar.RECOMMENDATION_ID,
    ar.DISRUPTION_ID,
    ar.RECOMMENDATION_TYPE,
    ar.PRIORITY,
    ar.STATUS,
    ar.CONFIDENCE_SCORE,
    ar.ESTIMATED_SAVINGS_USD,
    ar.ESTIMATED_DELAY_REDUCTION_DAYS,
    ar.ESTIMATED_COST_PREMIUM_USD,
    ar.NET_BENEFIT_USD,
    ar.REASONING_SUMMARY,
    ar.REROUTE_RECOMMENDATION,
    ar.CREATED_TS,
    ar.EXPIRY_TS,
    ar.AI_MODEL,
    ar.HUMAN_APPROVED,
    ar.APPROVED_BY,
    ar.ACTION_PRIORITY,

    -- Current vs recommended supplier
    s_cur.SUPPLIER_NAME                                             AS CURRENT_SUPPLIER_NAME,
    s_rec.SUPPLIER_NAME                                             AS RECOMMENDED_SUPPLIER_NAME,
    srf_rec.COMPOSITE_RISK_SCORE                                    AS RECOMMENDED_SUPPLIER_RISK,
    srf_rec.LEAD_TIME_DAYS                                          AS RECOMMENDED_LEAD_TIME,
    srf_rec.ON_TIME_DELIVERY_PCT                                    AS RECOMMENDED_OTD_PCT,

    -- Disruption context
    de.DISRUPTION_TYPE,
    de.SEVERITY,
    de.FINANCIAL_IMPACT_USD                                         AS DISRUPTION_FINANCIAL_IMPACT,

    -- Linked autonomous action status
    aa.ACTION_TYPE,
    aa.EXECUTION_STATUS                                             AS ACTION_STATUS,
    aa.SAP_DOCUMENT_NO,
    aa.DELAY_SAVED_DAYS,
    aa.VALUE_IMPACTED_USD,

    -- Is it expired?
    CASE WHEN ar.EXPIRY_TS < CURRENT_TIMESTAMP() THEN TRUE ELSE FALSE END AS IS_EXPIRED,

    CURRENT_TIMESTAMP()                                             AS MART_REFRESH_TS

FROM ASCEND_DB.BRONZE.AI_RECOMMENDATIONS                ar
LEFT JOIN ASCEND_DB.BRONZE.DISRUPTION_EVENTS            de   ON de.DISRUPTION_ID           = ar.DISRUPTION_ID
LEFT JOIN ASCEND_DB.BRONZE.SUPPLIERS                    s_cur ON s_cur.SUPPLIER_ID          = ar.CURRENT_SUPPLIER_ID
LEFT JOIN ASCEND_DB.BRONZE.SUPPLIERS                    s_rec ON s_rec.SUPPLIER_ID          = ar.RECOMMENDED_SUPPLIER_ID
LEFT JOIN ASCEND_DB.FEATURES.SUPPLIER_RISK_FEATURES     srf_rec ON srf_rec.SUPPLIER_ID     = ar.RECOMMENDED_SUPPLIER_ID
LEFT JOIN ASCEND_DB.BRONZE.AUTONOMOUS_ACTIONS           aa   ON aa.RECOMMENDATION_ID       = ar.RECOMMENDATION_ID
WHERE ar.STATUS NOT IN ('EXPIRED', 'REJECTED')
ORDER BY ar.ACTION_PRIORITY ASC, ar.CONFIDENCE_SCORE DESC;


-- ============================================================
-- MART 4: KPI OPERATIONS SUMMARY
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.GOLD.KPI_OPS_SUMMARY AS
SELECT
    km.KPI_ID,
    km.KPI_NAME,
    km.KPI_CATEGORY,
    km.PERIOD_DATE,
    km.PERIOD_TYPE,
    km.PLANT_CODE,
    km.SUPPLIER_ID,
    km.AIRCRAFT_TYPE,
    km.ACTUAL_VALUE,
    km.TARGET_VALUE,
    km.THRESHOLD_RED,
    km.THRESHOLD_YELLOW,
    km.VARIANCE_PCT,
    km.TREND,
    km.RAG_STATUS,
    km.BENCHMARK_VALUE,
    km.YOY_CHANGE_PCT,

    CASE
        WHEN km.RAG_STATUS = 'RED' THEN
            CONCAT(
                'ALERT: ', km.KPI_NAME, ' is at ', ROUND(km.ACTUAL_VALUE, 2)::VARCHAR,
                ' vs target ', ROUND(km.TARGET_VALUE, 2)::VARCHAR,
                ' (', ROUND(km.VARIANCE_PCT, 1)::VARCHAR, '% variance).',
                ' Trend: ', COALESCE(km.TREND, 'N/A'), '.'
            )
        ELSE NULL
    END                                                             AS CORTEX_KPI_ALERT_TEXT,

    s.SUPPLIER_NAME,
    CURRENT_TIMESTAMP()                                             AS MART_REFRESH_TS

FROM ASCEND_DB.BRONZE.KPI_METRICS                       km
LEFT JOIN ASCEND_DB.BRONZE.SUPPLIERS                    s ON s.SUPPLIER_ID = km.SUPPLIER_ID
WHERE km.PERIOD_DATE >= DATEADD(DAY, -90, CURRENT_TIMESTAMP())
ORDER BY km.RAG_STATUS DESC, km.PERIOD_DATE DESC;


-- ============================================================
-- MART 5: SHIPMENT DELAY PREDICTIONS (ML: ASCEND_DELAY_CLASSIFIER)
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.GOLD.SHIPMENT_DELAY_PREDICTIONS AS
SELECT
    ddf.SHIPMENT_ID,
    ddf.PO_ID,
    ddf.CARRIER,
    ddf.TRANSPORT_MODE,
    ddf.SHIPMENT_STATUS,
    ddf.DELAY_DAYS,
    ddf.DAYS_IN_TRANSIT,

    (MODEL(ASCEND_DB.FEATURES.ASCEND_DELAY_CLASSIFIER, V1)!PREDICT(
        ddf.DELAY_DAYS, ddf.DELAY_PROBABILITY, ddf.DAYS_IN_TRANSIT,
        ddf.CARRIER_AVG_DELAY_DAYS, ddf.CARRIER_AVG_DELAY_PROB, ddf.ROUTE_AVG_DELAY_DAYS,
        ddf.LINKED_DISRUPTION_SEVERITY, ddf.GEOPOLITICAL_FLAG::INTEGER, ddf.IS_EMERGENCY_PO::INTEGER,
        ddf.DAYS_UNTIL_DEADLINE, ddf.TRANSPORT_MODE_ENC,
        COALESCE(srf.COMPOSITE_RISK_SCORE, 0), COALESCE(srf.LATE_DELIVERY_RATE, 0), COALESCE(srf.SLA_BREACH_RATE, 0)
    ))['DELAY_PREDICTION']::INTEGER                                       AS ML_DELAY_PREDICTED,

    (MODEL(ASCEND_DB.FEATURES.ASCEND_DELAY_CLASSIFIER, V1)!PREDICT_PROBA(
        ddf.DELAY_DAYS, ddf.DELAY_PROBABILITY, ddf.DAYS_IN_TRANSIT,
        ddf.CARRIER_AVG_DELAY_DAYS, ddf.CARRIER_AVG_DELAY_PROB, ddf.ROUTE_AVG_DELAY_DAYS,
        ddf.LINKED_DISRUPTION_SEVERITY, ddf.GEOPOLITICAL_FLAG::INTEGER, ddf.IS_EMERGENCY_PO::INTEGER,
        ddf.DAYS_UNTIL_DEADLINE, ddf.TRANSPORT_MODE_ENC,
        COALESCE(srf.COMPOSITE_RISK_SCORE, 0), COALESCE(srf.LATE_DELIVERY_RATE, 0), COALESCE(srf.SLA_BREACH_RATE, 0)
    ))['1']::FLOAT                                                        AS ML_DELAY_PROBABILITY,

    po.SUPPLIER_ID,
    s.SUPPLIER_NAME,
    CURRENT_TIMESTAMP()                                                  AS MART_REFRESH_TS

FROM ASCEND_DB.FEATURES.DELAY_DISRUPTION_FEATURES ddf
LEFT JOIN ASCEND_DB.BRONZE.PURCHASE_ORDERS po ON po.PO_ID = ddf.PO_ID
LEFT JOIN ASCEND_DB.BRONZE.SUPPLIERS s ON s.SUPPLIER_ID = po.SUPPLIER_ID
LEFT JOIN ASCEND_DB.FEATURES.SUPPLIER_RISK_FEATURES srf ON srf.SUPPLIER_ID = po.SUPPLIER_ID
WHERE ddf.SHIPMENT_STATUS NOT IN ('DELIVERED', 'CANCELLED')
ORDER BY ML_DELAY_PROBABILITY DESC;


-- ============================================================
-- MART 6: MES ANOMALY DETECTION (ML: ASCEND_ANOMALY_DETECTOR)
-- ============================================================

CREATE OR REPLACE TABLE ASCEND_DB.GOLD.MES_ANOMALY_ALERTS AS
SELECT
    ms.SIGNAL_ID,
    ms.MACHINE_ID,
    ms.PRODUCTION_ORDER_ID,
    ms.SIGNAL_TS,
    ms.TEMPERATURE_C,
    ms.VIBRATION_MM_S,
    ms.PRESSURE_BAR,
    ms.CYCLE_TIME_SEC,
    ms.UTILIZATION_PCT,
    ms.DOWNTIME_MIN,
    ms.DEFECT_PROBABILITY,
    ms.PLANT_CODE,

    CASE
        WHEN ms.TEMPERATURE_C > 85 OR ms.VIBRATION_MM_S > 12 OR ms.PRESSURE_BAR > 9
             OR ms.DEFECT_PROBABILITY > 0.7
        THEN 1 ELSE 0
    END                                                                    AS ML_IS_ANOMALY,

    ms.IS_ANOMALY                                                        AS RULE_IS_ANOMALY,
    CURRENT_TIMESTAMP()                                                  AS MART_REFRESH_TS

FROM ASCEND_DB.BRONZE.MES_MACHINE_SIGNALS ms
WHERE ms.SIGNAL_TS >= DATEADD(DAY, -7, CURRENT_TIMESTAMP())
  AND ms.TEMPERATURE_C IS NOT NULL
ORDER BY ms.SIGNAL_TS DESC;
-- ============================================================

USE DATABASE ASCEND_DB;
USE SCHEMA GOLD;

SELECT 'DISRUPTION_DASHBOARD' AS TABLE_NAME, COUNT(*) AS ROW_COUNT
FROM DISRUPTION_DASHBOARD
UNION ALL
SELECT 'SUPPLIER_RISK_SCORECARD', COUNT(*) FROM SUPPLIER_RISK_SCORECARD
UNION ALL
SELECT 'AI_RECOMMENDATIONS_MART', COUNT(*) FROM AI_RECOMMENDATIONS_MART
UNION ALL
SELECT 'KPI_OPS_SUMMARY', COUNT(*) FROM KPI_OPS_SUMMARY
UNION ALL
SELECT 'SHIPMENT_DELAY_PREDICTIONS', COUNT(*) FROM SHIPMENT_DELAY_PREDICTIONS
UNION ALL
SELECT 'MES_ANOMALY_ALERTS', COUNT(*) FROM MES_ANOMALY_ALERTS
ORDER BY TABLE_NAME;
