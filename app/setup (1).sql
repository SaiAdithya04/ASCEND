-- ASCEND Native App setup script: schemas, metadata tables, provider layer, CORE API, and stored procedures
-- Co-authored with CoCo
-- ============================================================================
-- ASCEND — Autonomous Supply Chain Intelligence
-- Setup Script v1.0.0
--
-- Architecture:
--   CORE (versioned) → DATA (provider layer) → SHARED_DATA or REFERENCE()
--   CONFIG (metadata) drives all behavior
--   Dashboard only queries CORE — never aware of mode or source
--
-- This script runs on every install AND upgrade.
-- Rules:
--   - Versioned schema objects: CREATE OR REPLACE (framework-managed)
--   - Non-versioned schemas: CREATE IF NOT EXISTS (preserve customer state)
--   - Tables: CREATE IF NOT EXISTS (preserve data)
--   - Procedures: CREATE OR REPLACE (always latest logic)
--   - Seed data: MERGE (idempotent)
-- ============================================================================


-- ============================================================================
-- 1. APPLICATION ROLES
-- ============================================================================
CREATE APPLICATION ROLE IF NOT EXISTS APP_ADMIN;
CREATE APPLICATION ROLE IF NOT EXISTS APP_USER;
CREATE APPLICATION ROLE IF NOT EXISTS APP_VIEWER;

GRANT APPLICATION ROLE APP_VIEWER TO APPLICATION ROLE APP_USER;
GRANT APPLICATION ROLE APP_USER TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 2. SCHEMAS
-- ============================================================================
-- CORE: Versioned schema — dashboard-facing API. Rebuilt on every upgrade.
CREATE OR ALTER VERSIONED SCHEMA CORE;

-- DATA: Provider layer. Resolves to SHARED_DATA (demo) or customer references.
CREATE SCHEMA IF NOT EXISTS DATA;

-- CONFIG: All metadata, customer state, mappings. Never wiped.
CREATE SCHEMA IF NOT EXISTS CONFIG;
-- NOTE: SHARED_DATA schema is provided by the application package's shared content.
-- Do NOT create it here — that would shadow the package's shared views.

-- TELEMETRY: App events and diagnostics.
CREATE SCHEMA IF NOT EXISTS TELEMETRY;

-- Grants
GRANT USAGE ON SCHEMA CORE TO APPLICATION ROLE APP_VIEWER;
GRANT USAGE ON SCHEMA CORE TO APPLICATION ROLE APP_USER;
GRANT USAGE ON SCHEMA CORE TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON SCHEMA DATA TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON SCHEMA CONFIG TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON SCHEMA CONFIG TO APPLICATION ROLE APP_USER;
GRANT USAGE ON SCHEMA TELEMETRY TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 3. CONFIG TABLES
-- ============================================================================

-- 3a. APP_SETTINGS — key/value application state
CREATE TABLE IF NOT EXISTS CONFIG.APP_SETTINGS (
    SETTING_KEY VARCHAR(100) NOT NULL PRIMARY KEY,
    SETTING_VALUE VARCHAR(4000),
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- 3b. DATASET_REGISTRY — declares every logical dataset ASCEND understands
CREATE TABLE IF NOT EXISTS CONFIG.DATASET_REGISTRY (
    DATASET_ID VARCHAR(50) PRIMARY KEY,
    DISPLAY_NAME VARCHAR(100) NOT NULL,
    DESCRIPTION VARCHAR(1000),
    REFERENCE_NAME VARCHAR(100),
    DEMO_SOURCE VARCHAR(200) NOT NULL,
    DATA_VIEW VARCHAR(100) NOT NULL,
    CORE_VIEW VARCHAR(100) NOT NULL,
    IS_CUSTOMER_BINDABLE BOOLEAN DEFAULT TRUE,
    IS_REQUIRED BOOLEAN DEFAULT FALSE,
    SORT_ORDER INTEGER DEFAULT 100,
    -- v2 columns: ingestion metadata
    RAW_TABLE VARCHAR(200),
    SOURCE_TYPE VARCHAR(20) DEFAULT 'DEMO',
    CATEGORY VARCHAR(50) DEFAULT 'core',
    REFRESH_ORDER INTEGER DEFAULT 100,
    ENABLED BOOLEAN DEFAULT TRUE
);

-- 3c. FIELD_REGISTRY — every logical field with metadata for mapping + generation
CREATE TABLE IF NOT EXISTS CONFIG.FIELD_REGISTRY (
    DATASET_ID VARCHAR(50) NOT NULL,
    FIELD_NAME VARCHAR(100) NOT NULL,
    DISPLAY_NAME VARCHAR(100),
    DATA_TYPE VARCHAR(50) NOT NULL,
    IS_REQUIRED BOOLEAN DEFAULT FALSE,
    IS_COMPUTED BOOLEAN DEFAULT FALSE,
    IS_BUSINESS_KEY BOOLEAN DEFAULT FALSE,
    COMPUTE_EXPR VARCHAR(4000),
    DEFAULT_VALUE VARCHAR(500),
    SYNONYMS VARCHAR(2000),
    DESCRIPTION VARCHAR(500),
    SORT_ORDER INTEGER DEFAULT 100,
    PRIMARY KEY (DATASET_ID, FIELD_NAME)
);

-- 3d. VALIDATION_RULES — declarative validation per dataset/field
CREATE TABLE IF NOT EXISTS CONFIG.VALIDATION_RULES (
    RULE_ID VARCHAR(50) PRIMARY KEY,
    DATASET_ID VARCHAR(50) NOT NULL,
    FIELD_NAME VARCHAR(100),
    RULE_TYPE VARCHAR(50) NOT NULL,
    RULE_EXPR VARCHAR(4000),
    THRESHOLD NUMBER(5,2),
    SEVERITY VARCHAR(20) DEFAULT 'ERROR',
    DESCRIPTION VARCHAR(500)
);

-- 3e. TABLE_BINDINGS — tracks which customer tables are bound
CREATE TABLE IF NOT EXISTS CONFIG.TABLE_BINDINGS (
    DATASET_ID VARCHAR(50) NOT NULL PRIMARY KEY,
    REFERENCE_NAME VARCHAR(100) NOT NULL,
    BINDING_STATUS VARCHAR(20) DEFAULT 'PENDING',
    BOUND_AT TIMESTAMP_NTZ,
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- 3f. COLUMN_MAPPINGS — customer column → ASCEND logical field
CREATE TABLE IF NOT EXISTS CONFIG.COLUMN_MAPPINGS (
    DATASET_ID VARCHAR(50) NOT NULL,
    FIELD_NAME VARCHAR(100) NOT NULL,
    SOURCE_COLUMN VARCHAR(200) NOT NULL,
    CONFIDENCE NUMBER(3,2) DEFAULT 1.0,
    MAPPING_VERSION INTEGER DEFAULT 1,
    CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    PRIMARY KEY (DATASET_ID, FIELD_NAME)
);

-- 3g. MAPPING_HISTORY — version history for rollback support
CREATE TABLE IF NOT EXISTS CONFIG.MAPPING_HISTORY (
    HISTORY_ID VARCHAR(36) DEFAULT UUID_STRING() PRIMARY KEY,
    DATASET_ID VARCHAR(50) NOT NULL,
    MAPPING_VERSION INTEGER NOT NULL,
    MAPPINGS VARIANT NOT NULL,
    CREATED_BY VARCHAR(100) DEFAULT CURRENT_USER(),
    CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- 3h. DATA_SOURCE_STATUS — per-dataset lineage and build tracking
CREATE TABLE IF NOT EXISTS CONFIG.DATA_SOURCE_STATUS (
    DATASET_ID VARCHAR(50) NOT NULL PRIMARY KEY,
    CURRENT_MODE VARCHAR(20) DEFAULT 'DEMO',
    LIFECYCLE_STATE VARCHAR(20) DEFAULT 'DEMO',
    DATA_VIEW_NAME VARCHAR(100),
    REFERENCE_NAME VARCHAR(100),
    RAW_TABLE VARCHAR(200),
    FILE_PATH VARCHAR(1000),
    FILE_FORMAT VARCHAR(20),
    MAPPING_VERSION INTEGER DEFAULT 0,
    VALIDATION_VERSION INTEGER DEFAULT 0,
    LAST_REBUILD_TS TIMESTAMP_NTZ,
    LAST_REBUILD_STATUS VARCHAR(20),
    LAST_REBUILD_ERROR VARCHAR(4000),
    ROW_COUNT INTEGER,
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- 3i. CAPABILITIES — which dashboard pages are available
CREATE TABLE IF NOT EXISTS CONFIG.CAPABILITIES (
    CAPABILITY_ID VARCHAR(50) NOT NULL PRIMARY KEY,
    PAGE_LABEL VARCHAR(100) NOT NULL,
    REQUIRED_DATASETS VARCHAR(500) NOT NULL,
    OPTIONAL_DATASETS VARCHAR(500),
    IS_AVAILABLE BOOLEAN DEFAULT TRUE,
    DATA_SOURCE VARCHAR(20) DEFAULT 'DEMO',
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- 3j. RECOMMENDATION_APPROVALS — local approval state (survives upgrades)
CREATE TABLE IF NOT EXISTS CONFIG.RECOMMENDATION_APPROVALS (
    RECOMMENDATION_ID VARCHAR(100) NOT NULL PRIMARY KEY,
    APPROVED BOOLEAN NOT NULL,
    APPROVED_BY VARCHAR(100),
    DECIDED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- 3k. VALIDATION_STATUS — per-dataset validation state
CREATE TABLE IF NOT EXISTS CONFIG.VALIDATION_STATUS (
    LOGICAL_TABLE VARCHAR(50) NOT NULL PRIMARY KEY,
    IS_VALID BOOLEAN DEFAULT FALSE,
    LAST_VALIDATED TIMESTAMP_NTZ,
    ROW_COUNT INTEGER,
    ERROR_MESSAGE VARCHAR(4000),
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- 3l. VALIDATION_LOG — detailed validation history
CREATE TABLE IF NOT EXISTS CONFIG.VALIDATION_LOG (
    LOG_ID VARCHAR(36) DEFAULT UUID_STRING(),
    DATASET_ID VARCHAR(50) NOT NULL,
    RULE_ID VARCHAR(50),
    CHECK_NAME VARCHAR(100) NOT NULL,
    CHECK_RESULT VARCHAR(20) NOT NULL,
    DETAIL VARCHAR(4000),
    CHECKED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- 3m. INGESTION_HISTORY — audit trail for all ingestion events
CREATE TABLE IF NOT EXISTS CONFIG.INGESTION_HISTORY (
    INGESTION_ID VARCHAR(36) DEFAULT UUID_STRING() PRIMARY KEY,
    BATCH_ID VARCHAR(36) NOT NULL,
    DATASET_ID VARCHAR(50) NOT NULL,
    SOURCE_TYPE VARCHAR(20) NOT NULL,
    SOURCE_LOCATION VARCHAR(1000) NOT NULL,
    FILE_FORMAT VARCHAR(20),
    RAW_TABLE VARCHAR(200) NOT NULL,
    ROW_COUNT INTEGER,
    STATUS VARCHAR(20) NOT NULL,
    ERROR_MESSAGE VARCHAR(4000),
    DURATION_MS INTEGER,
    INGESTED_BY VARCHAR(100) DEFAULT CURRENT_USER(),
    INGESTED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- CONFIG table grants
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA CONFIG TO APPLICATION ROLE APP_ADMIN;
GRANT SELECT ON ALL TABLES IN SCHEMA CONFIG TO APPLICATION ROLE APP_USER;
GRANT SELECT ON TABLE CONFIG.CAPABILITIES TO APPLICATION ROLE APP_VIEWER;
GRANT SELECT ON TABLE CONFIG.APP_SETTINGS TO APPLICATION ROLE APP_VIEWER;
GRANT SELECT, INSERT, UPDATE ON TABLE CONFIG.RECOMMENDATION_APPROVALS TO APPLICATION ROLE APP_USER;


-- ============================================================================
-- 4. TELEMETRY
-- ============================================================================
CREATE TABLE IF NOT EXISTS TELEMETRY.APP_EVENTS (
    EVENT_ID VARCHAR(36) DEFAULT UUID_STRING(),
    EVENT_TYPE VARCHAR(50) NOT NULL,
    EVENT_SUBTYPE VARCHAR(100),
    EVENT_TIMESTAMP TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    DURATION_MS INTEGER,
    STATUS VARCHAR(20) DEFAULT 'SUCCESS',
    ERROR_MESSAGE VARCHAR(4000),
    METADATA VARIANT
);

GRANT SELECT ON TABLE TELEMETRY.APP_EVENTS TO APPLICATION ROLE APP_ADMIN;
GRANT INSERT ON TABLE TELEMETRY.APP_EVENTS TO APPLICATION ROLE APP_USER;


-- ============================================================================
-- 5. DATA LAYER (provider views — defaults to SHARED_DATA)
-- These use IF NOT EXISTS to preserve customer-rebuilt views on upgrade.
-- ============================================================================
CREATE VIEW IF NOT EXISTS DATA.DISRUPTIONS AS SELECT * FROM SHARED_DATA.DISRUPTIONS;
CREATE VIEW IF NOT EXISTS DATA.AI_RECOMMENDATIONS AS SELECT * FROM SHARED_DATA.AI_RECOMMENDATIONS;
CREATE VIEW IF NOT EXISTS DATA.SUPPLIER_RISK AS SELECT * FROM SHARED_DATA.SUPPLIER_RISK;
CREATE VIEW IF NOT EXISTS DATA.INVENTORY AS SELECT * FROM SHARED_DATA.INVENTORY;
CREATE VIEW IF NOT EXISTS DATA.LOGISTICS AS SELECT * FROM SHARED_DATA.LOGISTICS;
CREATE VIEW IF NOT EXISTS DATA.KPI_SUMMARY AS SELECT * FROM SHARED_DATA.KPI_SUMMARY;

GRANT SELECT ON ALL VIEWS IN SCHEMA DATA TO APPLICATION ROLE APP_ADMIN;
GRANT SELECT ON ALL VIEWS IN SCHEMA DATA TO APPLICATION ROLE APP_USER;
GRANT SELECT ON ALL VIEWS IN SCHEMA DATA TO APPLICATION ROLE APP_VIEWER;


-- ============================================================================
-- 6. CORE VIEWS (versioned — always latest API, rebuilt on every upgrade)
-- The dashboard ONLY queries these. They point to DATA.* views.
-- ============================================================================
CREATE OR REPLACE VIEW CORE.DISRUPTIONS AS SELECT * FROM DATA.DISRUPTIONS;

CREATE OR REPLACE VIEW CORE.AI_RECOMMENDATIONS AS
SELECT
    r.* EXCLUDE (HUMAN_APPROVED, APPROVED_BY, STATUS),
    CASE
        WHEN a.RECOMMENDATION_ID IS NOT NULL AND a.APPROVED = TRUE THEN 'APPROVED'
        WHEN a.RECOMMENDATION_ID IS NOT NULL AND a.APPROVED = FALSE THEN 'REJECTED'
        ELSE r.STATUS
    END AS STATUS,
    COALESCE(a.APPROVED, r.HUMAN_APPROVED) AS HUMAN_APPROVED,
    COALESCE(a.APPROVED_BY, r.APPROVED_BY) AS APPROVED_BY
FROM DATA.AI_RECOMMENDATIONS r
LEFT JOIN CONFIG.RECOMMENDATION_APPROVALS a ON a.RECOMMENDATION_ID = r.RECOMMENDATION_ID;

CREATE OR REPLACE VIEW CORE.SUPPLIER_RISK AS SELECT * FROM DATA.SUPPLIER_RISK;
CREATE OR REPLACE VIEW CORE.INVENTORY AS SELECT * FROM DATA.INVENTORY;
CREATE OR REPLACE VIEW CORE.LOGISTICS AS SELECT * FROM DATA.LOGISTICS;
CREATE OR REPLACE VIEW CORE.KPI_SUMMARY AS SELECT * FROM DATA.KPI_SUMMARY;

CREATE OR REPLACE VIEW CORE.APP_STATUS AS
SELECT OBJECT_CONSTRUCT(
    'initialized', TRUE,
    'version', '1.0.0',
    'checked_at', CURRENT_TIMESTAMP()::STRING
) AS STATUS_PAYLOAD;

-- CORE grants (versioned schema — re-applied on every upgrade)
GRANT SELECT ON ALL VIEWS IN SCHEMA CORE TO APPLICATION ROLE APP_VIEWER;
GRANT SELECT ON ALL VIEWS IN SCHEMA CORE TO APPLICATION ROLE APP_USER;
GRANT SELECT ON ALL VIEWS IN SCHEMA CORE TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 7. REFERENCE CALLBACKS
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.REGISTER_WAREHOUSE_REFERENCE(ref_name STRING, operation STRING, ref_or_alias STRING)
RETURNS STRING LANGUAGE SQL EXECUTE AS OWNER
AS
BEGIN
    -- Log callback invocation for diagnostics
    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'CALLBACK', 'REGISTER_WAREHOUSE', OBJECT_CONSTRUCT(
        'ref_name', :ref_name, 'operation', :operation, 'ref_or_alias', :ref_or_alias,
        'timestamp', CURRENT_TIMESTAMP()::STRING
    );

    CASE (operation)
        WHEN 'ADD' THEN
            SELECT SYSTEM$SET_REFERENCE(:ref_name, :ref_or_alias);
            UPDATE CONFIG.APP_SETTINGS SET SETTING_VALUE = :ref_or_alias, UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE SETTING_KEY = 'CONSUMER_WAREHOUSE';
        WHEN 'REMOVE' THEN
            SELECT SYSTEM$REMOVE_REFERENCE(:ref_name, :ref_or_alias);
            UPDATE CONFIG.APP_SETTINGS SET SETTING_VALUE = NULL, UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE SETTING_KEY = 'CONSUMER_WAREHOUSE';
        WHEN 'CLEAR' THEN
            SELECT SYSTEM$REMOVE_ALL_REFERENCES(:ref_name);
            UPDATE CONFIG.APP_SETTINGS SET SETTING_VALUE = NULL, UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE SETTING_KEY = 'CONSUMER_WAREHOUSE';
    END CASE;
    RETURN NULL;
END;

CREATE OR REPLACE PROCEDURE CONFIG.REGISTER_STAGE_REFERENCE(ref_name STRING, operation STRING, ref_or_alias STRING)
RETURNS STRING LANGUAGE SQL EXECUTE AS OWNER
AS
BEGIN
    -- Log callback invocation for diagnostics
    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'CALLBACK', 'REGISTER_STAGE', OBJECT_CONSTRUCT(
        'ref_name', :ref_name, 'operation', :operation, 'ref_or_alias', :ref_or_alias,
        'timestamp', CURRENT_TIMESTAMP()::STRING
    );

    CASE (operation)
        WHEN 'ADD' THEN
            SELECT SYSTEM$SET_REFERENCE(:ref_name, :ref_or_alias);
            UPDATE CONFIG.APP_SETTINGS SET SETTING_VALUE = :ref_or_alias, UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE SETTING_KEY = 'SOURCE_STAGE';
        WHEN 'REMOVE' THEN
            SELECT SYSTEM$REMOVE_REFERENCE(:ref_name, :ref_or_alias);
            UPDATE CONFIG.APP_SETTINGS SET SETTING_VALUE = NULL, UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE SETTING_KEY = 'SOURCE_STAGE';
        WHEN 'CLEAR' THEN
            SELECT SYSTEM$REMOVE_ALL_REFERENCES(:ref_name);
            UPDATE CONFIG.APP_SETTINGS SET SETTING_VALUE = NULL, UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE SETTING_KEY = 'SOURCE_STAGE';
    END CASE;
    RETURN NULL;
END;

CREATE OR REPLACE PROCEDURE CONFIG.REGISTER_TABLE_BINDING(ref_name STRING, operation STRING, ref_or_alias STRING)
RETURNS STRING LANGUAGE SQL EXECUTE AS OWNER
AS
BEGIN
    -- Log callback invocation for diagnostics
    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'CALLBACK', 'REGISTER_TABLE', OBJECT_CONSTRUCT(
        'ref_name', :ref_name, 'operation', :operation, 'ref_or_alias', :ref_or_alias,
        'timestamp', CURRENT_TIMESTAMP()::STRING
    );

    LET dataset_id VARCHAR := UPPER(REPLACE(:ref_name, 'customer_', ''));
    CASE (operation)
        WHEN 'ADD' THEN
            SELECT SYSTEM$SET_REFERENCE(:ref_name, :ref_or_alias);
            MERGE INTO CONFIG.TABLE_BINDINGS tgt
            USING (SELECT :dataset_id AS DID, :ref_name AS RN) src ON tgt.DATASET_ID = src.DID
            WHEN MATCHED THEN UPDATE SET
                BINDING_STATUS = 'BOUND', BOUND_AT = CURRENT_TIMESTAMP(), UPDATED_AT = CURRENT_TIMESTAMP()
            WHEN NOT MATCHED THEN INSERT (DATASET_ID, REFERENCE_NAME, BINDING_STATUS, BOUND_AT)
                VALUES (src.DID, src.RN, 'BOUND', CURRENT_TIMESTAMP());
        WHEN 'REMOVE' THEN
            SELECT SYSTEM$REMOVE_REFERENCE(:ref_name, :ref_or_alias);
            UPDATE CONFIG.TABLE_BINDINGS SET BINDING_STATUS = 'REMOVED', UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE REFERENCE_NAME = :ref_name;
        WHEN 'CLEAR' THEN
            SELECT SYSTEM$REMOVE_ALL_REFERENCES(:ref_name);
            DELETE FROM CONFIG.TABLE_BINDINGS WHERE REFERENCE_NAME = :ref_name;
    END CASE;
    RETURN NULL;
END;

GRANT USAGE ON PROCEDURE CONFIG.REGISTER_WAREHOUSE_REFERENCE(STRING, STRING, STRING) TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON PROCEDURE CONFIG.REGISTER_STAGE_REFERENCE(STRING, STRING, STRING) TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON PROCEDURE CONFIG.REGISTER_TABLE_BINDING(STRING, STRING, STRING) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 8. APPROVE_RECOMMENDATION (user-facing procedure)
-- ============================================================================
CREATE OR REPLACE PROCEDURE CORE.APPROVE_RECOMMENDATION(
    p_recommendation_id VARCHAR, p_approver VARCHAR, p_approved BOOLEAN
)
RETURNS VARCHAR LANGUAGE SQL EXECUTE AS OWNER
AS
BEGIN
    MERGE INTO CONFIG.RECOMMENDATION_APPROVALS tgt
    USING (SELECT :p_recommendation_id AS REC_ID) src ON tgt.RECOMMENDATION_ID = src.REC_ID
    WHEN MATCHED THEN UPDATE SET
        APPROVED = :p_approved, APPROVED_BY = :p_approver, DECIDED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (RECOMMENDATION_ID, APPROVED, APPROVED_BY, DECIDED_AT)
        VALUES (:p_recommendation_id, :p_approved, :p_approver, CURRENT_TIMESTAMP());
    IF (p_approved) THEN
        RETURN 'Recommendation ' || :p_recommendation_id || ' approved by ' || :p_approver;
    ELSE
        RETURN 'Recommendation ' || :p_recommendation_id || ' rejected by ' || :p_approver;
    END IF;
END;

GRANT USAGE ON PROCEDURE CORE.APPROVE_RECOMMENDATION(VARCHAR, VARCHAR, BOOLEAN) TO APPLICATION ROLE APP_USER;
GRANT USAGE ON PROCEDURE CORE.APPROVE_RECOMMENDATION(VARCHAR, VARCHAR, BOOLEAN) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 9. RESET_TO_DEMO — resets DATA views to SHARED_DATA
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RESET_TO_DEMO()
RETURNS VARCHAR LANGUAGE SQL EXECUTE AS OWNER
AS
BEGIN
    CREATE OR REPLACE VIEW DATA.DISRUPTIONS COPY GRANTS AS SELECT * FROM SHARED_DATA.DISRUPTIONS;
    CREATE OR REPLACE VIEW DATA.AI_RECOMMENDATIONS COPY GRANTS AS SELECT * FROM SHARED_DATA.AI_RECOMMENDATIONS;
    CREATE OR REPLACE VIEW DATA.SUPPLIER_RISK COPY GRANTS AS SELECT * FROM SHARED_DATA.SUPPLIER_RISK;
    CREATE OR REPLACE VIEW DATA.INVENTORY COPY GRANTS AS SELECT * FROM SHARED_DATA.INVENTORY;
    CREATE OR REPLACE VIEW DATA.LOGISTICS COPY GRANTS AS SELECT * FROM SHARED_DATA.LOGISTICS;
    CREATE OR REPLACE VIEW DATA.KPI_SUMMARY COPY GRANTS AS SELECT * FROM SHARED_DATA.KPI_SUMMARY;

    UPDATE CONFIG.DATA_SOURCE_STATUS SET
        CURRENT_MODE = 'DEMO', LAST_REBUILD_TS = CURRENT_TIMESTAMP(),
        LAST_REBUILD_STATUS = 'SUCCESS', UPDATED_AT = CURRENT_TIMESTAMP();

    UPDATE CONFIG.APP_SETTINGS SET SETTING_VALUE = 'DEMO', UPDATED_AT = CURRENT_TIMESTAMP()
    WHERE SETTING_KEY = 'APP_MODE';

    RETURN 'All DATA views reset to demo (SHARED_DATA)';
END;

GRANT USAGE ON PROCEDURE CONFIG.RESET_TO_DEMO() TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 10. APPLY_CONFIGURATION — single orchestration entry point
-- Validates, rebuilds DATA views, updates capabilities, logs results.
-- Internally orchestrates: validate → generate → rebuild → update capabilities.
-- Business transformations (risk scores, delay calcs) live in SQL templates here.
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.APPLY_CONFIGURATION(p_scope VARCHAR DEFAULT 'ALL')
RETURNS VARIANT LANGUAGE SQL EXECUTE AS OWNER
AS
$$
DECLARE
    v_app_mode VARCHAR;
    v_datasets_rebuilt ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_datasets_failed ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_issues ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_dataset_id VARCHAR;
    v_reference_name VARCHAR;
    v_data_view VARCHAR;
    v_demo_source VARCHAR;
    v_select_sql VARCHAR;
    v_view_sql VARCHAR;
    c_datasets CURSOR FOR
        SELECT DATASET_ID, REFERENCE_NAME, DATA_VIEW, DEMO_SOURCE
        FROM CONFIG.DATASET_REGISTRY
        WHERE IS_CUSTOMER_BINDABLE = TRUE
          AND (p_scope = 'ALL' OR DATASET_ID = :p_scope);
BEGIN
    -- Read current mode
    SELECT SETTING_VALUE INTO :v_app_mode FROM CONFIG.APP_SETTINGS WHERE SETTING_KEY = 'APP_MODE';

    IF (v_app_mode = 'DEMO') THEN
        CALL CONFIG.RESET_TO_DEMO();
        RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'mode', 'DEMO', 'message', 'Reset to demo data');
    END IF;

    -- ══════════════════════════════════════════════════════════════════
    -- CONSUMER MODE: Per-dataset rebuild from column mappings
    -- ══════════════════════════════════════════════════════════════════

    FOR record IN c_datasets DO
        v_dataset_id := record.DATASET_ID;
        v_reference_name := record.REFERENCE_NAME;
        v_data_view := record.DATA_VIEW;
        v_demo_source := record.DEMO_SOURCE;

        -- Skip datasets without a bound reference or without mappings
        LET v_binding_count INTEGER := 0;
        SELECT COUNT(*) INTO :v_binding_count
        FROM CONFIG.TABLE_BINDINGS
        WHERE DATASET_ID = :v_dataset_id AND BINDING_STATUS = 'BOUND';

        IF (v_binding_count = 0) THEN
            -- Not bound — ensure it stays on demo
            CONTINUE;
        END IF;

        LET v_mapping_count INTEGER := 0;
        SELECT COUNT(*) INTO :v_mapping_count
        FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = :v_dataset_id;

        IF (v_mapping_count = 0) THEN
            -- Bound but not mapped — skip
            v_issues := ARRAY_APPEND(:v_issues, OBJECT_CONSTRUCT('dataset', :v_dataset_id, 'issue', 'Bound but no column mappings saved'));
            CONTINUE;
        END IF;

        -- ── BUILD SELECT CLAUSE FROM MAPPINGS ──
        -- Read mapped columns and construct SELECT
        LET v_cols VARCHAR := '';
        LET c_mappings CURSOR FOR
            SELECT FIELD_NAME, SOURCE_COLUMN
            FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = :v_dataset_id
            ORDER BY FIELD_NAME;

        FOR m IN c_mappings DO
            IF (LENGTH(:v_cols) > 0) THEN
                v_cols := :v_cols || ', ';
            END IF;
            v_cols := :v_cols || '"' || m.SOURCE_COLUMN || '" AS "' || m.FIELD_NAME || '"';
        END FOR;

        -- ── ADD COMPUTED COLUMNS FROM FIELD_REGISTRY ──
        LET c_computed CURSOR FOR
            SELECT FIELD_NAME, COMPUTE_EXPR
            FROM CONFIG.FIELD_REGISTRY
            WHERE DATASET_ID = :v_dataset_id AND IS_COMPUTED = TRUE AND COMPUTE_EXPR IS NOT NULL;

        FOR comp IN c_computed DO
            v_cols := :v_cols || ', ' || comp.COMPUTE_EXPR || ' AS "' || comp.FIELD_NAME || '"';
        END FOR;

        -- ── ADD MART_REFRESH_TS ──
        v_cols := :v_cols || ', CURRENT_TIMESTAMP() AS "MART_REFRESH_TS"';

        -- ── BUILD FULL VIEW SQL ──
        v_view_sql := 'CREATE OR REPLACE VIEW ' || :v_data_view || ' COPY GRANTS AS SELECT ' || :v_cols || ' FROM REFERENCE(''' || :v_reference_name || ''')';

        -- ── EXECUTE REBUILD ──
        BEGIN
            EXECUTE IMMEDIATE :v_view_sql;

            -- Verify the view works
            EXECUTE IMMEDIATE 'SELECT COUNT(*) AS CNT FROM ' || :v_data_view;

            -- Update status
            UPDATE CONFIG.DATA_SOURCE_STATUS SET
                CURRENT_MODE = 'CONSUMER',
                LAST_REBUILD_TS = CURRENT_TIMESTAMP(),
                LAST_REBUILD_STATUS = 'SUCCESS',
                LAST_REBUILD_ERROR = NULL,
                MAPPING_VERSION = (SELECT COALESCE(MAX(MAPPING_VERSION), 1) FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = :v_dataset_id),
                UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE DATASET_ID = :v_dataset_id;

            v_datasets_rebuilt := ARRAY_APPEND(:v_datasets_rebuilt, :v_dataset_id);

        EXCEPTION WHEN OTHER THEN
            -- ── ROLLBACK: Reset this dataset to demo source ──
            LET v_rollback_sql VARCHAR := 'CREATE OR REPLACE VIEW ' || :v_data_view || ' COPY GRANTS AS SELECT * FROM ' || :v_demo_source;
            EXECUTE IMMEDIATE :v_rollback_sql;

            UPDATE CONFIG.DATA_SOURCE_STATUS SET
                CURRENT_MODE = 'DEMO',
                LAST_REBUILD_TS = CURRENT_TIMESTAMP(),
                LAST_REBUILD_STATUS = 'FAILED',
                LAST_REBUILD_ERROR = :SQLERRM,
                UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE DATASET_ID = :v_dataset_id;

            v_datasets_failed := ARRAY_APPEND(:v_datasets_failed, OBJECT_CONSTRUCT('dataset', :v_dataset_id, 'error', :SQLERRM));
        END;
    END FOR;

    -- ══════════════════════════════════════════════════════════════════
    -- UPDATE CAPABILITIES
    -- ══════════════════════════════════════════════════════════════════
    UPDATE CONFIG.CAPABILITIES cap SET
        DATA_SOURCE = CASE
            WHEN (SELECT COUNT(*) FROM CONFIG.DATA_SOURCE_STATUS dss
                  WHERE dss.CURRENT_MODE = 'CONSUMER'
                    AND CONTAINS(cap.REQUIRED_DATASETS, dss.DATASET_ID)) > 0
            THEN 'CONSUMER'
            ELSE 'DEMO'
        END,
        UPDATED_AT = CURRENT_TIMESTAMP()
    WHERE cap.CAPABILITY_ID != 'settings';

    -- ══════════════════════════════════════════════════════════════════
    -- LOG & RETURN
    -- ══════════════════════════════════════════════════════════════════
    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'CONFIGURATION', 'APPLY', OBJECT_CONSTRUCT(
        'scope', :p_scope, 'mode', :v_app_mode,
        'rebuilt', :v_datasets_rebuilt, 'failed', :v_datasets_failed,
        'timestamp', CURRENT_TIMESTAMP()::STRING
    );

    LET v_status VARCHAR := CASE
        WHEN ARRAY_SIZE(:v_datasets_failed) > 0 AND ARRAY_SIZE(:v_datasets_rebuilt) > 0 THEN 'PARTIAL'
        WHEN ARRAY_SIZE(:v_datasets_failed) > 0 THEN 'FAILED'
        ELSE 'SUCCESS'
    END;

    RETURN OBJECT_CONSTRUCT(
        'status', :v_status,
        'mode', 'CONSUMER',
        'datasets_rebuilt', :v_datasets_rebuilt,
        'datasets_failed', :v_datasets_failed,
        'issues', :v_issues
    );
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.APPLY_CONFIGURATION(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 11. SEED_METADATA — populates registry tables with ASCEND dataset definitions
-- Idempotent via MERGE (WHEN NOT MATCHED THEN INSERT). Safe to call on every
-- install and upgrade. Returns structured result for diagnostics.
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.SEED_METADATA()
RETURNS VARIANT LANGUAGE SQL EXECUTE AS OWNER
AS
$$
DECLARE
    v_settings_before INTEGER;
    v_settings_after INTEGER;
    v_datasets_before INTEGER;
    v_datasets_after INTEGER;
    v_fields_before INTEGER;
    v_fields_after INTEGER;
    v_rules_before INTEGER;
    v_rules_after INTEGER;
    v_capabilities_before INTEGER;
    v_capabilities_after INTEGER;
BEGIN
    -- Capture counts before seeding
    SELECT COUNT(*) INTO :v_settings_before FROM CONFIG.APP_SETTINGS;
    SELECT COUNT(*) INTO :v_datasets_before FROM CONFIG.DATASET_REGISTRY;
    SELECT COUNT(*) INTO :v_fields_before FROM CONFIG.FIELD_REGISTRY;
    SELECT COUNT(*) INTO :v_rules_before FROM CONFIG.VALIDATION_RULES;
    SELECT COUNT(*) INTO :v_capabilities_before FROM CONFIG.CAPABILITIES;

    -- ── APP_SETTINGS (idempotent) ──
    MERGE INTO CONFIG.APP_SETTINGS tgt USING (
        SELECT * FROM VALUES
            ('APP_VERSION', '1.0.0'),
            ('SCHEMA_VERSION', '1'),
            ('HAS_CONSUMER_CONFIGURATION', 'FALSE'),
            ('CONSUMER_WAREHOUSE', NULL),
            ('SOURCE_STAGE', NULL),
            ('LAST_CONFIGURATION_APPLIED', NULL)
    ) src(K, V) ON tgt.SETTING_KEY = src.K
    WHEN NOT MATCHED THEN INSERT (SETTING_KEY, SETTING_VALUE) VALUES (src.K, src.V);

    -- ── DATASET_REGISTRY ──
    MERGE INTO CONFIG.DATASET_REGISTRY tgt USING (
        SELECT * FROM VALUES
            ('SUPPLIERS', 'Suppliers', 'Supplier/vendor master data for risk analysis', 'customer_suppliers', 'SHARED_DATA.SUPPLIER_RISK', 'DATA.SUPPLIER_RISK', 'CORE.SUPPLIER_RISK', TRUE, TRUE, 10),
            ('SHIPMENTS', 'Shipments', 'Purchase orders and shipments for disruption detection', 'customer_shipments', 'SHARED_DATA.DISRUPTIONS', 'DATA.DISRUPTIONS', 'CORE.DISRUPTIONS', TRUE, TRUE, 20),
            ('INVENTORY', 'Inventory', 'Stock levels for stockout risk analysis', 'customer_inventory', 'SHARED_DATA.INVENTORY', 'DATA.INVENTORY', 'CORE.INVENTORY', TRUE, FALSE, 30),
            ('LOGISTICS', 'Logistics', 'Shipment logistics and carrier performance', 'customer_shipments', 'SHARED_DATA.LOGISTICS', 'DATA.LOGISTICS', 'CORE.LOGISTICS', TRUE, FALSE, 35),
            ('AI_RECOMMENDATIONS', 'AI Recommendations', 'System-generated supply chain recommendations', NULL, 'SHARED_DATA.AI_RECOMMENDATIONS', 'DATA.AI_RECOMMENDATIONS', 'CORE.AI_RECOMMENDATIONS', FALSE, FALSE, 40),
            ('KPI_SUMMARY', 'KPI Summary', 'Aggregated operational KPIs', NULL, 'SHARED_DATA.KPI_SUMMARY', 'DATA.KPI_SUMMARY', 'CORE.KPI_SUMMARY', FALSE, FALSE, 50)
    ) src(ID, DN, D, RN, DS, DV, CV, CB, RQ, SO)
    ON tgt.DATASET_ID = src.ID
    WHEN NOT MATCHED THEN INSERT (DATASET_ID, DISPLAY_NAME, DESCRIPTION, REFERENCE_NAME, DEMO_SOURCE, DATA_VIEW, CORE_VIEW, IS_CUSTOMER_BINDABLE, IS_REQUIRED, SORT_ORDER)
        VALUES (src.ID, src.DN, src.D, src.RN, src.DS, src.DV, src.CV, src.CB, src.RQ, src.SO);

    -- ── FIELD_REGISTRY: SUPPLIERS ──
    -- Aligned with ASCEND_DB.BRONZE.SUPPLIERS actual columns
    MERGE INTO CONFIG.FIELD_REGISTRY tgt USING (
        SELECT * FROM VALUES
            ('SUPPLIERS', 'SUPPLIER_ID', 'Supplier ID', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'supplier_id,vendor_id,supplier_code,vendor_code,supp_id', 'Unique supplier identifier', 1),
            ('SUPPLIERS', 'SUPPLIER_NAME', 'Supplier Name', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'supplier_name,vendor_name,supplier,vendor,company_name,name', 'Supplier or vendor name', 2),
            ('SUPPLIERS', 'COUNTRY', 'Country', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'country,supplier_country,vendor_country,nation,location_country', 'Supplier country', 3),
            ('SUPPLIERS', 'REGION', 'Region', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'region,geo_region,territory,zone', 'Geographic region', 4),
            ('SUPPLIERS', 'CATEGORY', 'Category', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'category,supplier_type,vendor_type,segment,classification', 'Supplier category or type', 5),
            ('SUPPLIERS', 'CERTIFICATION', 'Certification', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'certification,cert_level,certified,iso_cert,quality_cert', 'Supplier certification level', 6),
            ('SUPPLIERS', 'RISK_TIER', 'Risk Tier', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'risk_tier,risk_level,risk_category', 'Supplier risk tier', 7),
            ('SUPPLIERS', 'RISK_SCORE', 'Risk Score', 'NUMBER', FALSE, FALSE, NULL, NULL, 'risk_score,composite_risk_score,risk_rating', 'Supplier risk score', 8),
            ('SUPPLIERS', 'ON_TIME_DELIVERY_PCT', 'On-Time Delivery %', 'NUMBER', FALSE, FALSE, NULL, NULL, 'on_time_delivery_pct,otd_pct,delivery_rate,on_time_pct', 'On-time delivery percentage', 9),
            ('SUPPLIERS', 'QUALITY_SCORE', 'Quality Score', 'NUMBER', FALSE, FALSE, NULL, NULL, 'quality_score,quality_rating,quality_pct', 'Supplier quality score', 10),
            ('SUPPLIERS', 'LEAD_TIME_DAYS', 'Lead Time (Days)', 'NUMBER', FALSE, FALSE, NULL, '0', 'lead_time_days,avg_lead_time,lead_time,delivery_days', 'Average lead time in days', 11),
            ('SUPPLIERS', 'IS_ACTIVE', 'Is Active', 'BOOLEAN', FALSE, FALSE, NULL, NULL, 'is_active,active,enabled', 'Whether supplier is active', 12),
            ('SUPPLIERS', 'ANNUAL_SPEND_USD', 'Annual Spend (USD)', 'NUMBER', FALSE, FALSE, NULL, NULL, 'annual_spend_usd,total_spend,spend_usd,annual_spend', 'Annual spend with supplier', 13),
            ('SUPPLIERS', 'SUPPLIER_TIER', 'Supplier Tier', 'NUMBER', FALSE, FALSE, NULL, NULL, 'supplier_tier,tier,vendor_tier,partner_tier', 'Supplier tier level', 14),
            ('SUPPLIERS', 'DEFECT_RATE_PPM', 'Defect Rate (PPM)', 'NUMBER', FALSE, FALSE, NULL, NULL, 'defect_rate_ppm,defect_rate,ppm,defects_per_million', 'Defect rate in parts per million', 15),
            ('SUPPLIERS', 'DISRUPTION_HISTORY_COUNT', 'Disruption Count', 'NUMBER', FALSE, FALSE, NULL, NULL, 'disruption_history_count,disruption_count,disruptions,incident_count', 'Historical disruption count', 16),
            ('SUPPLIERS', 'RISK_RANK', 'Risk Rank', 'NUMBER', FALSE, TRUE, 'ROW_NUMBER() OVER (ORDER BY SUPPLIER_NAME)', NULL, NULL, 'Computed risk ranking', 20),
            ('SUPPLIERS', 'COMPOSITE_RISK_SCORE', 'Composite Risk Score', 'NUMBER', FALSE, TRUE, 'COALESCE(RISK_SCORE, 50.0)', NULL, NULL, 'Computed composite risk', 21)
    ) src(DID, FN, DN, DT, RQ, IC, CE, DV, SY, DS, SO)
    ON tgt.DATASET_ID = src.DID AND tgt.FIELD_NAME = src.FN
    WHEN NOT MATCHED THEN INSERT (DATASET_ID, FIELD_NAME, DISPLAY_NAME, DATA_TYPE, IS_REQUIRED, IS_COMPUTED, COMPUTE_EXPR, DEFAULT_VALUE, SYNONYMS, DESCRIPTION, SORT_ORDER) VALUES (src.DID, src.FN, src.DN, src.DT, src.RQ, src.IC, src.CE, src.DV, src.SY, src.DS, src.SO);

    -- ── FIELD_REGISTRY: SHIPMENTS ──
    -- Aligned with ASCEND_DB.BRONZE.SHIPMENT_TRACKING columns
    MERGE INTO CONFIG.FIELD_REGISTRY tgt USING (
        SELECT * FROM VALUES
            ('SHIPMENTS', 'SHIPMENT_ID', 'Shipment ID', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'shipment_id,tracking_id,consignment_id,shipment_ref', 'Unique shipment identifier', 1),
            ('SHIPMENTS', 'PO_ID', 'Purchase Order ID', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'po_id,purchase_order_id,po_number,sap_po_number', 'Purchase order identifier', 2),
            ('SHIPMENTS', 'CARRIER', 'Carrier', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'carrier,carrier_name,logistics_provider,shipper,carrier_code', 'Shipping carrier', 3),
            ('SHIPMENTS', 'TRANSPORT_MODE', 'Transport Mode', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'transport_mode,mode,shipping_mode,transport_type,modality', 'Mode of transport (air, sea, road, rail)', 4),
            ('SHIPMENTS', 'STATUS', 'Status', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'status,shipment_status,delivery_status,state', 'Current shipment status', 5),
            ('SHIPMENTS', 'ORIGIN_PORT', 'Origin', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'origin_port,ship_from,source_location,origin,departure_port', 'Origin port or location', 6),
            ('SHIPMENTS', 'DESTINATION_PORT', 'Destination', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'destination_port,ship_to,delivery_location,destination,arrival_port', 'Destination port or location', 7),
            ('SHIPMENTS', 'DEPARTURE_TS', 'Departure Date', 'TIMESTAMP', FALSE, FALSE, NULL, NULL, 'departure_ts,ship_date,departure_date,shipped_date', 'Departure timestamp', 8),
            ('SHIPMENTS', 'ESTIMATED_ARRIVAL_TS', 'Expected Delivery', 'TIMESTAMP', FALSE, FALSE, NULL, NULL, 'estimated_arrival_ts,eta,arrival_date,delivery_date,due_date', 'Expected delivery date', 9),
            ('SHIPMENTS', 'ACTUAL_ARRIVAL_TS', 'Actual Delivery', 'TIMESTAMP', FALSE, FALSE, NULL, NULL, 'actual_arrival_ts,actual_delivery_date,delivered_date,received_date', 'Actual delivery date', 10),
            ('SHIPMENTS', 'DELAY_DAYS', 'Delay (Days)', 'NUMBER', TRUE, FALSE, NULL, NULL, 'delay_days,delivery_delay_days,late_days', 'Delivery delay in days', 11),
            ('SHIPMENTS', 'TRACKING_NUMBER', 'Tracking Number', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'tracking_number,tracking_no,awb,bill_of_lading,bol', 'Tracking or AWB number', 12),
            ('SHIPMENTS', 'FREIGHT_COST_USD', 'Freight Cost (USD)', 'NUMBER', FALSE, FALSE, NULL, '0', 'freight_cost_usd,total_value_usd,shipping_cost,freight_charge,cost_usd', 'Freight cost in USD', 13),
            ('SHIPMENTS', 'DISRUPTION_FLAG', 'Disruption Flag', 'BOOLEAN', FALSE, FALSE, NULL, NULL, 'disruption_flag,is_disrupted,disrupted,has_disruption', 'Whether shipment has disruption', 14),
            ('SHIPMENTS', 'DELAY_PROBABILITY', 'Delay Probability', 'NUMBER', FALSE, FALSE, NULL, NULL, 'delay_probability,delay_risk,risk_probability,delay_pct', 'Predicted delay probability', 15)
    ) src(DID, FN, DN, DT, RQ, IC, CE, DV, SY, DS, SO)
    ON tgt.DATASET_ID = src.DID AND tgt.FIELD_NAME = src.FN
    WHEN NOT MATCHED THEN INSERT (DATASET_ID, FIELD_NAME, DISPLAY_NAME, DATA_TYPE, IS_REQUIRED, IS_COMPUTED, COMPUTE_EXPR, DEFAULT_VALUE, SYNONYMS, DESCRIPTION, SORT_ORDER) VALUES (src.DID, src.FN, src.DN, src.DT, src.RQ, src.IC, src.CE, src.DV, src.SY, src.DS, src.SO);

    -- ── FIELD_REGISTRY: INVENTORY ──
    -- Aligned with ASCEND_DB.BRONZE.INVENTORY_LEVELS columns
    MERGE INTO CONFIG.FIELD_REGISTRY tgt USING (
        SELECT * FROM VALUES
            ('INVENTORY', 'INVENTORY_ID', 'Inventory ID', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'inventory_id,inv_id,stock_id,record_id', 'Unique inventory record identifier', 1),
            ('INVENTORY', 'MATERIAL_ID', 'Material ID', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'material_id,sku,sku_id,item_id,product_id,part_number', 'Material or SKU identifier', 2),
            ('INVENTORY', 'PLANT_CODE', 'Plant/Location', 'VARCHAR', FALSE, FALSE, NULL, '''DEFAULT''', 'plant_code,warehouse_id,location_id,site_code,facility', 'Plant or warehouse code', 3),
            ('INVENTORY', 'STORAGE_LOCATION', 'Storage Location', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'storage_location,bin_location,slot,storage_bin,loc_code', 'Storage location within plant', 4),
            ('INVENTORY', 'SNAPSHOT_DATE', 'Snapshot Date', 'TIMESTAMP', FALSE, FALSE, NULL, NULL, 'snapshot_date,as_of_date,record_date,inventory_date,stock_date', 'Date of inventory snapshot', 5),
            ('INVENTORY', 'UNRESTRICTED_QTY', 'Quantity On Hand', 'NUMBER', TRUE, FALSE, NULL, '0', 'unrestricted_qty,qty_on_hand,stock_qty,available_qty,on_hand,current_stock', 'Available stock quantity', 6),
            ('INVENTORY', 'IN_TRANSIT_QTY', 'In Transit', 'NUMBER', FALSE, FALSE, NULL, '0', 'in_transit_qty,in_transit,transit_qty', 'Quantity in transit', 7),
            ('INVENTORY', 'TOTAL_VALUE_USD', 'Inventory Value (USD)', 'NUMBER', FALSE, FALSE, NULL, NULL, 'total_value_usd,inventory_value,stock_value,value_usd', 'Total inventory value', 8),
            ('INVENTORY', 'DAYS_OF_SUPPLY', 'Days of Supply', 'NUMBER', FALSE, FALSE, NULL, NULL, 'days_of_supply,dos,supply_days,coverage_days', 'Days of supply remaining', 9),
            ('INVENTORY', 'INVENTORY_TURNS', 'Inventory Turns', 'NUMBER', FALSE, FALSE, NULL, NULL, 'inventory_turns,turns,turnover,turnover_rate', 'Inventory turnover rate', 10),
            ('INVENTORY', 'REORDER_TRIGGERED', 'Reorder Triggered', 'BOOLEAN', FALSE, FALSE, NULL, NULL, 'reorder_triggered,needs_reorder,below_rop,reorder_flag', 'Whether reorder point is breached', 11),
            ('INVENTORY', 'STOCKOUT_FLAG', 'Stockout Flag', 'BOOLEAN', FALSE, FALSE, NULL, NULL, 'stockout_flag,is_stockout,out_of_stock', 'Whether item is stocked out', 12),
            ('INVENTORY', 'ABC_CLASS', 'ABC Class', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'abc_class,abc_category,classification', 'ABC inventory classification', 13)
    ) src(DID, FN, DN, DT, RQ, IC, CE, DV, SY, DS, SO)
    ON tgt.DATASET_ID = src.DID AND tgt.FIELD_NAME = src.FN
    WHEN NOT MATCHED THEN INSERT (DATASET_ID, FIELD_NAME, DISPLAY_NAME, DATA_TYPE, IS_REQUIRED, IS_COMPUTED, COMPUTE_EXPR, DEFAULT_VALUE, SYNONYMS, DESCRIPTION, SORT_ORDER) VALUES (src.DID, src.FN, src.DN, src.DT, src.RQ, src.IC, src.CE, src.DV, src.SY, src.DS, src.SO);

    -- ── FIELD_REGISTRY: LOGISTICS ──
    -- Aligned with ASCEND_DB.BRONZE.LOGISTICS_EVENTS columns
    MERGE INTO CONFIG.FIELD_REGISTRY tgt USING (
        SELECT * FROM VALUES
            ('LOGISTICS', 'EVENT_ID', 'Event ID', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'event_id,logistics_event_id,tracking_event_id', 'Unique logistics event identifier', 1),
            ('LOGISTICS', 'SHIPMENT_ID', 'Shipment ID', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'shipment_id,tracking_id,consignment_id,shipment_ref', 'Related shipment identifier', 2),
            ('LOGISTICS', 'EVENT_TYPE', 'Event Type', 'VARCHAR', TRUE, FALSE, NULL, NULL, 'event_type,event_name,milestone_type,status,event_code', 'Type of logistics event', 3),
            ('LOGISTICS', 'EVENT_TS', 'Event Timestamp', 'TIMESTAMP', TRUE, FALSE, NULL, NULL, 'event_ts,event_timestamp,event_date,event_time,occurred_at', 'When the event occurred', 4),
            ('LOGISTICS', 'LOCATION_CODE', 'Location Code', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'location_code,location_id,port_code,facility_code,hub_code', 'Location code where event occurred', 5),
            ('LOGISTICS', 'LOCATION_COUNTRY', 'Location Country', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'location_country,country,country_code,event_country', 'Country of event location', 6),
            ('LOGISTICS', 'CARRIER_CODE', 'Carrier Code', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'carrier_code,carrier,carrier_id,carrier_name,logistics_provider', 'Carrier or logistics provider code', 7),
            ('LOGISTICS', 'EXCEPTION_CODE', 'Exception Code', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'exception_code,error_code,delay_code,issue_code', 'Exception or delay reason code', 8),
            ('LOGISTICS', 'EXCEPTION_DESC', 'Exception Description', 'VARCHAR', FALSE, FALSE, NULL, NULL, 'exception_desc,exception_description,error_desc,delay_reason,issue_description', 'Description of the exception', 9),
            ('LOGISTICS', 'UPDATED_ETA', 'Updated ETA', 'TIMESTAMP', FALSE, FALSE, NULL, NULL, 'updated_eta,revised_eta,new_eta,estimated_arrival', 'Revised estimated time of arrival', 10),
            ('LOGISTICS', 'IS_MILESTONE', 'Is Milestone', 'BOOLEAN', FALSE, FALSE, NULL, NULL, 'is_milestone,milestone_flag,is_key_event', 'Whether this is a milestone event', 11)
    ) src(DID, FN, DN, DT, RQ, IC, CE, DV, SY, DS, SO)
    ON tgt.DATASET_ID = src.DID AND tgt.FIELD_NAME = src.FN
    WHEN NOT MATCHED THEN INSERT (DATASET_ID, FIELD_NAME, DISPLAY_NAME, DATA_TYPE, IS_REQUIRED, IS_COMPUTED, COMPUTE_EXPR, DEFAULT_VALUE, SYNONYMS, DESCRIPTION, SORT_ORDER) VALUES (src.DID, src.FN, src.DN, src.DT, src.RQ, src.IC, src.CE, src.DV, src.SY, src.DS, src.SO);

    -- ── VALIDATION_RULES ──
    MERGE INTO CONFIG.VALIDATION_RULES tgt USING (
        SELECT * FROM VALUES
            ('SUPPLIERS_ID_UNIQUE', 'SUPPLIERS', 'SUPPLIER_ID', 'UNIQUE', NULL, NULL, 'ERROR', 'Supplier IDs must be unique'),
            ('SUPPLIERS_NAME_NOTNULL', 'SUPPLIERS', 'SUPPLIER_NAME', 'NOT_NULL_RATIO', NULL, 0.95, 'ERROR', 'Supplier name must be non-null for 95%+ of rows'),
            ('SUPPLIERS_ROW_COUNT', 'SUPPLIERS', NULL, 'MIN_ROW_COUNT', NULL, 1.00, 'ERROR', 'Table must have at least 1 row'),
            ('SHIPMENTS_ID_UNIQUE', 'SHIPMENTS', 'SHIPMENT_ID', 'UNIQUE', NULL, NULL, 'ERROR', 'Shipment IDs must be unique'),
            ('SHIPMENTS_DATES_VALID', 'SHIPMENTS', NULL, 'EXPRESSION', 'DEPARTURE_TS <= ESTIMATED_ARRIVAL_TS', 0.90, 'WARN', 'Departure should precede estimated arrival for 90%+ of rows'),
            ('SHIPMENTS_ROW_COUNT', 'SHIPMENTS', NULL, 'MIN_ROW_COUNT', NULL, 1.00, 'ERROR', 'Table must have at least 1 row'),
            ('INVENTORY_ID_NOTNULL', 'INVENTORY', 'INVENTORY_ID', 'NOT_NULL_RATIO', NULL, 1.00, 'ERROR', 'Inventory ID must not be null'),
            ('INVENTORY_QTY_NONNEG', 'INVENTORY', 'UNRESTRICTED_QTY', 'EXPRESSION', 'UNRESTRICTED_QTY >= 0', 0.95, 'WARN', 'Quantity should be non-negative'),
            ('LOGISTICS_ID_UNIQUE', 'LOGISTICS', 'EVENT_ID', 'UNIQUE', NULL, NULL, 'ERROR', 'Logistics event IDs must be unique'),
            ('LOGISTICS_ROW_COUNT', 'LOGISTICS', NULL, 'MIN_ROW_COUNT', NULL, 1.00, 'ERROR', 'Table must have at least 1 row')
    ) src(RID, DID, FN, RT, RE, TH, SV, DS)
    ON tgt.RULE_ID = src.RID
    WHEN NOT MATCHED THEN INSERT VALUES (src.RID, src.DID, src.FN, src.RT, src.RE, src.TH, src.SV, src.DS);

    -- ── CAPABILITIES ──
    MERGE INTO CONFIG.CAPABILITIES tgt USING (
        SELECT * FROM VALUES
            ('control_tower', 'Control Tower', 'SHIPMENTS,AI_RECOMMENDATIONS', 'SUPPLIERS,KPI_SUMMARY', TRUE, 'DEMO'),
            ('disruptions', 'Disruptions', 'SHIPMENTS', NULL, TRUE, 'DEMO'),
            ('ai_recommendations', 'AI Recommendations', 'AI_RECOMMENDATIONS', NULL, TRUE, 'DEMO'),
            ('logistics', 'Logistics', 'SHIPMENTS', NULL, TRUE, 'DEMO'),
            ('suppliers', 'Suppliers', 'SUPPLIERS', NULL, TRUE, 'DEMO'),
            ('inventory', 'Inventory', 'INVENTORY', NULL, TRUE, 'DEMO'),
            ('kpi_analytics', 'KPI Analytics', 'KPI_SUMMARY', NULL, TRUE, 'DEMO'),
            ('settings', 'Settings', '', NULL, TRUE, 'SYSTEM')
    ) src(CID, PL, RD, OD, IA, DS)
    ON tgt.CAPABILITY_ID = src.CID
    WHEN NOT MATCHED THEN INSERT VALUES (src.CID, src.PL, src.RD, src.OD, src.IA, src.DS, CURRENT_TIMESTAMP());

    -- ── DATA_SOURCE_STATUS (initialize) ──
    MERGE INTO CONFIG.DATA_SOURCE_STATUS tgt USING (
        SELECT * FROM VALUES
            ('SUPPLIERS', 'DEMO', 'DATA.SUPPLIER_RISK', NULL, 0, 0),
            ('SHIPMENTS', 'DEMO', 'DATA.DISRUPTIONS', NULL, 0, 0),
            ('INVENTORY', 'DEMO', 'DATA.INVENTORY', NULL, 0, 0),
            ('LOGISTICS', 'DEMO', 'DATA.LOGISTICS', NULL, 0, 0),
            ('AI_RECOMMENDATIONS', 'DEMO', 'DATA.AI_RECOMMENDATIONS', NULL, 0, 0),
            ('KPI_SUMMARY', 'DEMO', 'DATA.KPI_SUMMARY', NULL, 0, 0)
    ) src(DID, CM, DVN, RN, MV, VV)
    ON tgt.DATASET_ID = src.DID
    WHEN NOT MATCHED THEN INSERT (DATASET_ID, CURRENT_MODE, DATA_VIEW_NAME, REFERENCE_NAME, MAPPING_VERSION, VALIDATION_VERSION)
        VALUES (src.DID, src.CM, src.DVN, src.RN, src.MV, src.VV);

    -- Capture counts after seeding
    SELECT COUNT(*) INTO :v_settings_after FROM CONFIG.APP_SETTINGS;
    SELECT COUNT(*) INTO :v_datasets_after FROM CONFIG.DATASET_REGISTRY;
    SELECT COUNT(*) INTO :v_fields_after FROM CONFIG.FIELD_REGISTRY;
    SELECT COUNT(*) INTO :v_rules_after FROM CONFIG.VALIDATION_RULES;
    SELECT COUNT(*) INTO :v_capabilities_after FROM CONFIG.CAPABILITIES;

    RETURN OBJECT_CONSTRUCT(
        'status', 'SUCCESS',
        'settings_seeded', :v_settings_after - :v_settings_before,
        'settings_total', :v_settings_after,
        'datasets_seeded', :v_datasets_after - :v_datasets_before,
        'datasets_total', :v_datasets_after,
        'fields_seeded', :v_fields_after - :v_fields_before,
        'fields_total', :v_fields_after,
        'rules_seeded', :v_rules_after - :v_rules_before,
        'rules_total', :v_rules_after,
        'capabilities_seeded', :v_capabilities_after - :v_capabilities_before,
        'capabilities_total', :v_capabilities_after
    );
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.SEED_METADATA() TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 11b. FILE FORMATS — for stage ingestion
-- ============================================================================
CREATE FILE FORMAT IF NOT EXISTS DATA.ASCEND_CSV_FORMAT
    TYPE = 'CSV'
    PARSE_HEADER = TRUE
    FIELD_OPTIONALLY_ENCLOSED_BY = '"'
    NULL_IF = ('', 'NULL', 'null', 'NA', 'N/A', '#N/A')
    EMPTY_FIELD_AS_NULL = TRUE
    ERROR_ON_COLUMN_COUNT_MISMATCH = FALSE
    SKIP_BLANK_LINES = TRUE;

CREATE FILE FORMAT IF NOT EXISTS DATA.ASCEND_PARQUET_FORMAT
    TYPE = 'PARQUET';

-- 11b2. UPLOAD STAGE — internal stage for direct file uploads
CREATE STAGE IF NOT EXISTS DATA.UPLOAD_STAGE
    DIRECTORY = (ENABLE = TRUE)
    COMMENT = 'Internal stage for customer file uploads via ASCEND UI';


-- ============================================================================
-- 11c. MATERIALIZE_FROM_STAGE — ingest stage files into app-owned RAW tables
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.MATERIALIZE_FROM_STAGE(
    p_dataset_id VARCHAR,
    p_file_path VARCHAR,
    p_format VARCHAR
)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_raw_table VARCHAR;
    v_format_name VARCHAR;
    v_sql VARCHAR;
    v_count INTEGER;
    v_error VARCHAR DEFAULT '';
BEGIN
    -- Validate inputs
    IF (p_dataset_id IS NULL OR p_file_path IS NULL OR p_format IS NULL) THEN
        RETURN OBJECT_CONSTRUCT('status', 'ERROR', 'error', 'Missing required parameters');
    END IF;

    -- Determine target table and format
    v_raw_table := 'DATA.RAW_' || UPPER(p_dataset_id);

    IF (UPPER(p_format) = 'CSV') THEN
        v_format_name := 'ASCEND_APP_DB.FORMATS.ASCEND_CSV_FORMAT';
    ELSEIF (UPPER(p_format) IN ('PARQUET', 'SNAPPY')) THEN
        v_format_name := 'ASCEND_APP_DB.FORMATS.ASCEND_PARQUET_FORMAT';
    ELSE
        RETURN OBJECT_CONSTRUCT('status', 'ERROR', 'error', 'Unsupported format: ' || :p_format || '. Supported: CSV, PARQUET');
    END IF;

    -- Create or replace RAW table from stage file
    v_sql := 'CREATE OR REPLACE TABLE ' || v_raw_table || ' AS SELECT * FROM @REFERENCE(''source_stage'')/' || p_file_path || ' (FILE_FORMAT => ''' || v_format_name || ''')';

    BEGIN
        EXECUTE IMMEDIATE v_sql;
    EXCEPTION
        WHEN OTHER THEN
            v_error := SQLERRM;
            -- Log failure
            INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
            SELECT 'ERROR', 'MATERIALIZE_FROM_STAGE', OBJECT_CONSTRUCT(
                'dataset_id', :p_dataset_id, 'file_path', :p_file_path,
                'format', :p_format, 'error', :v_error,
                'ts', CURRENT_TIMESTAMP()::STRING
            );
            RETURN OBJECT_CONSTRUCT('status', 'ERROR', 'error', :v_error, 'dataset_id', :p_dataset_id);
    END;

    -- Get row count from the materialized table
    SELECT COUNT(*) INTO :v_count FROM IDENTIFIER(:v_raw_table);

    -- Update DATA_SOURCE_STATUS
    MERGE INTO CONFIG.DATA_SOURCE_STATUS tgt
    USING (SELECT :p_dataset_id AS DID) src ON tgt.DATASET_ID = src.DID
    WHEN MATCHED THEN UPDATE SET
        CURRENT_MODE = 'CONSUMER',
        LIFECYCLE_STATE = 'INGESTED',
        RAW_TABLE = :v_raw_table,
        FILE_PATH = :p_file_path,
        FILE_FORMAT = UPPER(:p_format),
        ROW_COUNT = :v_count,
        LAST_REBUILD_TS = CURRENT_TIMESTAMP(),
        LAST_REBUILD_STATUS = 'SUCCESS',
        LAST_REBUILD_ERROR = NULL,
        UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (DATASET_ID, CURRENT_MODE, LIFECYCLE_STATE, RAW_TABLE, FILE_PATH, FILE_FORMAT, ROW_COUNT, LAST_REBUILD_TS, LAST_REBUILD_STATUS)
        VALUES (:p_dataset_id, 'CONSUMER', 'INGESTED', :v_raw_table, :p_file_path, UPPER(:p_format), :v_count, CURRENT_TIMESTAMP(), 'SUCCESS');

    -- Update DATASET_REGISTRY source tracking
    UPDATE CONFIG.DATASET_REGISTRY
    SET RAW_TABLE = :v_raw_table, SOURCE_TYPE = 'STAGE'
    WHERE DATASET_ID = :p_dataset_id;

    -- Log success
    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'INGESTION', 'MATERIALIZE_SUCCESS', OBJECT_CONSTRUCT(
        'dataset_id', :p_dataset_id, 'file_path', :p_file_path,
        'format', UPPER(:p_format), 'raw_table', :v_raw_table,
        'row_count', :v_count, 'ts', CURRENT_TIMESTAMP()::STRING
    );

    RETURN OBJECT_CONSTRUCT(
        'status', 'SUCCESS',
        'dataset_id', :p_dataset_id,
        'raw_table', :v_raw_table,
        'row_count', :v_count,
        'file_path', :p_file_path,
        'format', UPPER(:p_format)
    );
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.MATERIALIZE_FROM_STAGE(VARCHAR, VARCHAR, VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 11e. UNIFIED MATERIALIZATION DISPATCHER
-- Single public API for all ingestion sources. Dispatches internally.
-- Supports multi-file merge via VARIANT array input.
-- Adds ingestion metadata columns to every RAW table.
-- Records all events in CONFIG.INGESTION_HISTORY.
-- ============================================================================

-- Internal materializer: TABLE source
CREATE OR REPLACE PROCEDURE CONFIG._MATERIALIZE_FROM_TABLE(
    p_dataset_id VARCHAR,
    p_source_location VARCHAR,
    p_batch_id VARCHAR
)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_raw_table VARCHAR;
    v_sql VARCHAR;
    v_count INTEGER;
    v_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
BEGIN
    v_raw_table := 'DATA.RAW_' || UPPER(:p_dataset_id);

    v_sql := 'CREATE OR REPLACE TABLE ' || :v_raw_table || ' AS SELECT *, '
        || '''' || :p_source_location || ''' AS _SOURCE_FILE, '
        || 'CURRENT_TIMESTAMP() AS _LOAD_TIMESTAMP, '
        || '''' || :p_batch_id || ''' AS _LOAD_BATCH_ID, '
        || '''TABLE'' AS _SOURCE_TYPE '
        || 'FROM ' || :p_source_location;

    EXECUTE IMMEDIATE :v_sql;
    SELECT COUNT(*) INTO :v_count FROM IDENTIFIER(:v_raw_table);

    RETURN OBJECT_CONSTRUCT(
        'status', 'SUCCESS',
        'raw_table', :v_raw_table,
        'row_count', :v_count,
        'duration_ms', TIMESTAMPDIFF(MILLISECOND, :v_start, CURRENT_TIMESTAMP())
    );
END;
$$;


-- Internal materializer: STAGE source (supports multi-file via loop)
-- Uses CREATE TABLE USING TEMPLATE + COPY INTO for both CSV and Parquet.
-- PARSE_HEADER (CSV) and Parquet both require COPY INTO + MATCH_BY_COLUMN_NAME
-- to produce named columns. SELECT * FROM @stage returns $1 VARIANT for Parquet
-- and fails entirely for CSV with PARSE_HEADER.
CREATE OR REPLACE PROCEDURE CONFIG._MATERIALIZE_FROM_STAGE(
    p_dataset_id VARCHAR,
    p_sources VARIANT,
    p_batch_id VARCHAR
)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_raw_table VARCHAR;
    v_sql VARCHAR;
    v_count INTEGER;
    v_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_num_files INTEGER;
    v_idx INTEGER DEFAULT 0;
    v_location VARCHAR;
    v_format VARCHAR;
    v_format_name VARCHAR;
    v_stage_path VARCHAR;
    v_stage_file VARCHAR;
BEGIN
    v_raw_table := 'DATA.RAW_' || UPPER(:p_dataset_id);
    v_num_files := ARRAY_SIZE(:p_sources);

    -- Determine format from first file
    v_format := UPPER(COALESCE(p_sources[0]['format']::VARCHAR, 'CSV'));
    IF (v_format = 'PARQUET') THEN
        v_format_name := 'ASCEND_APP_DB.FORMATS.ASCEND_PARQUET_FORMAT';
    ELSE
        v_format_name := 'ASCEND_APP_DB.FORMATS.ASCEND_CSV_FORMAT';
    END IF;

    -- Build stage file reference for first file (used for schema inference)
    v_location := p_sources[0]['location']::VARCHAR;
    v_stage_path := COALESCE(p_sources[0]['stage_path']::VARCHAR, '');
    IF (v_stage_path = '') THEN
        v_stage_file := '@REFERENCE(''source_stage'')/' || :v_location;
    ELSE
        v_stage_file := '@' || :v_stage_path || '/' || :v_location;
    END IF;

    -- Step 1: Create table structure from inferred schema
    v_sql := 'CREATE OR REPLACE TABLE ' || :v_raw_table || ' USING TEMPLATE (
        SELECT ARRAY_AGG(OBJECT_CONSTRUCT(''COLUMN_NAME'', COLUMN_NAME, ''TYPE'', TYPE, ''NULLABLE'', NULLABLE))
        FROM TABLE(INFER_SCHEMA(LOCATION => ''' || :v_stage_file || ''', FILE_FORMAT => ''' || :v_format_name || '''))
    )';
    EXECUTE IMMEDIATE :v_sql;

    -- Step 2: Add metadata columns
    ALTER TABLE IDENTIFIER(:v_raw_table) ADD COLUMN IF NOT EXISTS _SOURCE_FILE VARCHAR;
    ALTER TABLE IDENTIFIER(:v_raw_table) ADD COLUMN IF NOT EXISTS _LOAD_TIMESTAMP TIMESTAMP_NTZ;
    ALTER TABLE IDENTIFIER(:v_raw_table) ADD COLUMN IF NOT EXISTS _LOAD_BATCH_ID VARCHAR;
    ALTER TABLE IDENTIFIER(:v_raw_table) ADD COLUMN IF NOT EXISTS _SOURCE_TYPE VARCHAR;

    -- Step 3: COPY INTO for each file (handles both CSV and Parquet with named columns)
    WHILE (v_idx < v_num_files) DO
        v_location := p_sources[:v_idx]['location']::VARCHAR;
        v_stage_path := COALESCE(p_sources[:v_idx]['stage_path']::VARCHAR, '');

        IF (v_stage_path = '') THEN
            v_stage_file := '@REFERENCE(''source_stage'')/' || :v_location;
        ELSE
            v_stage_file := '@' || :v_stage_path || '/' || :v_location;
        END IF;

        v_sql := 'COPY INTO ' || :v_raw_table || ' FROM ' || :v_stage_file
            || ' FILE_FORMAT = (FORMAT_NAME = ''' || :v_format_name || ''')'
            || ' MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE'
            || ' ON_ERROR = CONTINUE';
        EXECUTE IMMEDIATE :v_sql;

        -- Update metadata for loaded rows (rows from this file have NULL _SOURCE_FILE)
        v_sql := 'UPDATE ' || :v_raw_table || ' SET '
            || '_SOURCE_FILE = ''' || :v_location || ''', '
            || '_LOAD_TIMESTAMP = CURRENT_TIMESTAMP(), '
            || '_LOAD_BATCH_ID = ''' || :p_batch_id || ''', '
            || '_SOURCE_TYPE = ''STAGE'' '
            || 'WHERE _SOURCE_FILE IS NULL';
        EXECUTE IMMEDIATE :v_sql;

        v_idx := :v_idx + 1;
    END WHILE;

    SELECT COUNT(*) INTO :v_count FROM IDENTIFIER(:v_raw_table);

    -- Guard: if 0 rows loaded, drop the table to prevent stale data reuse
    IF (v_count = 0) THEN
        EXECUTE IMMEDIATE 'DROP TABLE IF EXISTS ' || :v_raw_table;
        RETURN OBJECT_CONSTRUCT(
            'status', 'FAILED',
            'error', 'Materialization produced 0 rows. Table dropped to prevent stale data.',
            'raw_table', :v_raw_table,
            'row_count', 0,
            'duration_ms', TIMESTAMPDIFF(MILLISECOND, :v_start, CURRENT_TIMESTAMP())
        );
    END IF;

    RETURN OBJECT_CONSTRUCT(
        'status', 'SUCCESS',
        'raw_table', :v_raw_table,
        'row_count', :v_count,
        'files_loaded', :v_num_files,
        'duration_ms', TIMESTAMPDIFF(MILLISECOND, :v_start, CURRENT_TIMESTAMP())
    );
END;
$$;


-- Internal materializer: UPLOAD source (future — reads from app-internal stage)
CREATE OR REPLACE PROCEDURE CONFIG._MATERIALIZE_FROM_UPLOAD(
    p_dataset_id VARCHAR,
    p_sources VARIANT,
    p_batch_id VARCHAR
)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_raw_table VARCHAR;
    v_sql VARCHAR;
    v_union_sql VARCHAR DEFAULT '';
    v_count INTEGER;
    v_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_num_files INTEGER;
    v_idx INTEGER DEFAULT 0;
    v_location VARCHAR;
    v_format VARCHAR;
    v_format_name VARCHAR;
BEGIN
    v_raw_table := 'DATA.RAW_' || UPPER(:p_dataset_id);
    v_num_files := ARRAY_SIZE(:p_sources);

    WHILE (v_idx < v_num_files) DO
        v_location := p_sources[:v_idx]['location']::VARCHAR;
        v_format := UPPER(COALESCE(p_sources[:v_idx]['format']::VARCHAR, 'CSV'));

        IF (v_format = 'PARQUET') THEN
            v_format_name := 'ASCEND_APP_DB.FORMATS.ASCEND_PARQUET_FORMAT';
        ELSE
            v_format_name := 'ASCEND_APP_DB.FORMATS.ASCEND_CSV_FORMAT';
        END IF;

        IF (LENGTH(:v_union_sql) > 0) THEN
            v_union_sql := :v_union_sql || ' UNION ALL ';
        END IF;

        v_union_sql := :v_union_sql || 'SELECT *, '
            || '''' || :v_location || ''' AS _SOURCE_FILE, '
            || 'CURRENT_TIMESTAMP() AS _LOAD_TIMESTAMP, '
            || '''' || :p_batch_id || ''' AS _LOAD_BATCH_ID, '
            || '''UPLOAD'' AS _SOURCE_TYPE '
            || 'FROM @DATA.UPLOAD_STAGE/' || :v_location
            || ' (FILE_FORMAT => ''' || :v_format_name || ''')';

        v_idx := :v_idx + 1;
    END WHILE;

    v_sql := 'CREATE OR REPLACE TABLE ' || :v_raw_table || ' AS ' || :v_union_sql;
    EXECUTE IMMEDIATE :v_sql;

    SELECT COUNT(*) INTO :v_count FROM IDENTIFIER(:v_raw_table);

    RETURN OBJECT_CONSTRUCT(
        'status', 'SUCCESS',
        'raw_table', :v_raw_table,
        'row_count', :v_count,
        'files_loaded', :v_num_files,
        'duration_ms', TIMESTAMPDIFF(MILLISECOND, :v_start, CURRENT_TIMESTAMP())
    );
END;
$$;


-- PUBLIC DISPATCHER: The only procedure Python should call
CREATE OR REPLACE PROCEDURE CONFIG.MATERIALIZE_DATASET(
    p_dataset_id VARCHAR,
    p_source_type VARCHAR,
    p_sources VARIANT,
    p_batch_id VARCHAR
)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_result VARIANT;
    v_raw_table VARCHAR;
    v_row_count INTEGER DEFAULT 0;
    v_status VARCHAR DEFAULT 'SUCCESS';
    v_error VARCHAR DEFAULT '';
    v_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_duration_ms INTEGER;
    v_source_location VARCHAR;
    v_file_format VARCHAR;
BEGIN
    -- Validate inputs
    IF (p_dataset_id IS NULL OR p_source_type IS NULL OR p_sources IS NULL) THEN
        RETURN OBJECT_CONSTRUCT('status', 'ERROR', 'error', 'Missing required parameters');
    END IF;

    v_raw_table := 'DATA.RAW_' || UPPER(:p_dataset_id);
    v_source_location := COALESCE(p_sources[0]['location']::VARCHAR, '');
    v_file_format := COALESCE(p_sources[0]['format']::VARCHAR, '');

    BEGIN
        -- Dispatch to source-specific materializer
        CASE UPPER(:p_source_type)
            WHEN 'TABLE' THEN
                CALL CONFIG._MATERIALIZE_FROM_TABLE(:p_dataset_id, :v_source_location, :p_batch_id);
                v_result := (SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())));
            WHEN 'STAGE' THEN
                CALL CONFIG._MATERIALIZE_FROM_STAGE(:p_dataset_id, :p_sources, :p_batch_id);
                v_result := (SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())));
            WHEN 'UPLOAD' THEN
                CALL CONFIG._MATERIALIZE_FROM_UPLOAD(:p_dataset_id, :p_sources, :p_batch_id);
                v_result := (SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())));
            ELSE
                RETURN OBJECT_CONSTRUCT('status', 'ERROR', 'error', 'Unknown source_type: ' || :p_source_type);
        END CASE;

        v_row_count := COALESCE(v_result['row_count']::INTEGER, 0);
        v_duration_ms := COALESCE(v_result['duration_ms']::INTEGER, 0);

    EXCEPTION WHEN OTHER THEN
        v_status := 'FAILED';
        v_error := SQLERRM;
        v_duration_ms := TIMESTAMPDIFF(MILLISECOND, :v_start, CURRENT_TIMESTAMP());
    END;

    -- Update DATA_SOURCE_STATUS
    MERGE INTO CONFIG.DATA_SOURCE_STATUS tgt
    USING (SELECT :p_dataset_id AS DID) src ON tgt.DATASET_ID = src.DID
    WHEN MATCHED THEN UPDATE SET
        CURRENT_MODE = 'CONSUMER',
        LIFECYCLE_STATE = CASE WHEN :v_status = 'SUCCESS' THEN 'INGESTED' ELSE 'FAILED' END,
        SOURCE_TYPE = UPPER(:p_source_type),
        RAW_TABLE = :v_raw_table,
        FILE_PATH = :v_source_location,
        FILE_FORMAT = :v_file_format,
        ROW_COUNT = :v_row_count,
        LAST_REBUILD_TS = CURRENT_TIMESTAMP(),
        LAST_REBUILD_STATUS = :v_status,
        LAST_REBUILD_ERROR = NULLIF(:v_error, ''),
        UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (
        DATASET_ID, CURRENT_MODE, LIFECYCLE_STATE, SOURCE_TYPE, RAW_TABLE,
        FILE_PATH, FILE_FORMAT, ROW_COUNT, LAST_REBUILD_TS, LAST_REBUILD_STATUS, LAST_REBUILD_ERROR
    ) VALUES (
        :p_dataset_id, 'CONSUMER',
        CASE WHEN :v_status = 'SUCCESS' THEN 'INGESTED' ELSE 'FAILED' END,
        UPPER(:p_source_type), :v_raw_table, :v_source_location, :v_file_format,
        :v_row_count, CURRENT_TIMESTAMP(), :v_status, NULLIF(:v_error, '')
    );

    -- Update DATASET_REGISTRY
    UPDATE CONFIG.DATASET_REGISTRY
    SET RAW_TABLE = :v_raw_table, SOURCE_TYPE = UPPER(:p_source_type)
    WHERE DATASET_ID = :p_dataset_id;

    -- Write INGESTION_HISTORY
    INSERT INTO CONFIG.INGESTION_HISTORY (
        BATCH_ID, DATASET_ID, SOURCE_TYPE, SOURCE_LOCATION, FILE_FORMAT,
        RAW_TABLE, ROW_COUNT, STATUS, ERROR_MESSAGE, DURATION_MS
    ) VALUES (
        :p_batch_id, :p_dataset_id, UPPER(:p_source_type), :v_source_location,
        :v_file_format, :v_raw_table, :v_row_count, :v_status, NULLIF(:v_error, ''), :v_duration_ms
    );

    -- Telemetry
    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'INGESTION', 'MATERIALIZE_DATASET', OBJECT_CONSTRUCT(
        'dataset_id', :p_dataset_id, 'source_type', UPPER(:p_source_type),
        'batch_id', :p_batch_id, 'status', :v_status,
        'row_count', :v_row_count, 'duration_ms', :v_duration_ms,
        'ts', CURRENT_TIMESTAMP()::STRING
    );

    RETURN OBJECT_CONSTRUCT(
        'status', :v_status,
        'dataset_id', :p_dataset_id,
        'raw_table', :v_raw_table,
        'row_count', :v_row_count,
        'source_type', UPPER(:p_source_type),
        'batch_id', :p_batch_id,
        'duration_ms', :v_duration_ms,
        'error', NULLIF(:v_error, '')
    );
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.MATERIALIZE_DATASET(VARCHAR, VARCHAR, VARIANT, VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 11d. CONSUMER INGESTION PROCEDURES — The Bridge Pattern
-- Implements the convergence layer where all ingestion methods (Tables, Stage,
-- CSV Upload) meet a single pipeline. Modeled after the proven retail-app pattern.
-- ============================================================================

-- SAVE_DATA_SOURCE: Records where consumer data lives for a dataset
CREATE OR REPLACE PROCEDURE CONFIG.SAVE_DATA_SOURCE(
    p_dataset_id VARCHAR,
    p_source_type VARCHAR,
    p_table_fqn VARCHAR
)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
BEGIN
    MERGE INTO CONFIG.DATA_SOURCE_STATUS tgt
    USING (SELECT :p_dataset_id AS DID) src ON tgt.DATASET_ID = src.DID
    WHEN MATCHED THEN UPDATE SET
        CURRENT_MODE = 'CONSUMER',
        LIFECYCLE_STATE = 'INGESTED',
        SOURCE_TYPE = UPPER(:p_source_type),
        RAW_TABLE = :p_table_fqn,
        FILE_FORMAT = :p_source_type,
        UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (DATASET_ID, CURRENT_MODE, LIFECYCLE_STATE, SOURCE_TYPE, RAW_TABLE, FILE_FORMAT)
        VALUES (:p_dataset_id, 'CONSUMER', 'INGESTED', UPPER(:p_source_type), :p_table_fqn, :p_source_type);

    -- Also update DATASET_REGISTRY
    UPDATE CONFIG.DATASET_REGISTRY
    SET RAW_TABLE = :p_table_fqn, SOURCE_TYPE = :p_source_type
    WHERE DATASET_ID = :p_dataset_id;

    -- Log
    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'INGESTION', 'SAVE_DATA_SOURCE', OBJECT_CONSTRUCT(
        'dataset_id', :p_dataset_id, 'source_type', :p_source_type,
        'table_fqn', :p_table_fqn, 'ts', CURRENT_TIMESTAMP()::STRING
    );

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'dataset_id', :p_dataset_id, 'table_fqn', :p_table_fqn);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.SAVE_DATA_SOURCE(VARCHAR, VARCHAR, VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- SAVE_ALL_MAPPINGS: Saves column mappings from JSON array for a dataset
-- Input: p_mappings_json = '[{"standard":"SUPPLIER_ID","consumer":"vendor_code"}, ...]'
CREATE OR REPLACE PROCEDURE CONFIG.SAVE_ALL_MAPPINGS(
    p_dataset_id VARCHAR,
    p_mappings_json VARCHAR
)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_count INTEGER DEFAULT 0;
    v_version INTEGER DEFAULT 1;
BEGIN
    -- Get next version
    SELECT COALESCE(MAX(MAPPING_VERSION), 0) + 1 INTO :v_version
    FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = :p_dataset_id;

    -- Clear existing mappings for this dataset
    DELETE FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = :p_dataset_id;

    -- Insert new mappings from JSON array (use PARSE_JSON inline to avoid VARIANT bind issues)
    INSERT INTO CONFIG.COLUMN_MAPPINGS (DATASET_ID, FIELD_NAME, SOURCE_COLUMN, CONFIDENCE, MAPPING_VERSION)
    SELECT :p_dataset_id,
           f.value:standard::VARCHAR,
           f.value:consumer::VARCHAR,
           1.0,
           :v_version
    FROM TABLE(FLATTEN(PARSE_JSON(:p_mappings_json))) f
    WHERE f.value:consumer::VARCHAR IS NOT NULL
      AND f.value:consumer::VARCHAR != '';

    SELECT COUNT(*) INTO :v_count FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = :p_dataset_id;

    -- Save to history
    INSERT INTO CONFIG.MAPPING_HISTORY (DATASET_ID, MAPPING_VERSION, MAPPINGS)
    SELECT :p_dataset_id, :v_version, PARSE_JSON(:p_mappings_json);

    -- Update lifecycle
    UPDATE CONFIG.DATA_SOURCE_STATUS SET
        LIFECYCLE_STATE = 'MAPPED',
        MAPPING_VERSION = :v_version,
        UPDATED_AT = CURRENT_TIMESTAMP()
    WHERE DATASET_ID = :p_dataset_id;

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'dataset_id', :p_dataset_id, 'mappings_saved', :v_count, 'version', :v_version);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.SAVE_ALL_MAPPINGS(VARCHAR, VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- VALIDATE_MAPPINGS: Checks required fields are mapped for a dataset
CREATE OR REPLACE PROCEDURE CONFIG.VALIDATE_MAPPINGS(p_dataset_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_missing ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_mapped INTEGER DEFAULT 0;
    v_required INTEGER DEFAULT 0;
    v_field_name VARCHAR;
    v_exists INTEGER DEFAULT 0;
    c_required CURSOR FOR
        SELECT FIELD_NAME FROM CONFIG.FIELD_REGISTRY
        WHERE DATASET_ID = :p_dataset_id AND IS_REQUIRED = TRUE AND IS_COMPUTED = FALSE;
BEGIN
    FOR rec IN c_required DO
        v_required := :v_required + 1;
        v_field_name := rec.FIELD_NAME;

        v_exists := 0;
        SELECT COUNT(*) INTO :v_exists
        FROM CONFIG.COLUMN_MAPPINGS
        WHERE DATASET_ID = :p_dataset_id AND FIELD_NAME = :v_field_name;

        IF (v_exists > 0) THEN
            v_mapped := :v_mapped + 1;
        ELSE
            v_missing := ARRAY_APPEND(:v_missing, :v_field_name);
        END IF;
    END FOR;

    RETURN OBJECT_CONSTRUCT(
        'valid', ARRAY_SIZE(:v_missing) = 0,
        'dataset_id', :p_dataset_id,
        'required', :v_required,
        'mapped', :v_mapped,
        'missing', :v_missing
    );
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.VALIDATE_MAPPINGS(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- GET_MAPPED_QUERY: THE BRIDGE — returns a SELECT statement that reads from
-- the consumer's data source with columns aliased to ASCEND standard names.
-- This is the single point where all ingestion methods converge.
CREATE OR REPLACE PROCEDURE CONFIG.GET_MAPPED_QUERY(p_dataset_id VARCHAR)
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_table_fqn VARCHAR;
    v_mapping_count INTEGER;
    v_cols VARCHAR DEFAULT '';
    c_mappings CURSOR FOR
        SELECT FIELD_NAME, SOURCE_COLUMN
        FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = :p_dataset_id
        ORDER BY FIELD_NAME;
BEGIN
    -- 1. Get where the data lives
    SELECT RAW_TABLE INTO :v_table_fqn
    FROM CONFIG.DATA_SOURCE_STATUS
    WHERE DATASET_ID = :p_dataset_id;

    IF (v_table_fqn IS NULL) THEN
        -- Fallback: check DATASET_REGISTRY
        SELECT RAW_TABLE INTO :v_table_fqn
        FROM CONFIG.DATASET_REGISTRY WHERE DATASET_ID = :p_dataset_id;
    END IF;

    IF (v_table_fqn IS NULL) THEN
        RETURN NULL;
    END IF;

    -- 2. Check if mappings exist
    SELECT COUNT(*) INTO :v_mapping_count
    FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = :p_dataset_id;

    IF (v_mapping_count > 0) THEN
        -- Build SELECT with aliased columns (no computed — Silver handles those)
        FOR m IN c_mappings DO
            IF (LENGTH(:v_cols) > 0) THEN
                v_cols := :v_cols || ', ';
            END IF;
            v_cols := :v_cols || '"' || m.SOURCE_COLUMN || '" AS "' || m.FIELD_NAME || '"';
        END FOR;

        RETURN 'SELECT ' || :v_cols || ' FROM ' || :v_table_fqn;
    ELSE
        -- No mapping needed — columns already match
        RETURN 'SELECT * FROM ' || :v_table_fqn;
    END IF;
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.GET_MAPPED_QUERY(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- RUN_SILVER_PIPELINE: Builds CORE tables from mapped consumer data.
-- For each dataset: builds mapped SELECT inline → stages → creates DATA + CORE views
CREATE OR REPLACE PROCEDURE CONFIG.RUN_SILVER_PIPELINE()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_datasets_rebuilt ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_datasets_failed ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_data_view VARCHAR;
    v_core_view VARCHAR;
    v_table_fqn VARCHAR;
    v_stg_table VARCHAR;
    v_sql VARCHAR;
    v_cols VARCHAR;
    v_count INTEGER;
    v_mapping_count INTEGER;
    v_did VARCHAR;
    v_step VARCHAR DEFAULT 'INIT';
    c_datasets CURSOR FOR
        SELECT dr.DATASET_ID, dr.DATA_VIEW, dr.CORE_VIEW, dss.RAW_TABLE
        FROM CONFIG.DATASET_REGISTRY dr
        JOIN CONFIG.DATA_SOURCE_STATUS dss ON dr.DATASET_ID = dss.DATASET_ID
        WHERE dss.CURRENT_MODE = 'CONSUMER'
          AND dss.RAW_TABLE IS NOT NULL
          AND dr.IS_CUSTOMER_BINDABLE = TRUE;
BEGIN
    FOR rec IN c_datasets DO
        v_did := rec.DATASET_ID;
        v_data_view := rec.DATA_VIEW;
        v_core_view := rec.CORE_VIEW;
        v_table_fqn := rec.RAW_TABLE;
        v_step := 'CURSOR_ENTRY';

        BEGIN
            -- Step 1: Count mappings
            v_step := 'COUNT_MAPPINGS';
            v_cols := '';
            SELECT COUNT(*) INTO :v_mapping_count
            FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = :v_did;

            IF (v_mapping_count > 0) THEN
                -- Step 2: Build column list via LISTAGG
                v_step := 'BUILD_COLS';
                SELECT LISTAGG('"' || SOURCE_COLUMN || '" AS "' || FIELD_NAME || '"', ', ')
                       WITHIN GROUP (ORDER BY FIELD_NAME)
                INTO :v_cols
                FROM CONFIG.COLUMN_MAPPINGS
                WHERE DATASET_ID = :v_did;

                v_sql := 'SELECT ' || :v_cols || ' FROM ' || :v_table_fqn;
            ELSE
                v_sql := 'SELECT * FROM ' || :v_table_fqn;
            END IF;

            -- Step 3: Create staging table
            v_step := 'CREATE_STG';
            v_stg_table := 'DATA.STG_' || :v_did;
            v_sql := 'CREATE OR REPLACE TABLE ' || :v_stg_table || ' AS ' || :v_sql;
            EXECUTE IMMEDIATE :v_sql;

            -- Step 4: Create DATA view
            v_step := 'CREATE_DATA_VIEW';
            v_sql := 'CREATE OR REPLACE VIEW ' || :v_data_view || ' AS SELECT *, CURRENT_TIMESTAMP() AS MART_REFRESH_TS FROM ' || :v_stg_table;
            EXECUTE IMMEDIATE :v_sql;

            -- Step 5: Create CORE view
            v_step := 'CREATE_CORE_VIEW';
            v_sql := 'CREATE OR REPLACE VIEW ' || :v_core_view || ' AS SELECT * FROM ' || :v_data_view;
            EXECUTE IMMEDIATE :v_sql;

            -- Step 6: Get row count
            v_step := 'ROW_COUNT';
            v_count := 0;
            SELECT COUNT(*) INTO :v_count FROM IDENTIFIER(:v_stg_table);

            -- Step 7: Update status
            v_step := 'UPDATE_STATUS';
            UPDATE CONFIG.DATA_SOURCE_STATUS SET
                LIFECYCLE_STATE = 'ACTIVE',
                LAST_REBUILD_TS = CURRENT_TIMESTAMP(),
                LAST_REBUILD_STATUS = 'SUCCESS',
                LAST_REBUILD_ERROR = NULL,
                ROW_COUNT = :v_count,
                UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE DATASET_ID = :v_did;

            v_datasets_rebuilt := ARRAY_APPEND(:v_datasets_rebuilt, :v_did);

        EXCEPTION WHEN OTHER THEN
            UPDATE CONFIG.DATA_SOURCE_STATUS SET
                LIFECYCLE_STATE = 'FAILED',
                LAST_REBUILD_TS = CURRENT_TIMESTAMP(),
                LAST_REBUILD_STATUS = 'FAILED',
                LAST_REBUILD_ERROR = :SQLERRM,
                UPDATED_AT = CURRENT_TIMESTAMP()
            WHERE DATASET_ID = :v_did;

            v_datasets_failed := ARRAY_APPEND(:v_datasets_failed, OBJECT_CONSTRUCT('dataset', :v_did, 'error', :SQLERRM, 'failed_step', :v_step));
        END;
    END FOR;

    -- Grant access
    GRANT SELECT ON ALL VIEWS IN SCHEMA DATA TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON ALL VIEWS IN SCHEMA DATA TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON ALL TABLES IN SCHEMA DATA TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON ALL VIEWS IN SCHEMA CORE TO APPLICATION ROLE APP_VIEWER;
    GRANT SELECT ON ALL VIEWS IN SCHEMA CORE TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON ALL VIEWS IN SCHEMA CORE TO APPLICATION ROLE APP_ADMIN;

    RETURN OBJECT_CONSTRUCT(
        'status', CASE
            WHEN ARRAY_SIZE(:v_datasets_failed) > 0 AND ARRAY_SIZE(:v_datasets_rebuilt) > 0 THEN 'PARTIAL'
            WHEN ARRAY_SIZE(:v_datasets_failed) > 0 THEN 'FAILED'
            ELSE 'SUCCESS'
        END,
        'datasets_rebuilt', :v_datasets_rebuilt,
        'datasets_failed', :v_datasets_failed
    );
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_SILVER_PIPELINE() TO APPLICATION ROLE APP_ADMIN;


-- RUN_FULL_PIPELINE: Validates all mappings then runs the silver pipeline
CREATE OR REPLACE PROCEDURE CONFIG.RUN_FULL_PIPELINE()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_validation_issues ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_dataset_id VARCHAR;
    v_result VARIANT;
    v_missing ARRAY;
    v_required_count INTEGER;
    v_mapped_count INTEGER;
    c_datasets CURSOR FOR
        SELECT DATASET_ID FROM CONFIG.DATA_SOURCE_STATUS
        WHERE CURRENT_MODE = 'CONSUMER' AND RAW_TABLE IS NOT NULL;
BEGIN
    -- Step 1: Validate all mapped datasets
    FOR rec IN c_datasets DO
        v_dataset_id := rec.DATASET_ID;
        v_missing := ARRAY_CONSTRUCT();

        -- Count required fields
        SELECT COUNT(*) INTO :v_required_count
        FROM CONFIG.FIELD_REGISTRY
        WHERE DATASET_ID = :v_dataset_id AND IS_REQUIRED = TRUE AND IS_COMPUTED = FALSE;

        -- Count mapped required fields
        SELECT COUNT(*) INTO :v_mapped_count
        FROM CONFIG.FIELD_REGISTRY fr
        JOIN CONFIG.COLUMN_MAPPINGS cm ON fr.DATASET_ID = cm.DATASET_ID AND fr.FIELD_NAME = cm.FIELD_NAME
        WHERE fr.DATASET_ID = :v_dataset_id AND fr.IS_REQUIRED = TRUE AND fr.IS_COMPUTED = FALSE;

        IF (v_mapped_count < v_required_count) THEN
            v_validation_issues := ARRAY_APPEND(:v_validation_issues,
                OBJECT_CONSTRUCT('dataset', :v_dataset_id, 'required', :v_required_count, 'mapped', :v_mapped_count));
        END IF;
    END FOR;

    -- If any required mappings are missing, return error
    IF (ARRAY_SIZE(:v_validation_issues) > 0) THEN
        RETURN OBJECT_CONSTRUCT(
            'status', 'VALIDATION_FAILED',
            'issues', :v_validation_issues,
            'message', 'Required column mappings are missing. Please complete mapping before running pipeline.'
        );
    END IF;

    -- Step 2: Run silver pipeline
    CALL CONFIG.RUN_SILVER_PIPELINE() INTO :v_result;

    -- Step 3: Update APP_MODE to CONSUMER
    MERGE INTO CONFIG.APP_SETTINGS tgt
    USING (SELECT 'APP_MODE' AS K, 'CONSUMER' AS V) src ON tgt.SETTING_KEY = src.K
    WHEN MATCHED THEN UPDATE SET SETTING_VALUE = src.V, UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (SETTING_KEY, SETTING_VALUE) VALUES (src.K, src.V);

    -- Step 4: Update capabilities
    UPDATE CONFIG.CAPABILITIES cap SET
        DATA_SOURCE = 'CONSUMER',
        UPDATED_AT = CURRENT_TIMESTAMP()
    WHERE EXISTS (
        SELECT 1 FROM CONFIG.DATA_SOURCE_STATUS dss
        WHERE dss.CURRENT_MODE = 'CONSUMER'
          AND dss.LIFECYCLE_STATE = 'ACTIVE'
          AND CONTAINS(cap.REQUIRED_DATASETS, dss.DATASET_ID)
    );

    -- Step 5: Run ASCEND Analytics Engine (Feature Engineering → ML → Gold → Agents)
    LET v_analytics_result VARIANT;
    CALL CONFIG.RUN_ASCEND_ANALYTICS() INTO :v_analytics_result;

    -- Log
    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'PIPELINE', 'FULL_PIPELINE_COMPLETE', OBJECT_CONSTRUCT(
        'silver_result', :v_result,
        'analytics_result', :v_analytics_result,
        'ts', CURRENT_TIMESTAMP()::STRING
    );

    RETURN OBJECT_CONSTRUCT(
        'status', COALESCE(:v_result:status::VARCHAR, 'SUCCESS'),
        'silver', :v_result,
        'analytics', :v_analytics_result
    );
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_FULL_PIPELINE() TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 12. VERSION INITIALIZER — migration orchestrator
-- Called by framework after setup.sql succeeds on install/upgrade.
-- Architecture:
--   1. ALWAYS seed metadata (idempotent — self-healing)
--   2. VERSION-GATED schema migrations (non-idempotent, run once)
--   3. ALWAYS refresh DATA layer (mode-aware)
--   4. ALWAYS update schema version
--   5. ALWAYS log event
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.INITIALIZE_VERSION()
RETURNS STRING LANGUAGE SQL EXECUTE AS OWNER
AS
$$
DECLARE
    current_schema_version INTEGER DEFAULT 0;
    v_app_mode VARCHAR DEFAULT 'DEMO';
    v_seed_result VARIANT;
BEGIN
    -- ══════════════════════════════════════════════════════
    -- ALWAYS: Seed metadata (idempotent — self-healing)
    -- Guarantees all registry tables are populated even if
    -- a previous install/upgrade left them partially empty.
    -- ══════════════════════════════════════════════════════
    CALL CONFIG.SEED_METADATA() INTO :v_seed_result;

    -- ══════════════════════════════════════════════════════
    -- VERSION-GATED: Schema migrations (non-idempotent)
    -- Only for ALTER TABLE, structural changes, data transforms.
    -- ══════════════════════════════════════════════════════
    BEGIN
        SELECT SETTING_VALUE::INTEGER INTO :current_schema_version
        FROM CONFIG.APP_SETTINGS WHERE SETTING_KEY = 'SCHEMA_VERSION';
    EXCEPTION WHEN OTHER THEN
        current_schema_version := 0;
    END;

    IF (current_schema_version < 2) THEN
        -- Add v2 columns to DATASET_REGISTRY (for upgrades from v1)
        BEGIN
            ALTER TABLE CONFIG.DATASET_REGISTRY ADD COLUMN IF NOT EXISTS RAW_TABLE VARCHAR(200);
            ALTER TABLE CONFIG.DATASET_REGISTRY ADD COLUMN IF NOT EXISTS SOURCE_TYPE VARCHAR(20) DEFAULT 'DEMO';
            ALTER TABLE CONFIG.DATASET_REGISTRY ADD COLUMN IF NOT EXISTS CATEGORY VARCHAR(50) DEFAULT 'core';
            ALTER TABLE CONFIG.DATASET_REGISTRY ADD COLUMN IF NOT EXISTS REFRESH_ORDER INTEGER DEFAULT 100;
            ALTER TABLE CONFIG.DATASET_REGISTRY ADD COLUMN IF NOT EXISTS ENABLED BOOLEAN DEFAULT TRUE;
        EXCEPTION
            WHEN OTHER THEN
                v_app_mode := v_app_mode; -- no-op: swallow error
        END;
        -- Add v2 columns to DATA_SOURCE_STATUS (for upgrades from v1)
        BEGIN
            ALTER TABLE CONFIG.DATA_SOURCE_STATUS ADD COLUMN IF NOT EXISTS LIFECYCLE_STATE VARCHAR(20) DEFAULT 'DEMO';
            ALTER TABLE CONFIG.DATA_SOURCE_STATUS ADD COLUMN IF NOT EXISTS RAW_TABLE VARCHAR(200);
            ALTER TABLE CONFIG.DATA_SOURCE_STATUS ADD COLUMN IF NOT EXISTS FILE_PATH VARCHAR(1000);
            ALTER TABLE CONFIG.DATA_SOURCE_STATUS ADD COLUMN IF NOT EXISTS FILE_FORMAT VARCHAR(20);
            ALTER TABLE CONFIG.DATA_SOURCE_STATUS ADD COLUMN IF NOT EXISTS SOURCE_TYPE VARCHAR(20) DEFAULT 'DEMO';
        EXCEPTION
            WHEN OTHER THEN
                v_app_mode := v_app_mode; -- no-op: swallow error
        END;
        -- Add IS_BUSINESS_KEY to FIELD_REGISTRY (for unified inference engine)
        BEGIN
            ALTER TABLE CONFIG.FIELD_REGISTRY ADD COLUMN IF NOT EXISTS IS_BUSINESS_KEY BOOLEAN DEFAULT FALSE;
            -- Seed known business keys
            UPDATE CONFIG.FIELD_REGISTRY SET IS_BUSINESS_KEY = TRUE
            WHERE FIELD_NAME IN ('SUPPLIER_ID', 'SHIPMENT_ID', 'PO_NUMBER', 'MATERIAL_ID', 'INVENTORY_ID', 'ROUTE_ID')
              AND IS_BUSINESS_KEY = FALSE;
        EXCEPTION
            WHEN OTHER THEN
                v_app_mode := v_app_mode; -- no-op: swallow error
        END;
    END IF;

    IF (current_schema_version < 3) THEN
        -- v3: Unified onboarding framework columns
        BEGIN
            ALTER TABLE CONFIG.DATA_SOURCE_STATUS ADD COLUMN IF NOT EXISTS SOURCE_TYPE VARCHAR(20) DEFAULT 'DEMO';
        EXCEPTION WHEN OTHER THEN
            v_app_mode := v_app_mode;
        END;
        BEGIN
            ALTER TABLE CONFIG.FIELD_REGISTRY ADD COLUMN IF NOT EXISTS IS_BUSINESS_KEY BOOLEAN DEFAULT FALSE;
            UPDATE CONFIG.FIELD_REGISTRY SET IS_BUSINESS_KEY = TRUE
            WHERE FIELD_NAME IN ('SUPPLIER_ID', 'SHIPMENT_ID', 'PO_NUMBER', 'MATERIAL_ID', 'INVENTORY_ID', 'ROUTE_ID')
              AND IS_BUSINESS_KEY = FALSE;
        EXCEPTION WHEN OTHER THEN
            v_app_mode := v_app_mode;
        END;
        -- Ensure file formats exist (may have failed in earlier patches)
        BEGIN
            CREATE FILE FORMAT IF NOT EXISTS DATA.ASCEND_CSV_FORMAT
                TYPE = 'CSV' PARSE_HEADER = TRUE
                FIELD_OPTIONALLY_ENCLOSED_BY = '"'
                NULL_IF = ('', 'NULL', 'null', 'NA', 'N/A', '#N/A')
                EMPTY_FIELD_AS_NULL = TRUE
                ERROR_ON_COLUMN_COUNT_MISMATCH = FALSE
                SKIP_BLANK_LINES = TRUE;
            CREATE FILE FORMAT IF NOT EXISTS DATA.ASCEND_PARQUET_FORMAT TYPE = 'PARQUET';
        EXCEPTION WHEN OTHER THEN
            v_app_mode := v_app_mode;
        END;
    END IF;

    -- ══════════════════════════════════════════════════════
    -- ALWAYS: Ensure file formats exist (idempotent)
    -- ══════════════════════════════════════════════════════
    BEGIN
        CREATE FILE FORMAT IF NOT EXISTS DATA.ASCEND_CSV_FORMAT
            TYPE = 'CSV' PARSE_HEADER = TRUE
            FIELD_OPTIONALLY_ENCLOSED_BY = '"'
            NULL_IF = ('', 'NULL', 'null', 'NA', 'N/A', '#N/A')
            EMPTY_FIELD_AS_NULL = TRUE
            ERROR_ON_COLUMN_COUNT_MISMATCH = FALSE
            SKIP_BLANK_LINES = TRUE;
        CREATE FILE FORMAT IF NOT EXISTS DATA.ASCEND_PARQUET_FORMAT TYPE = 'PARQUET';
    EXCEPTION WHEN OTHER THEN
        v_app_mode := v_app_mode;
    END;

    -- ══════════════════════════════════════════════════════
    -- ALWAYS: Refresh DATA layer (mode-aware)
    -- DEMO mode: reset views to latest SHARED_DATA.
    -- CONSUMER mode: leave customer views untouched.
    -- NULL (fresh install): do nothing — user has not chosen yet.
    -- ══════════════════════════════════════════════════════
    BEGIN
        SELECT SETTING_VALUE INTO :v_app_mode
        FROM CONFIG.APP_SETTINGS WHERE SETTING_KEY = 'APP_MODE';
    EXCEPTION WHEN OTHER THEN
        v_app_mode := NULL;
    END;

    IF (v_app_mode = 'DEMO') THEN
        CALL CONFIG.RESET_TO_DEMO();
    END IF;

    -- ══════════════════════════════════════════════════════
    -- ALWAYS: Update schema version
    -- ══════════════════════════════════════════════════════
    MERGE INTO CONFIG.APP_SETTINGS tgt
    USING (SELECT 'SCHEMA_VERSION' AS K, '3' AS V) src ON tgt.SETTING_KEY = src.K
    WHEN MATCHED THEN UPDATE SET SETTING_VALUE = src.V, UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (SETTING_KEY, SETTING_VALUE) VALUES (src.K, src.V);

    -- ══════════════════════════════════════════════════════
    -- ALWAYS: Log event
    -- ══════════════════════════════════════════════════════
    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'LIFECYCLE', 'VERSION_INIT', OBJECT_CONSTRUCT(
        'version', '1.0.0', 'schema_version', '3',
        'mode', :v_app_mode,
        'seed_result', :v_seed_result,
        'timestamp', CURRENT_TIMESTAMP()::STRING
    );

    RETURN 'ASCEND v1.0.0 initialized. Schema version: 2. Mode: ' || :v_app_mode;
END;
$$;



-- ╔══════════════════════════════════════════════════════════════════════════════╗
-- ║  MODULE: ASCEND ANALYTICS ENGINE                                           ║
-- ║  Sections 13–23: Feature Engineering, Pipeline Orchestration               ║
-- ║  CONFIG owns ALL procedures. FEATURES + PIPELINE own data only.            ║
-- ║  All view names resolved dynamically from DATASET_REGISTRY.                ║
-- ║  Builder results communicated via PIPELINE.LAST_BUILDER_RESULT table.      ║
-- ╚══════════════════════════════════════════════════════════════════════════════╝


-- ============================================================================
-- 13. ANALYTICS SCHEMAS
-- ============================================================================
CREATE SCHEMA IF NOT EXISTS FEATURES;
CREATE SCHEMA IF NOT EXISTS PIPELINE;

GRANT USAGE ON SCHEMA FEATURES TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON SCHEMA FEATURES TO APPLICATION ROLE APP_USER;
GRANT USAGE ON SCHEMA FEATURES TO APPLICATION ROLE APP_VIEWER;
GRANT USAGE ON SCHEMA PIPELINE TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON SCHEMA PIPELINE TO APPLICATION ROLE APP_USER;


-- ============================================================================
-- 14. PIPELINE LOGGING TABLES
-- ============================================================================
CREATE TABLE IF NOT EXISTS PIPELINE.RUN_HISTORY (
    RUN_ID VARCHAR(36) NOT NULL PRIMARY KEY,
    PIPELINE_NAME VARCHAR(100) NOT NULL,
    STATUS VARCHAR(20) DEFAULT 'RUNNING',
    STARTED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    ENDED_AT TIMESTAMP_NTZ,
    DURATION_SEC FLOAT,
    FEATURES_BUILT INTEGER DEFAULT 0,
    FEATURES_SKIPPED INTEGER DEFAULT 0,
    FEATURES_FAILED INTEGER DEFAULT 0,
    ERROR_SUMMARY VARCHAR(4000),
    METADATA VARIANT
);

CREATE TABLE IF NOT EXISTS PIPELINE.RUN_STEPS (
    RUN_ID VARCHAR(36) NOT NULL,
    STEP_ORDER INTEGER NOT NULL,
    STEP_NAME VARCHAR(100) NOT NULL,
    DATASET_ID VARCHAR(50),
    STATUS VARCHAR(20) DEFAULT 'RUNNING',
    ROWS_IN INTEGER DEFAULT 0,
    ROWS_OUT INTEGER DEFAULT 0,
    STARTED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    ENDED_AT TIMESTAMP_NTZ,
    DURATION_SEC FLOAT,
    WARNING VARCHAR(4000),
    ERROR_MESSAGE VARCHAR(4000),
    METADATA VARIANT
);

CREATE TABLE IF NOT EXISTS PIPELINE.PIPELINE_LOG (
    RUN_ID VARCHAR(36),
    LOG_LEVEL VARCHAR(10) DEFAULT 'INFO',
    MESSAGE VARCHAR(4000),
    TS TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- Builder result communication table (avoids EXECUTE IMMEDIATE INTO limitation)
CREATE TABLE IF NOT EXISTS PIPELINE.LAST_BUILDER_RESULT (
    RESULT VARIANT,
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- Seed with empty row
MERGE INTO PIPELINE.LAST_BUILDER_RESULT tgt
USING (SELECT 1 AS X) src ON TRUE
WHEN NOT MATCHED THEN INSERT (RESULT) VALUES (NULL);

GRANT SELECT ON ALL TABLES IN SCHEMA PIPELINE TO APPLICATION ROLE APP_ADMIN;
GRANT SELECT ON ALL TABLES IN SCHEMA PIPELINE TO APPLICATION ROLE APP_USER;


-- ============================================================================
-- 15. CONFIG.FEATURE_CATALOG
-- ============================================================================
CREATE TABLE IF NOT EXISTS CONFIG.FEATURE_CATALOG (
    FEATURE_ID VARCHAR(50) PRIMARY KEY,
    FEATURE_NAME VARCHAR(100) NOT NULL,
    DESCRIPTION VARCHAR(1000),
    OUTPUT_TABLE VARCHAR(200) NOT NULL,
    BUILDER_PROCEDURE VARCHAR(200) NOT NULL,
    VERSION INTEGER DEFAULT 1,
    REQUIRED_DATASETS ARRAY NOT NULL,
    REQUIRED_FIELDS VARIANT,
    OPTIONAL_DATASETS ARRAY,
    OPTIONAL_FIELDS VARIANT,
    ENABLED BOOLEAN DEFAULT TRUE,
    DISABLED_REASON VARCHAR(500),
    EXECUTION_ORDER INTEGER DEFAULT 100,
    CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);


-- ============================================================================
-- 16. CONFIG.PIPELINE_CAPABILITIES
-- ============================================================================
CREATE TABLE IF NOT EXISTS CONFIG.PIPELINE_CAPABILITIES (
    DATASET_ID VARCHAR(50) PRIMARY KEY,
    IS_AVAILABLE BOOLEAN DEFAULT FALSE,
    CORE_VIEW VARCHAR(200),
    AVAILABLE_FIELDS ARRAY,
    MISSING_REQUIRED_FIELDS ARRAY,
    ROW_COUNT INTEGER DEFAULT 0,
    DISCOVERED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);


-- ============================================================================
-- 17. SEED_FEATURE_CATALOG
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.SEED_FEATURE_CATALOG()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
BEGIN
    MERGE INTO CONFIG.FEATURE_CATALOG tgt
    USING (
        SELECT 'SUPPLIER_RISK' AS FID, 'Supplier Risk Features' AS FN,
            'Composite supplier risk scoring from supplier master data.' AS D,
            'FEATURES.SUPPLIER_RISK_FEATURES' AS OT, 'CONFIG.BUILD_SUPPLIER_FEATURES' AS BP,
            1 AS V, ARRAY_CONSTRUCT('SUPPLIERS') AS RD,
            OBJECT_CONSTRUCT('SUPPLIERS', ARRAY_CONSTRUCT('SUPPLIER_ID', 'SUPPLIER_NAME')) AS RF,
            ARRAY_CONSTRUCT('SHIPMENTS') AS OD,
            OBJECT_CONSTRUCT('SHIPMENTS', ARRAY_CONSTRUCT('SUPPLIER_ID')) AS OF2,
            TRUE AS EN, NULL AS DR, 10 AS EO
        UNION ALL
        SELECT 'DELAY_DISRUPTION', 'Delay & Disruption Features',
            'Shipment delay signals: carrier performance, route averages.',
            'FEATURES.DELAY_DISRUPTION_FEATURES', 'CONFIG.BUILD_DELAY_FEATURES',
            1, ARRAY_CONSTRUCT('SHIPMENTS'),
            OBJECT_CONSTRUCT('SHIPMENTS', ARRAY_CONSTRUCT('SHIPMENT_ID', 'CARRIER', 'DELAY_DAYS')),
            ARRAY_CONSTRUCT('SUPPLIERS'),
            OBJECT_CONSTRUCT('SUPPLIERS', ARRAY_CONSTRUCT('SUPPLIER_ID', 'COUNTRY')),
            TRUE, NULL, 20
        UNION ALL
        SELECT 'INVENTORY_HEALTH', 'Inventory Health Features',
            'Stock position analysis: cover ratio, stockout exposure, health scoring.',
            'FEATURES.INVENTORY_HEALTH_FEATURES', 'CONFIG.BUILD_INVENTORY_FEATURES',
            1, ARRAY_CONSTRUCT('INVENTORY'),
            OBJECT_CONSTRUCT('INVENTORY', ARRAY_CONSTRUCT('MATERIAL_ID')),
            ARRAY_CONSTRUCT(),
            OBJECT_CONSTRUCT(),
            TRUE, NULL, 30
        UNION ALL
        SELECT 'PRODUCTION_KPI', 'Production KPI Features',
            'Production efficiency. Requires datasets not yet supported.',
            'FEATURES.PRODUCTION_KPI_FEATURES', 'CONFIG.BUILD_PRODUCTION_FEATURES',
            1, ARRAY_CONSTRUCT('PRODUCTION_OPERATIONS', 'MES_MACHINE_SIGNALS'),
            OBJECT_CONSTRUCT('PRODUCTION_OPERATIONS', ARRAY_CONSTRUCT('PRODUCTION_ORDER_ID')),
            ARRAY_CONSTRUCT(),
            OBJECT_CONSTRUCT(),
            FALSE, 'Required datasets not available in consumer onboarding.', 40
    ) src
    ON tgt.FEATURE_ID = src.FID
    WHEN MATCHED THEN UPDATE SET
        FEATURE_NAME = src.FN, DESCRIPTION = src.D, OUTPUT_TABLE = src.OT,
        BUILDER_PROCEDURE = src.BP, VERSION = src.V,
        REQUIRED_DATASETS = src.RD, REQUIRED_FIELDS = src.RF,
        OPTIONAL_DATASETS = src.OD, OPTIONAL_FIELDS = src.OF2,
        ENABLED = src.EN, DISABLED_REASON = src.DR, EXECUTION_ORDER = src.EO,
        UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (
        FEATURE_ID, FEATURE_NAME, DESCRIPTION, OUTPUT_TABLE, BUILDER_PROCEDURE, VERSION,
        REQUIRED_DATASETS, REQUIRED_FIELDS, OPTIONAL_DATASETS, OPTIONAL_FIELDS,
        ENABLED, DISABLED_REASON, EXECUTION_ORDER)
    VALUES (src.FID, src.FN, src.D, src.OT, src.BP, src.V,
        src.RD, src.RF, src.OD, src.OF2, src.EN, src.DR, src.EO);

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'features_registered', 4);
END;
$$;


-- ============================================================================
-- 18. DISCOVER_PIPELINE_CAPABILITIES
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.DISCOVER_PIPELINE_CAPABILITIES()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_dataset_id VARCHAR;
    v_is_available BOOLEAN;
    v_core_view VARCHAR;
    v_fields ARRAY;
    v_row_count INTEGER;
    v_count INTEGER;
    v_discovered INTEGER DEFAULT 0;
    c_datasets CURSOR FOR
        SELECT DATASET_ID, CORE_VIEW FROM CONFIG.DATASET_REGISTRY;
BEGIN
    FOR rec IN c_datasets DO
        v_dataset_id := rec.DATASET_ID;
        v_core_view := rec.CORE_VIEW;
        v_is_available := FALSE;
        v_fields := ARRAY_CONSTRUCT();
        v_row_count := 0;

        SELECT COUNT(*) INTO :v_count
        FROM CONFIG.DATA_SOURCE_STATUS
        WHERE DATASET_ID = :v_dataset_id
          AND CURRENT_MODE = 'CONSUMER'
          AND LIFECYCLE_STATE = 'ACTIVE';

        IF (v_count > 0) THEN
            v_is_available := TRUE;

            SELECT ARRAY_AGG(FIELD_NAME) INTO :v_fields
            FROM CONFIG.COLUMN_MAPPINGS
            WHERE DATASET_ID = :v_dataset_id;

            BEGIN
                SELECT ROW_COUNT INTO :v_row_count
                FROM CONFIG.DATA_SOURCE_STATUS
                WHERE DATASET_ID = :v_dataset_id;
            EXCEPTION WHEN OTHER THEN
                v_row_count := 0;
            END;
        END IF;

        MERGE INTO CONFIG.PIPELINE_CAPABILITIES tgt
        USING (SELECT :v_dataset_id AS DATASET_ID) src ON tgt.DATASET_ID = src.DATASET_ID
        WHEN MATCHED THEN UPDATE SET
            IS_AVAILABLE = :v_is_available,
            CORE_VIEW = :v_core_view,
            AVAILABLE_FIELDS = :v_fields,
            ROW_COUNT = :v_row_count,
            DISCOVERED_AT = CURRENT_TIMESTAMP()
        WHEN NOT MATCHED THEN INSERT (DATASET_ID, IS_AVAILABLE, CORE_VIEW, AVAILABLE_FIELDS, ROW_COUNT)
        VALUES (:v_dataset_id, :v_is_available, :v_core_view, :v_fields, :v_row_count);

        v_discovered := :v_discovered + 1;
    END FOR;

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'datasets_scanned', :v_discovered);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.DISCOVER_PIPELINE_CAPABILITIES() TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 19. BUILD_SUPPLIER_FEATURES
-- ============================================================================
-- Reads CORE view dynamically from DATASET_REGISTRY.
-- Actual columns in CORE.SUPPLIER_RISK (verified live):
--   SUPPLIER_ID, SUPPLIER_NAME, COUNTRY, REGION, CATEGORY, RISK_TIER,
--   RISK_SCORE, ON_TIME_DELIVERY_PCT, QUALITY_SCORE, LEAD_TIME_DAYS,
--   IS_ACTIVE, ANNUAL_SPEND_USD, DEFECT_RATE_PPM, DISRUPTION_HISTORY_COUNT
--
-- Simplifications vs provider:
--   - No Silver Data Vault (reads CORE view directly)
--   - No DISRUPTION_EVENTS join (uses DISRUPTION_HISTORY_COUNT from supplier data)
--   - No SUPPLIER_CONTRACTS (SLA breach = 0)
--   - No shipment cross-join (CORE.DISRUPTIONS lacks SUPPLIER_ID)
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.BUILD_SUPPLIER_FEATURES(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_warning VARCHAR DEFAULT NULL;
    v_core_view VARCHAR;
    v_sql VARCHAR;
BEGIN
    -- Resolve CORE view dynamically
    SELECT CORE_VIEW INTO :v_core_view
    FROM CONFIG.DATASET_REGISTRY WHERE DATASET_ID = 'SUPPLIERS';

    -- Build feature table via dynamic CTAS
    v_sql := 'CREATE OR REPLACE TABLE FEATURES.SUPPLIER_RISK_FEATURES AS
    SELECT
        SUPPLIER_ID,
        SUPPLIER_NAME,
        COALESCE(COUNTRY, ''UNKNOWN'') AS COUNTRY,
        COALESCE(REGION, ''UNKNOWN'') AS REGION,
        COALESCE(CATEGORY, ''UNCATEGORIZED'') AS CATEGORY,
        COALESCE(RISK_TIER, ''MEDIUM'') AS RISK_TIER,
        COALESCE(TRY_CAST(RISK_SCORE AS FLOAT), 50) AS RISK_SCORE,
        COALESCE(TRY_CAST(ON_TIME_DELIVERY_PCT AS FLOAT), 85) AS ON_TIME_DELIVERY_PCT,
        COALESCE(TRY_CAST(QUALITY_SCORE AS FLOAT), 80) AS QUALITY_SCORE,
        COALESCE(TRY_CAST(LEAD_TIME_DAYS AS INTEGER), 14) AS LEAD_TIME_DAYS,
        COALESCE(IS_ACTIVE, TRUE) AS IS_ACTIVE,
        COALESCE(TRY_CAST(ANNUAL_SPEND_USD AS FLOAT), 0) AS ANNUAL_SPEND_USD,
        COALESCE(TRY_CAST(DEFECT_RATE_PPM AS FLOAT), 0) AS DEFECT_RATE_PPM,
        COALESCE(TRY_CAST(DISRUPTION_HISTORY_COUNT AS INTEGER), 0) AS DISRUPTION_HISTORY_COUNT,
        CASE COALESCE(RISK_TIER, ''MEDIUM'')
            WHEN ''CRITICAL'' THEN 4 WHEN ''HIGH'' THEN 3
            WHEN ''MEDIUM'' THEN 2 WHEN ''LOW'' THEN 1 ELSE 2
        END AS RISK_TIER_NUMERIC,
        ROUND((100 - COALESCE(TRY_CAST(ON_TIME_DELIVERY_PCT AS FLOAT), 85)) / 100, 4) AS LATE_DELIVERY_RATE,
        ROUND(
            (COALESCE(TRY_CAST(RISK_SCORE AS FLOAT), 50) * 0.30)
          + ((100 - COALESCE(TRY_CAST(ON_TIME_DELIVERY_PCT AS FLOAT), 85)) * 0.25)
          + (LEAST(COALESCE(TRY_CAST(DEFECT_RATE_PPM AS FLOAT), 0) / 10000, 1) * 100 * 0.20)
          + (LEAST(COALESCE(TRY_CAST(DISRUPTION_HISTORY_COUNT AS INTEGER), 0), 50) * 2 * 0.15)
          + (LEAST(COALESCE(TRY_CAST(LEAD_TIME_DAYS AS INTEGER), 14), 90) / 90 * 100 * 0.10)
        , 2) AS COMPOSITE_RISK_SCORE,
        0 AS SLA_BREACH_RATE,
        CURRENT_TIMESTAMP() AS FEATURE_TS
    FROM ' || :v_core_view;

    EXECUTE IMMEDIATE :v_sql;

    -- Count output (static table name - always FEATURES.SUPPLIER_RISK_FEATURES)
    SELECT COUNT(*) INTO :v_rows_out FROM FEATURES.SUPPLIER_RISK_FEATURES;

    GRANT SELECT ON TABLE FEATURES.SUPPLIER_RISK_FEATURES TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE FEATURES.SUPPLIER_RISK_FEATURES TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE FEATURES.SUPPLIER_RISK_FEATURES TO APPLICATION ROLE APP_VIEWER;

    -- Log step
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC, WARNING)
    SELECT :p_run_id, 1, 'BUILD_SUPPLIER_FEATURES', 'SUPPLIERS', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :v_warning;

    -- Write result to communication table
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'feature', 'SUPPLIER_RISK',
            'rows_out', :v_rows_out, 'source_view', :v_core_view, 'warning', :v_warning),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'feature', 'SUPPLIER_RISK',
        'rows_out', :v_rows_out, 'source_view', :v_core_view, 'warning', :v_warning);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 1, 'BUILD_SUPPLIER_FEATURES', 'SUPPLIERS', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'feature', 'SUPPLIER_RISK', 'error', :SQLERRM),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'feature', 'SUPPLIER_RISK', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.BUILD_SUPPLIER_FEATURES(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 20. BUILD_DELAY_FEATURES
-- ============================================================================
-- Actual columns in CORE.DISRUPTIONS (verified live):
--   SHIPMENT_ID, CARRIER, DELAY_DAYS, DELAY_PROBABILITY, TRANSPORT_MODE,
--   ORIGIN_PORT, DESTINATION_PORT, STATUS, FREIGHT_COST_USD, DISRUPTION_FLAG,
--   PO_ID, TRACKING_NUMBER
-- NOTE: NO SUPPLIER_ID in this view.
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.BUILD_DELAY_FEATURES(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_warning VARCHAR DEFAULT NULL;
    v_core_view VARCHAR;
    v_sql VARCHAR;
BEGIN
    SELECT CORE_VIEW INTO :v_core_view
    FROM CONFIG.DATASET_REGISTRY WHERE DATASET_ID = 'SHIPMENTS';

    -- Verify DELAY_DAYS exists in the CORE view (required for delay analytics)
    LET v_col_check INTEGER := 0;
    SELECT COUNT(*) INTO :v_col_check
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = 'CORE'
      AND TABLE_NAME = REPLACE(:v_core_view, 'CORE.', '')
      AND COLUMN_NAME = 'DELAY_DAYS';

    IF (v_col_check = 0) THEN
        v_warning := 'DELAY_DAYS column not found in ' || :v_core_view || '. Skipping delay feature build. Ensure DELAY_DAYS is mapped during onboarding.';

        INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, WARNING)
        SELECT :p_run_id, 2, 'BUILD_DELAY_FEATURES', 'SHIPMENTS', 'SKIPPED',
            :v_step_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :v_warning;

        UPDATE PIPELINE.LAST_BUILDER_RESULT SET
            RESULT = OBJECT_CONSTRUCT('status', 'SKIPPED', 'feature', 'DELAY_DISRUPTION', 'reason', :v_warning),
            UPDATED_AT = CURRENT_TIMESTAMP();

        RETURN OBJECT_CONSTRUCT('status', 'SKIPPED', 'feature', 'DELAY_DISRUPTION', 'reason', :v_warning);
    END IF;

    v_sql := 'CREATE OR REPLACE TABLE FEATURES.DELAY_DISRUPTION_FEATURES AS
    WITH carrier_stats AS (
        SELECT
            COALESCE(CARRIER, ''UNKNOWN'') AS CARRIER,
            AVG(DELAY_DAYS::FLOAT) AS CARRIER_AVG_DELAY,
            STDDEV(DELAY_DAYS::FLOAT) AS CARRIER_STDDEV_DELAY,
            COUNT(*) AS CARRIER_SHIPMENT_COUNT
        FROM ' || :v_core_view || '
        GROUP BY COALESCE(CARRIER, ''UNKNOWN'')
    ),
    route_stats AS (
        SELECT
            COALESCE(ORIGIN_PORT, ''UNKNOWN'') AS ORIGIN_PORT,
            COALESCE(DESTINATION_PORT, ''UNKNOWN'') AS DESTINATION_PORT,
            AVG(DELAY_DAYS::FLOAT) AS ROUTE_AVG_DELAY,
            COUNT(*) AS ROUTE_SHIPMENT_COUNT
        FROM ' || :v_core_view || '
        GROUP BY COALESCE(ORIGIN_PORT, ''UNKNOWN''), COALESCE(DESTINATION_PORT, ''UNKNOWN'')
    )
    SELECT
        sh.SHIPMENT_ID,
        COALESCE(sh.PO_ID, ''UNKNOWN'') AS PO_ID,
        COALESCE(sh.CARRIER, ''UNKNOWN'') AS CARRIER,
        COALESCE(sh.TRANSPORT_MODE, ''UNKNOWN'') AS TRANSPORT_MODE,
        COALESCE(sh.ORIGIN_PORT, ''UNKNOWN'') AS ORIGIN_PORT,
        COALESCE(sh.DESTINATION_PORT, ''UNKNOWN'') AS DESTINATION_PORT,
        COALESCE(sh.DELAY_DAYS::FLOAT, 0) AS DELAY_DAYS,
        COALESCE(sh.STATUS, ''UNKNOWN'') AS SHIPMENT_STATUS,
        COALESCE(sh.FREIGHT_COST_USD, 0) AS FREIGHT_COST_USD,
        COALESCE(sh.DELAY_PROBABILITY, 0) AS DELAY_PROBABILITY,
        COALESCE(sh.DISRUPTION_FLAG, FALSE) AS DISRUPTION_FLAG,
        COALESCE(cs.CARRIER_AVG_DELAY, 0) AS CARRIER_AVG_DELAY,
        COALESCE(cs.CARRIER_STDDEV_DELAY, 0) AS CARRIER_DELAY_VOLATILITY,
        COALESCE(cs.CARRIER_SHIPMENT_COUNT, 0) AS CARRIER_VOLUME,
        COALESCE(rs.ROUTE_AVG_DELAY, 0) AS ROUTE_AVG_DELAY,
        COALESCE(rs.ROUTE_SHIPMENT_COUNT, 0) AS ROUTE_VOLUME,
        CASE WHEN COALESCE(cs.CARRIER_STDDEV_DELAY, 0) > 0
            THEN (COALESCE(sh.DELAY_DAYS::FLOAT, 0) - COALESCE(cs.CARRIER_AVG_DELAY, 0))
                 / cs.CARRIER_STDDEV_DELAY ELSE 0
        END AS DELAY_Z_SCORE,
        CASE WHEN COALESCE(sh.DELAY_DAYS, 0) > 0 THEN 1 ELSE 0 END AS IS_DELAYED,
        CURRENT_TIMESTAMP() AS FEATURE_TS
    FROM ' || :v_core_view || ' sh
    LEFT JOIN carrier_stats cs ON cs.CARRIER = COALESCE(sh.CARRIER, ''UNKNOWN'')
    LEFT JOIN route_stats rs ON rs.ORIGIN_PORT = COALESCE(sh.ORIGIN_PORT, ''UNKNOWN'')
                             AND rs.DESTINATION_PORT = COALESCE(sh.DESTINATION_PORT, ''UNKNOWN'')';

    EXECUTE IMMEDIATE :v_sql;

    SELECT COUNT(*) INTO :v_rows_out FROM FEATURES.DELAY_DISRUPTION_FEATURES;

    GRANT SELECT ON TABLE FEATURES.DELAY_DISRUPTION_FEATURES TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE FEATURES.DELAY_DISRUPTION_FEATURES TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE FEATURES.DELAY_DISRUPTION_FEATURES TO APPLICATION ROLE APP_VIEWER;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC, WARNING)
    SELECT :p_run_id, 2, 'BUILD_DELAY_FEATURES', 'SHIPMENTS', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :v_warning;

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'feature', 'DELAY_DISRUPTION',
            'rows_out', :v_rows_out, 'source_view', :v_core_view, 'warning', :v_warning),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'feature', 'DELAY_DISRUPTION',
        'rows_out', :v_rows_out, 'source_view', :v_core_view, 'warning', :v_warning);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 2, 'BUILD_DELAY_FEATURES', 'SHIPMENTS', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'feature', 'DELAY_DISRUPTION', 'error', :SQLERRM),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'feature', 'DELAY_DISRUPTION', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.BUILD_DELAY_FEATURES(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 21. BUILD_INVENTORY_FEATURES
-- ============================================================================
-- Actual columns in CORE.INVENTORY (verified live):
--   INVENTORY_ID, MATERIAL_ID, PLANT_CODE, UNRESTRICTED_QTY, IN_TRANSIT_QTY,
--   DAYS_OF_SUPPLY, INVENTORY_TURNS, ABC_CLASS, REORDER_TRIGGERED,
--   STOCKOUT_FLAG, STORAGE_LOCATION, TOTAL_VALUE_USD
-- Graceful degradation: SAFETY_STOCK, REORDER_POINT, DAILY_DEMAND not available.
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.BUILD_INVENTORY_FEATURES(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_warning VARCHAR DEFAULT NULL;
    v_core_view VARCHAR;
    v_sql VARCHAR;
BEGIN
    SELECT CORE_VIEW INTO :v_core_view
    FROM CONFIG.DATASET_REGISTRY WHERE DATASET_ID = 'INVENTORY';

    v_sql := 'CREATE OR REPLACE TABLE FEATURES.INVENTORY_HEALTH_FEATURES AS
    SELECT
        MATERIAL_ID,
        COALESCE(INVENTORY_ID, ''UNKNOWN'') AS INVENTORY_ID,
        COALESCE(PLANT_CODE, ''DEFAULT'') AS PLANT_CODE,
        COALESCE(TRY_CAST(UNRESTRICTED_QTY AS FLOAT), 0) AS QUANTITY_ON_HAND,
        COALESCE(TRY_CAST(IN_TRANSIT_QTY AS FLOAT), 0) AS IN_TRANSIT_QTY,
        COALESCE(TRY_CAST(DAYS_OF_SUPPLY AS FLOAT), 0) AS DAYS_OF_SUPPLY,
        COALESCE(TRY_CAST(INVENTORY_TURNS AS FLOAT), 0) AS INVENTORY_TURNS,
        COALESCE(ABC_CLASS, ''C'') AS ABC_CLASS,
        COALESCE(TRY_CAST(TOTAL_VALUE_USD AS FLOAT), 0) AS TOTAL_VALUE_USD,
        COALESCE(STOCKOUT_FLAG, FALSE) AS STOCKOUT_FLAG,
        COALESCE(REORDER_TRIGGERED, FALSE) AS REORDER_TRIGGERED,
        COALESCE(TRY_CAST(UNRESTRICTED_QTY AS FLOAT), 0)
            + COALESCE(TRY_CAST(IN_TRANSIT_QTY AS FLOAT), 0) AS EFFECTIVE_STOCK,
        CASE WHEN COALESCE(TRY_CAST(DAYS_OF_SUPPLY AS FLOAT), 0) > 0
            THEN COALESCE(TRY_CAST(UNRESTRICTED_QTY AS FLOAT), 0) / TRY_CAST(DAYS_OF_SUPPLY AS FLOAT)
            ELSE 0
        END AS ESTIMATED_DAILY_DEMAND,
        CASE WHEN COALESCE(TRY_CAST(DAYS_OF_SUPPLY AS FLOAT), 0) > 0
            THEN COALESCE(TRY_CAST(UNRESTRICTED_QTY AS FLOAT), 0)
                 - (COALESCE(TRY_CAST(UNRESTRICTED_QTY AS FLOAT), 0) / TRY_CAST(DAYS_OF_SUPPLY AS FLOAT) * 7)
            ELSE 0
        END AS SAFETY_STOCK_GAP,
        COALESCE(TRY_CAST(DAYS_OF_SUPPLY AS FLOAT), 0) AS DAYS_OF_COVER,
        ROUND(LEAST(100, GREATEST(0,
            LEAST(COALESCE(TRY_CAST(DAYS_OF_SUPPLY AS FLOAT), 0) / 60, 1) * 40
            + CASE WHEN COALESCE(STOCKOUT_FLAG, FALSE) = FALSE THEN 30 ELSE 0 END
            + CASE WHEN COALESCE(REORDER_TRIGGERED, FALSE) = FALSE THEN 20 ELSE 5 END
            + CASE WHEN COALESCE(TRY_CAST(IN_TRANSIT_QTY AS FLOAT), 0) > 0 THEN 10 ELSE 0 END
        )), 2) AS INVENTORY_HEALTH_SCORE,
        CASE WHEN COALESCE(STOCKOUT_FLAG, FALSE) = TRUE
              OR COALESCE(TRY_CAST(DAYS_OF_SUPPLY AS FLOAT), 0) < 3
            THEN TRUE ELSE FALSE
        END AS STOCKOUT_RISK,
        CURRENT_TIMESTAMP() AS FEATURE_TS
    FROM ' || :v_core_view;

    EXECUTE IMMEDIATE :v_sql;

    SELECT COUNT(*) INTO :v_rows_out FROM FEATURES.INVENTORY_HEALTH_FEATURES;

    GRANT SELECT ON TABLE FEATURES.INVENTORY_HEALTH_FEATURES TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE FEATURES.INVENTORY_HEALTH_FEATURES TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE FEATURES.INVENTORY_HEALTH_FEATURES TO APPLICATION ROLE APP_VIEWER;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC, WARNING)
    SELECT :p_run_id, 3, 'BUILD_INVENTORY_FEATURES', 'INVENTORY', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :v_warning;

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'feature', 'INVENTORY_HEALTH',
            'rows_out', :v_rows_out, 'source_view', :v_core_view, 'warning', :v_warning),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'feature', 'INVENTORY_HEALTH',
        'rows_out', :v_rows_out, 'source_view', :v_core_view, 'warning', :v_warning);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 3, 'BUILD_INVENTORY_FEATURES', 'INVENTORY', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'feature', 'INVENTORY_HEALTH', 'error', :SQLERRM),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'feature', 'INVENTORY_HEALTH', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.BUILD_INVENTORY_FEATURES(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 22. RUN_FEATURE_PIPELINE — Metadata-driven orchestration
-- ============================================================================
-- Dynamic dispatch: calls BUILDER_PROCEDURE from FEATURE_CATALOG.
-- Uses PIPELINE.LAST_BUILDER_RESULT to communicate results (avoids
-- EXECUTE IMMEDIATE INTO limitation in Native App setup scripts).
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_FEATURE_PIPELINE()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_run_id VARCHAR DEFAULT UUID_STRING();
    v_pipeline_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_result VARIANT;
    v_feature_results ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_built INTEGER DEFAULT 0;
    v_skipped INTEGER DEFAULT 0;
    v_failed INTEGER DEFAULT 0;
    v_feature_id VARCHAR;
    v_builder_proc VARCHAR;
    v_required_datasets ARRAY;
    v_all_required_available BOOLEAN;
    v_dataset_check VARCHAR;
    v_ds_count INTEGER;
    v_call_sql VARCHAR;
    v_step_order INTEGER DEFAULT 0;
    c_features CURSOR FOR
        SELECT FEATURE_ID, BUILDER_PROCEDURE, REQUIRED_DATASETS
        FROM CONFIG.FEATURE_CATALOG
        WHERE ENABLED = TRUE
        ORDER BY EXECUTION_ORDER;
BEGIN
    INSERT INTO PIPELINE.RUN_HISTORY (RUN_ID, PIPELINE_NAME, STATUS, STARTED_AT)
    SELECT :v_run_id, 'FEATURE_PIPELINE', 'RUNNING', :v_pipeline_start;

    INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
    SELECT :v_run_id, 'INFO', 'Feature pipeline started. Run ID: ' || :v_run_id;

    CALL CONFIG.DISCOVER_PIPELINE_CAPABILITIES();

    INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
    SELECT :v_run_id, 'INFO', 'Capabilities discovered.';

    FOR rec IN c_features DO
        v_feature_id := rec.FEATURE_ID;
        v_builder_proc := rec.BUILDER_PROCEDURE;
        v_required_datasets := rec.REQUIRED_DATASETS;
        v_all_required_available := TRUE;
        v_step_order := :v_step_order + 1;

        FOR i IN 0 TO ARRAY_SIZE(:v_required_datasets) - 1 DO
            v_dataset_check := GET(:v_required_datasets, i)::VARCHAR;
            v_ds_count := 0;

            SELECT COUNT(*) INTO :v_ds_count
            FROM CONFIG.PIPELINE_CAPABILITIES
            WHERE DATASET_ID = :v_dataset_check AND IS_AVAILABLE = TRUE;

            IF (v_ds_count = 0) THEN
                v_all_required_available := FALSE;
            END IF;
        END FOR;

        IF (NOT v_all_required_available) THEN
            v_skipped := :v_skipped + 1;
            v_feature_results := ARRAY_APPEND(:v_feature_results,
                OBJECT_CONSTRUCT('feature', :v_feature_id, 'status', 'SKIPPED',
                    'reason', 'Required dataset(s) not available'));

            INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, STATUS, STARTED_AT, ENDED_AT, WARNING)
            SELECT :v_run_id, :v_step_order, :v_feature_id, 'SKIPPED',
                CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP(), 'Required datasets not available';

            INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
            SELECT :v_run_id, 'WARN', 'Skipping ' || :v_feature_id;
        ELSE
            INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
            SELECT :v_run_id, 'INFO', 'Building: ' || :v_feature_id || ' via ' || :v_builder_proc;

            BEGIN
                -- Dynamic dispatch: call builder, then read result from communication table
                v_call_sql := 'CALL ' || :v_builder_proc || '(''' || :v_run_id || ''')';
                EXECUTE IMMEDIATE :v_call_sql;

                -- Read result from communication table
                SELECT RESULT INTO :v_result FROM PIPELINE.LAST_BUILDER_RESULT;

                IF (v_result:status::VARCHAR = 'SUCCESS') THEN
                    v_built := :v_built + 1;
                ELSE
                    v_failed := :v_failed + 1;
                END IF;
                v_feature_results := ARRAY_APPEND(:v_feature_results, :v_result);
            EXCEPTION WHEN OTHER THEN
                v_failed := :v_failed + 1;
                v_feature_results := ARRAY_APPEND(:v_feature_results,
                    OBJECT_CONSTRUCT('feature', :v_feature_id, 'status', 'FAILED', 'error', :SQLERRM));

                INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
                SELECT :v_run_id, 'ERROR', :v_feature_id || ' failed: ' || :SQLERRM;
            END;
        END IF;
    END FOR;

    UPDATE PIPELINE.RUN_HISTORY SET
        STATUS = CASE
            WHEN :v_failed > 0 AND :v_built > 0 THEN 'PARTIAL'
            WHEN :v_failed > 0 THEN 'FAILED'
            ELSE 'SUCCESS'
        END,
        ENDED_AT = CURRENT_TIMESTAMP(),
        DURATION_SEC = TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()),
        FEATURES_BUILT = :v_built,
        FEATURES_SKIPPED = :v_skipped,
        FEATURES_FAILED = :v_failed,
        METADATA = OBJECT_CONSTRUCT('results', :v_feature_results)
    WHERE RUN_ID = :v_run_id;

    INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
    SELECT :v_run_id, 'INFO', 'Complete. Built: ' || :v_built || ' Skipped: ' || :v_skipped || ' Failed: ' || :v_failed;

    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'PIPELINE', 'FEATURE_PIPELINE_COMPLETE', OBJECT_CONSTRUCT(
        'run_id', :v_run_id, 'built', :v_built, 'skipped', :v_skipped, 'failed', :v_failed,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()));

    RETURN OBJECT_CONSTRUCT(
        'status', CASE WHEN :v_failed > 0 AND :v_built > 0 THEN 'PARTIAL'
                       WHEN :v_failed > 0 THEN 'FAILED' ELSE 'SUCCESS' END,
        'run_id', :v_run_id,
        'features_built', :v_built,
        'features_skipped', :v_skipped,
        'features_failed', :v_failed,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()),
        'results', :v_feature_results);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_FEATURE_PIPELINE() TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- ============================================================================
-- 23. RUN_ASCEND_ANALYTICS — updated with Gold (Phase 4)
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_ASCEND_ANALYTICS()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_analytics_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_feature_result VARIANT;
    v_ml_result VARIANT;
    v_gold_result VARIANT;
    v_agent_result VARIANT;
    v_overall_status VARCHAR DEFAULT 'SUCCESS';
    v_results ARRAY DEFAULT ARRAY_CONSTRUCT();
BEGIN
    CALL CONFIG.SEED_FEATURE_CATALOG();
    CALL CONFIG.SEED_MODEL_CATALOG();
    CALL CONFIG.SEED_GOLD_CATALOG();
    CALL CONFIG.SEED_AGENT_CATALOG();

    -- Phase 2: Feature Engineering
    CALL CONFIG.RUN_FEATURE_PIPELINE() INTO :v_feature_result;
    v_results := ARRAY_APPEND(:v_results, OBJECT_CONSTRUCT('phase', 'FEATURES', 'result', :v_feature_result));
    IF (v_feature_result:status::VARCHAR = 'FAILED') THEN
        v_overall_status := 'PARTIAL';
    END IF;

    -- Phase 3: ML Pipeline (graceful)
    BEGIN
        CALL CONFIG.RUN_ML_PIPELINE() INTO :v_ml_result;
        v_results := ARRAY_APPEND(:v_results, OBJECT_CONSTRUCT('phase', 'ML', 'result', :v_ml_result));
        IF (v_ml_result:status::VARCHAR = 'FAILED') THEN
            v_overall_status := 'PARTIAL';
        END IF;
    EXCEPTION WHEN OTHER THEN
        v_ml_result := OBJECT_CONSTRUCT('status', 'SKIPPED', 'reason', :SQLERRM);
        v_results := ARRAY_APPEND(:v_results, OBJECT_CONSTRUCT('phase', 'ML', 'result', :v_ml_result));
    END;

    -- Phase 4: Gold Layer (graceful)
    BEGIN
        CALL CONFIG.RUN_GOLD_PIPELINE() INTO :v_gold_result;
        v_results := ARRAY_APPEND(:v_results, OBJECT_CONSTRUCT('phase', 'GOLD', 'result', :v_gold_result));
        IF (v_gold_result:status::VARCHAR = 'FAILED') THEN
            v_overall_status := 'PARTIAL';
        END IF;
    EXCEPTION WHEN OTHER THEN
        v_gold_result := OBJECT_CONSTRUCT('status', 'SKIPPED', 'reason', :SQLERRM);
        v_results := ARRAY_APPEND(:v_results, OBJECT_CONSTRUCT('phase', 'GOLD', 'result', :v_gold_result));
    END;

    -- Phase 5: AI Agents (graceful)
    BEGIN
        CALL CONFIG.RUN_AGENT_PIPELINE() INTO :v_agent_result;
        v_results := ARRAY_APPEND(:v_results, OBJECT_CONSTRUCT('phase', 'AGENTS', 'result', :v_agent_result));
        IF (v_agent_result:status::VARCHAR = 'FAILED') THEN
            v_overall_status := 'PARTIAL';
        END IF;
    EXCEPTION WHEN OTHER THEN
        v_agent_result := OBJECT_CONSTRUCT('status', 'SKIPPED', 'reason', :SQLERRM);
        v_results := ARRAY_APPEND(:v_results, OBJECT_CONSTRUCT('phase', 'AGENTS', 'result', :v_agent_result));
    END;

    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'PIPELINE', 'ANALYTICS_COMPLETE', OBJECT_CONSTRUCT(
        'status', :v_overall_status,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_analytics_start, CURRENT_TIMESTAMP()),
        'phases_completed', ARRAY_CONSTRUCT('FEATURES', 'ML', 'GOLD', 'AGENTS'));

    RETURN OBJECT_CONSTRUCT(
        'status', :v_overall_status,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_analytics_start, CURRENT_TIMESTAMP()),
        'phases', :v_results);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_ASCEND_ANALYTICS() TO APPLICATION ROLE APP_ADMIN;



-- ╔══════════════════════════════════════════════════════════════════════════════╗
-- ║  MODULE: ML PIPELINE                                                       ║
-- ║  Sections 24–28: Model registration, prediction builders, orchestration    ║
-- ║  Models are registered FROM packaged artifacts during app installation.    ║
-- ║  If registration fails, rule-based fallback is used (pipeline never stops).║
-- ╚══════════════════════════════════════════════════════════════════════════════╝


-- ============================================================================
-- 24. ML SCHEMA + MODEL REGISTRATION
-- ============================================================================
CREATE SCHEMA IF NOT EXISTS ML;

GRANT USAGE ON SCHEMA ML TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON SCHEMA ML TO APPLICATION ROLE APP_USER;
GRANT USAGE ON SCHEMA ML TO APPLICATION ROLE APP_VIEWER;

-- Register trained models from packaged artifacts (provider-trained, inference only)
-- Path is relative to the version stage root (where manifest.yml lives)
CREATE MODEL IF NOT EXISTS FEATURES.ASCEND_DELAY_CLASSIFIER
    FROM '/models/ASCEND_DELAY_CLASSIFIER/versions/V1';

CREATE MODEL IF NOT EXISTS FEATURES.ASCEND_STOCKOUT_SCORER
    FROM '/models/ASCEND_STOCKOUT_SCORER/versions/V1';

GRANT USAGE ON MODEL FEATURES.ASCEND_DELAY_CLASSIFIER TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON MODEL FEATURES.ASCEND_STOCKOUT_SCORER TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 25. PREDICTION TABLES + MODEL_CATALOG
-- ============================================================================
CREATE TABLE IF NOT EXISTS ML.DELAY_PREDICTIONS (
    SHIPMENT_ID VARCHAR NOT NULL,
    PO_ID VARCHAR,
    CARRIER VARCHAR,
    DELAY_PREDICTION NUMBER,
    DELAY_PROB_SCORE FLOAT,
    FEATURE_COVERAGE_PCT FLOAT,
    DEFAULTED_FEATURE_COUNT INTEGER,
    ENGINE_TYPE VARCHAR(20),
    ENGINE_NAME VARCHAR(100),
    ENGINE_VERSION VARCHAR(20),
    FALLBACK_USED BOOLEAN DEFAULT FALSE,
    RUN_ID VARCHAR(36),
    PREDICTION_TS TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

CREATE TABLE IF NOT EXISTS ML.STOCKOUT_PREDICTIONS (
    INVENTORY_ID VARCHAR NOT NULL,
    MATERIAL_ID VARCHAR,
    PLANT_CODE VARCHAR,
    STOCKOUT_DAYS_PREDICTED FLOAT,
    FEATURE_COVERAGE_PCT FLOAT,
    DEFAULTED_FEATURE_COUNT INTEGER,
    ENGINE_TYPE VARCHAR(20),
    ENGINE_NAME VARCHAR(100),
    ENGINE_VERSION VARCHAR(20),
    FALLBACK_USED BOOLEAN DEFAULT FALSE,
    RUN_ID VARCHAR(36),
    PREDICTION_TS TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

GRANT SELECT ON ALL TABLES IN SCHEMA ML TO APPLICATION ROLE APP_ADMIN;
GRANT SELECT ON ALL TABLES IN SCHEMA ML TO APPLICATION ROLE APP_USER;
GRANT SELECT ON ALL TABLES IN SCHEMA ML TO APPLICATION ROLE APP_VIEWER;

CREATE OR REPLACE TABLE CONFIG.MODEL_CATALOG (
    MODEL_ID VARCHAR(50) PRIMARY KEY,
    MODEL_NAME VARCHAR(100) NOT NULL,
    DESCRIPTION VARCHAR(1000),
    ENGINE_TYPE VARCHAR(20) NOT NULL,
    ENGINE_NAME VARCHAR(200) NOT NULL,
    ENGINE_VERSION VARCHAR(20) NOT NULL,
    PREDICTION_METHOD VARCHAR(50) DEFAULT 'PREDICT',
    SOURCE_FEATURE_TABLE VARCHAR(200) NOT NULL,
    OUTPUT_TABLE VARCHAR(200) NOT NULL,
    BUILDER_PROCEDURE VARCHAR(200) NOT NULL,
    REQUIRED_DATASETS ARRAY NOT NULL,
    FEATURE_COVERAGE_PCT FLOAT,
    DEFAULTED_FEATURE_COUNT INTEGER,
    ENABLED BOOLEAN DEFAULT TRUE,
    DISABLED_REASON VARCHAR(500),
    EXECUTION_ORDER INTEGER DEFAULT 100,
    VERSION INTEGER DEFAULT 1,
    CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);


-- ============================================================================
-- 26. SEED_MODEL_CATALOG
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.SEED_MODEL_CATALOG()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
BEGIN
    MERGE INTO CONFIG.MODEL_CATALOG tgt
    USING (
        SELECT 'DELAY_CLASSIFIER' AS MID,
            'Shipment Delay Classifier' AS MN,
            'XGBoost binary classifier. Predicts delay risk from carrier/route/shipment features.' AS D,
            'MODEL' AS ET,
            'FEATURES.ASCEND_DELAY_CLASSIFIER' AS EN,
            'V1' AS EV,
            'PREDICT' AS PM,
            'FEATURES.DELAY_DISRUPTION_FEATURES' AS SFT,
            'ML.DELAY_PREDICTIONS' AS OT,
            'CONFIG.RUN_DELAY_PREDICTIONS' AS BP,
            ARRAY_CONSTRUCT('SHIPMENTS') AS RD,
            42.9 AS FCP,
            8 AS DFC,
            TRUE AS ENBL, NULL AS DR, 10 AS EO, 1 AS V
        UNION ALL
        SELECT 'STOCKOUT_SCORER',
            'Stockout Risk Scorer',
            'XGBoost regressor. Predicts days to stockout from inventory health features.',
            'MODEL',
            'FEATURES.ASCEND_STOCKOUT_SCORER',
            'V1',
            'PREDICT',
            'FEATURES.INVENTORY_HEALTH_FEATURES',
            'ML.STOCKOUT_PREDICTIONS',
            'CONFIG.RUN_STOCKOUT_PREDICTIONS',
            ARRAY_CONSTRUCT('INVENTORY'),
            69.2, 4,
            TRUE, NULL, 20, 1
    ) src
    ON tgt.MODEL_ID = src.MID
    WHEN MATCHED THEN UPDATE SET
        MODEL_NAME = src.MN, DESCRIPTION = src.D, ENGINE_TYPE = src.ET,
        ENGINE_NAME = src.EN, ENGINE_VERSION = src.EV, PREDICTION_METHOD = src.PM,
        SOURCE_FEATURE_TABLE = src.SFT, OUTPUT_TABLE = src.OT,
        BUILDER_PROCEDURE = src.BP, REQUIRED_DATASETS = src.RD,
        FEATURE_COVERAGE_PCT = src.FCP, DEFAULTED_FEATURE_COUNT = src.DFC,
        ENABLED = src.ENBL, DISABLED_REASON = src.DR,
        EXECUTION_ORDER = src.EO, VERSION = src.V, UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (
        MODEL_ID, MODEL_NAME, DESCRIPTION, ENGINE_TYPE, ENGINE_NAME, ENGINE_VERSION,
        PREDICTION_METHOD, SOURCE_FEATURE_TABLE, OUTPUT_TABLE, BUILDER_PROCEDURE,
        REQUIRED_DATASETS, FEATURE_COVERAGE_PCT, DEFAULTED_FEATURE_COUNT,
        ENABLED, DISABLED_REASON, EXECUTION_ORDER, VERSION)
    VALUES (src.MID, src.MN, src.D, src.ET, src.EN, src.EV, src.PM,
        src.SFT, src.OT, src.BP, src.RD, src.FCP, src.DFC,
        src.ENBL, src.DR, src.EO, src.V);

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'models_registered', 2);
END;
$$;


-- ============================================================================
-- 27. RUN_DELAY_PREDICTIONS
-- ============================================================================
-- Primary: FEATURES.ASCEND_DELAY_CLASSIFIER!PREDICT (app-owned model)
-- Fallback: Rule-based (DELAY_PROBABILITY threshold)
-- Feature mapping documented in Phase 3 discovery report.
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_DELAY_PREDICTIONS(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_warning VARCHAR DEFAULT NULL;
    v_engine_type VARCHAR DEFAULT 'MODEL';
    v_engine_name VARCHAR DEFAULT 'FEATURES.ASCEND_DELAY_CLASSIFIER';
    v_engine_version VARCHAR DEFAULT 'V1';
    v_fallback BOOLEAN DEFAULT FALSE;
BEGIN
    -- Attempt real model inference
    BEGIN
        CREATE OR REPLACE TABLE ML.DELAY_PREDICTIONS AS
        SELECT
            SHIPMENT_ID,
            PO_ID,
            CARRIER,
            FEATURES.ASCEND_DELAY_CLASSIFIER!PREDICT(
                DELAY_DAYS::NUMBER,
                DELAY_PROBABILITY::FLOAT,
                0::NUMBER,
                CARRIER_AVG_DELAY::FLOAT,
                DELAY_PROBABILITY::FLOAT,
                ROUTE_AVG_DELAY::FLOAT,
                0::FLOAT,
                CASE WHEN DISRUPTION_FLAG = TRUE THEN 1 ELSE 0 END::NUMBER,
                0::NUMBER,
                0::NUMBER,
                CASE TRANSPORT_MODE
                    WHEN 'AIR' THEN 1 WHEN 'SEA' THEN 2
                    WHEN 'ROAD' THEN 3 WHEN 'RAIL' THEN 4 ELSE 0
                END::NUMBER,
                0::FLOAT,
                0::FLOAT,
                0::FLOAT
            ):DELAY_PREDICTION::NUMBER AS DELAY_PREDICTION,
            FEATURES.ASCEND_DELAY_CLASSIFIER!PREDICT_PROBA(
                DELAY_DAYS::NUMBER,
                DELAY_PROBABILITY::FLOAT,
                0::NUMBER,
                CARRIER_AVG_DELAY::FLOAT,
                DELAY_PROBABILITY::FLOAT,
                ROUTE_AVG_DELAY::FLOAT,
                0::FLOAT,
                CASE WHEN DISRUPTION_FLAG = TRUE THEN 1 ELSE 0 END::NUMBER,
                0::NUMBER,
                0::NUMBER,
                CASE TRANSPORT_MODE
                    WHEN 'AIR' THEN 1 WHEN 'SEA' THEN 2
                    WHEN 'ROAD' THEN 3 WHEN 'RAIL' THEN 4 ELSE 0
                END::NUMBER,
                0::FLOAT,
                0::FLOAT,
                0::FLOAT
            ):PREDICT_PROBA_1::FLOAT AS DELAY_PROB_SCORE,
            42.9 AS FEATURE_COVERAGE_PCT,
            8 AS DEFAULTED_FEATURE_COUNT,
            'MODEL' AS ENGINE_TYPE,
            'FEATURES.ASCEND_DELAY_CLASSIFIER' AS ENGINE_NAME,
            'V1' AS ENGINE_VERSION,
            FALSE AS FALLBACK_USED,
            :p_run_id AS RUN_ID,
            CURRENT_TIMESTAMP() AS PREDICTION_TS
        FROM FEATURES.DELAY_DISRUPTION_FEATURES;

    EXCEPTION WHEN OTHER THEN
        -- Fallback: rule-based prediction engine
        v_warning := 'Model unavailable (' || :SQLERRM || '). Using rule-based fallback.';
        v_engine_type := 'RULE_ENGINE';
        v_engine_name := 'DELAY_RULE_ENGINE';
        v_engine_version := 'V1';
        v_fallback := TRUE;

        CREATE OR REPLACE TABLE ML.DELAY_PREDICTIONS AS
        SELECT
            SHIPMENT_ID,
            PO_ID,
            CARRIER,
            CASE WHEN DELAY_PROBABILITY > 0.5 OR DELAY_DAYS > 0 THEN 1 ELSE 0 END AS DELAY_PREDICTION,
            DELAY_PROBABILITY AS DELAY_PROB_SCORE,
            42.9 AS FEATURE_COVERAGE_PCT,
            8 AS DEFAULTED_FEATURE_COUNT,
            'RULE_ENGINE' AS ENGINE_TYPE,
            'DELAY_RULE_ENGINE' AS ENGINE_NAME,
            'V1' AS ENGINE_VERSION,
            TRUE AS FALLBACK_USED,
            :p_run_id AS RUN_ID,
            CURRENT_TIMESTAMP() AS PREDICTION_TS
        FROM FEATURES.DELAY_DISRUPTION_FEATURES;
    END;

    SELECT COUNT(*) INTO :v_rows_out FROM ML.DELAY_PREDICTIONS;

    GRANT SELECT ON TABLE ML.DELAY_PREDICTIONS TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE ML.DELAY_PREDICTIONS TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE ML.DELAY_PREDICTIONS TO APPLICATION ROLE APP_VIEWER;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC, WARNING, METADATA)
    SELECT :p_run_id, 1, 'RUN_DELAY_PREDICTIONS', 'SHIPMENTS', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :v_warning,
        OBJECT_CONSTRUCT('engine_type', :v_engine_type, 'engine_name', :v_engine_name,
            'engine_version', :v_engine_version, 'feature_coverage_pct', 42.9,
            'defaulted_features', 8, 'fallback_used', :v_fallback);

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'model', 'DELAY_CLASSIFIER',
            'rows_out', :v_rows_out, 'engine_type', :v_engine_type,
            'engine_name', :v_engine_name, 'engine_version', :v_engine_version,
            'fallback_used', :v_fallback, 'warning', :v_warning),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'model', 'DELAY_CLASSIFIER',
        'rows_out', :v_rows_out, 'engine_type', :v_engine_type,
        'engine_name', :v_engine_name, 'engine_version', :v_engine_version,
        'fallback_used', :v_fallback, 'warning', :v_warning);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 1, 'RUN_DELAY_PREDICTIONS', 'SHIPMENTS', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'model', 'DELAY_CLASSIFIER', 'error', :SQLERRM),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'model', 'DELAY_CLASSIFIER', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_DELAY_PREDICTIONS(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 28a. RUN_STOCKOUT_PREDICTIONS
-- ============================================================================
-- Primary: FEATURES.ASCEND_STOCKOUT_SCORER!PREDICT (app-owned model)
-- Fallback: Rule-based (DAYS_OF_SUPPLY threshold)
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_STOCKOUT_PREDICTIONS(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_warning VARCHAR DEFAULT NULL;
    v_engine_type VARCHAR DEFAULT 'MODEL';
    v_engine_name VARCHAR DEFAULT 'FEATURES.ASCEND_STOCKOUT_SCORER';
    v_engine_version VARCHAR DEFAULT 'V1';
    v_fallback BOOLEAN DEFAULT FALSE;
BEGIN
    -- Attempt real model inference
    BEGIN
        CREATE OR REPLACE TABLE ML.STOCKOUT_PREDICTIONS AS
        SELECT
            INVENTORY_ID,
            MATERIAL_ID,
            PLANT_CODE,
            FEATURES.ASCEND_STOCKOUT_SCORER!PREDICT(
                INVENTORY_ID::VARCHAR,
                QUANTITY_ON_HAND::FLOAT,
                IN_TRANSIT_QTY::FLOAT,
                DAYS_OF_SUPPLY::FLOAT,
                INVENTORY_TURNS::FLOAT,
                SAFETY_STOCK_GAP::FLOAT,
                DAYS_OF_COVER::FLOAT,
                TOTAL_VALUE_USD::FLOAT,
                CASE ABC_CLASS WHEN 'A' THEN 3 WHEN 'B' THEN 2 ELSE 1 END::NUMBER,
                1::NUMBER,
                14::NUMBER,
                0.2::FLOAT,
                0.5::FLOAT
            ):STOCKOUT_DAYS_PREDICTED::FLOAT AS STOCKOUT_DAYS_PREDICTED,
            69.2 AS FEATURE_COVERAGE_PCT,
            4 AS DEFAULTED_FEATURE_COUNT,
            'MODEL' AS ENGINE_TYPE,
            'FEATURES.ASCEND_STOCKOUT_SCORER' AS ENGINE_NAME,
            'V1' AS ENGINE_VERSION,
            FALSE AS FALLBACK_USED,
            :p_run_id AS RUN_ID,
            CURRENT_TIMESTAMP() AS PREDICTION_TS
        FROM FEATURES.INVENTORY_HEALTH_FEATURES;

    EXCEPTION WHEN OTHER THEN
        -- Fallback: rule-based prediction engine
        v_warning := 'Model unavailable (' || :SQLERRM || '). Using rule-based fallback.';
        v_engine_type := 'RULE_ENGINE';
        v_engine_name := 'STOCKOUT_RULE_ENGINE';
        v_engine_version := 'V1';
        v_fallback := TRUE;

        CREATE OR REPLACE TABLE ML.STOCKOUT_PREDICTIONS AS
        SELECT
            INVENTORY_ID,
            MATERIAL_ID,
            PLANT_CODE,
            CASE
                WHEN DAYS_OF_SUPPLY <= 0 THEN 0
                WHEN STOCKOUT_RISK = TRUE THEN GREATEST(DAYS_OF_SUPPLY * 0.5, 1)
                ELSE DAYS_OF_SUPPLY
            END AS STOCKOUT_DAYS_PREDICTED,
            69.2 AS FEATURE_COVERAGE_PCT,
            4 AS DEFAULTED_FEATURE_COUNT,
            'RULE_ENGINE' AS ENGINE_TYPE,
            'STOCKOUT_RULE_ENGINE' AS ENGINE_NAME,
            'V1' AS ENGINE_VERSION,
            TRUE AS FALLBACK_USED,
            :p_run_id AS RUN_ID,
            CURRENT_TIMESTAMP() AS PREDICTION_TS
        FROM FEATURES.INVENTORY_HEALTH_FEATURES;
    END;

    SELECT COUNT(*) INTO :v_rows_out FROM ML.STOCKOUT_PREDICTIONS;

    GRANT SELECT ON TABLE ML.STOCKOUT_PREDICTIONS TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE ML.STOCKOUT_PREDICTIONS TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE ML.STOCKOUT_PREDICTIONS TO APPLICATION ROLE APP_VIEWER;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC, WARNING, METADATA)
    SELECT :p_run_id, 2, 'RUN_STOCKOUT_PREDICTIONS', 'INVENTORY', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :v_warning,
        OBJECT_CONSTRUCT('engine_type', :v_engine_type, 'engine_name', :v_engine_name,
            'engine_version', :v_engine_version, 'feature_coverage_pct', 69.2,
            'defaulted_features', 4, 'fallback_used', :v_fallback);

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'model', 'STOCKOUT_SCORER',
            'rows_out', :v_rows_out, 'engine_type', :v_engine_type,
            'engine_name', :v_engine_name, 'engine_version', :v_engine_version,
            'fallback_used', :v_fallback, 'warning', :v_warning),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'model', 'STOCKOUT_SCORER',
        'rows_out', :v_rows_out, 'engine_type', :v_engine_type,
        'engine_name', :v_engine_name, 'engine_version', :v_engine_version,
        'fallback_used', :v_fallback, 'warning', :v_warning);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 2, 'RUN_STOCKOUT_PREDICTIONS', 'INVENTORY', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'model', 'STOCKOUT_SCORER', 'error', :SQLERRM),
        UPDATED_AT = CURRENT_TIMESTAMP();

    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'model', 'STOCKOUT_SCORER', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_STOCKOUT_PREDICTIONS(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 28b. RUN_ML_PIPELINE — metadata-driven orchestrator
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_ML_PIPELINE()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_run_id VARCHAR DEFAULT UUID_STRING();
    v_pipeline_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_result VARIANT;
    v_model_results ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_built INTEGER DEFAULT 0;
    v_skipped INTEGER DEFAULT 0;
    v_failed INTEGER DEFAULT 0;
    v_model_id VARCHAR;
    v_builder_proc VARCHAR;
    v_required_datasets ARRAY;
    v_all_required_available BOOLEAN;
    v_dataset_check VARCHAR;
    v_ds_count INTEGER;
    v_call_sql VARCHAR;
    c_models CURSOR FOR
        SELECT MODEL_ID, BUILDER_PROCEDURE, REQUIRED_DATASETS
        FROM CONFIG.MODEL_CATALOG
        WHERE ENABLED = TRUE
        ORDER BY EXECUTION_ORDER;
BEGIN
    INSERT INTO PIPELINE.RUN_HISTORY (RUN_ID, PIPELINE_NAME, STATUS, STARTED_AT)
    SELECT :v_run_id, 'ML_PIPELINE', 'RUNNING', :v_pipeline_start;

    INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
    SELECT :v_run_id, 'INFO', 'ML pipeline started. Run ID: ' || :v_run_id;

    FOR rec IN c_models DO
        v_model_id := rec.MODEL_ID;
        v_builder_proc := rec.BUILDER_PROCEDURE;
        v_required_datasets := rec.REQUIRED_DATASETS;
        v_all_required_available := TRUE;

        FOR i IN 0 TO ARRAY_SIZE(:v_required_datasets) - 1 DO
            v_dataset_check := GET(:v_required_datasets, i)::VARCHAR;
            v_ds_count := 0;

            SELECT COUNT(*) INTO :v_ds_count
            FROM CONFIG.PIPELINE_CAPABILITIES
            WHERE DATASET_ID = :v_dataset_check AND IS_AVAILABLE = TRUE;

            IF (v_ds_count = 0) THEN
                v_all_required_available := FALSE;
            END IF;
        END FOR;

        IF (NOT v_all_required_available) THEN
            v_skipped := :v_skipped + 1;
            v_model_results := ARRAY_APPEND(:v_model_results,
                OBJECT_CONSTRUCT('model', :v_model_id, 'status', 'SKIPPED',
                    'reason', 'Required feature data not available'));

            INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
            SELECT :v_run_id, 'WARN', 'Skipping ' || :v_model_id || ': data not available.';
        ELSE
            INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
            SELECT :v_run_id, 'INFO', 'Running: ' || :v_model_id || ' via ' || :v_builder_proc;

            BEGIN
                v_call_sql := 'CALL ' || :v_builder_proc || '(''' || :v_run_id || ''')';
                EXECUTE IMMEDIATE :v_call_sql;

                SELECT RESULT INTO :v_result FROM PIPELINE.LAST_BUILDER_RESULT;

                IF (v_result:status::VARCHAR = 'SUCCESS') THEN
                    v_built := :v_built + 1;
                ELSE
                    v_failed := :v_failed + 1;
                END IF;
                v_model_results := ARRAY_APPEND(:v_model_results, :v_result);
            EXCEPTION WHEN OTHER THEN
                v_failed := :v_failed + 1;
                v_model_results := ARRAY_APPEND(:v_model_results,
                    OBJECT_CONSTRUCT('model', :v_model_id, 'status', 'FAILED', 'error', :SQLERRM));

                INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
                SELECT :v_run_id, 'ERROR', :v_model_id || ' failed: ' || :SQLERRM;
            END;
        END IF;
    END FOR;

    UPDATE PIPELINE.RUN_HISTORY SET
        STATUS = CASE
            WHEN :v_failed > 0 AND :v_built > 0 THEN 'PARTIAL'
            WHEN :v_failed > 0 AND :v_built = 0 THEN 'FAILED'
            ELSE 'SUCCESS'
        END,
        ENDED_AT = CURRENT_TIMESTAMP(),
        DURATION_SEC = TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()),
        FEATURES_BUILT = :v_built,
        FEATURES_SKIPPED = :v_skipped,
        FEATURES_FAILED = :v_failed,
        METADATA = OBJECT_CONSTRUCT('results', :v_model_results)
    WHERE RUN_ID = :v_run_id;

    INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
    SELECT :v_run_id, 'INFO', 'ML complete. Predicted: ' || :v_built || ' Skipped: ' || :v_skipped || ' Failed: ' || :v_failed;

    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'PIPELINE', 'ML_PIPELINE_COMPLETE', OBJECT_CONSTRUCT(
        'run_id', :v_run_id, 'predicted', :v_built, 'skipped', :v_skipped, 'failed', :v_failed,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()));

    RETURN OBJECT_CONSTRUCT(
        'status', CASE WHEN :v_failed > 0 AND :v_built > 0 THEN 'PARTIAL'
                       WHEN :v_failed > 0 AND :v_built = 0 THEN 'FAILED'
                       ELSE 'SUCCESS' END,
        'run_id', :v_run_id,
        'models_predicted', :v_built,
        'models_skipped', :v_skipped,
        'models_failed', :v_failed,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()),
        'results', :v_model_results);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_ML_PIPELINE() TO APPLICATION ROLE APP_ADMIN;




-- ╔══════════════════════════════════════════════════════════════════════════════╗
-- ║  MODULE: GOLD LAYER                                                        ║
-- ║  Sections 29–33: Business-ready marts for the dashboard                    ║
-- ║  Reads from ML → FEATURES → CORE (priority order, never re-executes ML)   ║
-- ║  Every table includes RUN_ID, MART_REFRESH_TS, PIPELINE_VERSION,           ║
-- ║  MODEL_VERSION for complete lineage.                                       ║
-- ╚══════════════════════════════════════════════════════════════════════════════╝


-- ============================================================================
-- 29. GOLD SCHEMA + GOLD_CATALOG
-- ============================================================================
CREATE SCHEMA IF NOT EXISTS GOLD;

GRANT USAGE ON SCHEMA GOLD TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON SCHEMA GOLD TO APPLICATION ROLE APP_USER;
GRANT USAGE ON SCHEMA GOLD TO APPLICATION ROLE APP_VIEWER;

CREATE OR REPLACE TABLE CONFIG.GOLD_CATALOG (
    MART_ID VARCHAR(50) PRIMARY KEY,
    MART_NAME VARCHAR(100) NOT NULL,
    OUTPUT_TABLE VARCHAR(200) NOT NULL,
    BUILDER_PROCEDURE VARCHAR(200) NOT NULL,
    SOURCE_CORE_TABLES ARRAY,
    SOURCE_FEATURE_TABLES ARRAY,
    SOURCE_ML_TABLES ARRAY,
    DASHBOARD_PAGE VARCHAR(100),
    VERSION INTEGER DEFAULT 1,
    EXECUTION_ORDER INTEGER DEFAULT 100,
    ENABLED BOOLEAN DEFAULT TRUE,
    DISABLED_REASON VARCHAR(500),
    CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);


-- ============================================================================
-- 30. SEED_GOLD_CATALOG
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.SEED_GOLD_CATALOG()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
BEGIN
    MERGE INTO CONFIG.GOLD_CATALOG tgt
    USING (
        SELECT 'SUPPLIER_RISK_SCORECARD' AS MID, 'Supplier Risk Scorecard' AS MN,
            'GOLD.SUPPLIER_RISK_SCORECARD' AS OT, 'CONFIG.BUILD_SUPPLIER_RISK_SCORECARD' AS BP,
            ARRAY_CONSTRUCT('CORE.SUPPLIER_RISK') AS SCT,
            ARRAY_CONSTRUCT('FEATURES.SUPPLIER_RISK_FEATURES') AS SFT,
            ARRAY_CONSTRUCT() AS SMT,
            'Supplier Risk' AS DP, 1 AS V, 10 AS EO, TRUE AS EN, NULL AS DR
        UNION ALL
        SELECT 'SHIPMENT_DELAY_PREDICTIONS', 'Shipment Delay Predictions',
            'GOLD.SHIPMENT_DELAY_PREDICTIONS', 'CONFIG.BUILD_SHIPMENT_DELAY_MART',
            ARRAY_CONSTRUCT('CORE.DISRUPTIONS'),
            ARRAY_CONSTRUCT('FEATURES.DELAY_DISRUPTION_FEATURES'),
            ARRAY_CONSTRUCT('ML.DELAY_PREDICTIONS'),
            'Logistics', 1, 20, TRUE, NULL
        UNION ALL
        SELECT 'DISRUPTION_DASHBOARD', 'Disruption Dashboard',
            'GOLD.DISRUPTION_DASHBOARD', 'CONFIG.BUILD_DISRUPTION_DASHBOARD',
            ARRAY_CONSTRUCT('CORE.DISRUPTIONS'),
            ARRAY_CONSTRUCT('FEATURES.DELAY_DISRUPTION_FEATURES', 'FEATURES.SUPPLIER_RISK_FEATURES'),
            ARRAY_CONSTRUCT('ML.DELAY_PREDICTIONS', 'ML.STOCKOUT_PREDICTIONS'),
            'Control Tower', 1, 30, TRUE, NULL
        UNION ALL
        SELECT 'KPI_OPS_SUMMARY', 'KPI Operations Summary',
            'GOLD.KPI_OPS_SUMMARY', 'CONFIG.BUILD_KPI_OPS_SUMMARY',
            ARRAY_CONSTRUCT('CORE.KPI_SUMMARY'),
            ARRAY_CONSTRUCT(),
            ARRAY_CONSTRUCT(),
            'KPI Analytics', 1, 40, TRUE, NULL
        UNION ALL
        SELECT 'AI_RECOMMENDATIONS_MART', 'AI Recommendations',
            'GOLD.AI_RECOMMENDATIONS_MART', 'CONFIG.BUILD_AI_RECOMMENDATIONS_MART',
            ARRAY_CONSTRUCT('CORE.AI_RECOMMENDATIONS'),
            ARRAY_CONSTRUCT('FEATURES.SUPPLIER_RISK_FEATURES'),
            ARRAY_CONSTRUCT(),
            'AI Recommendations', 1, 50, TRUE, NULL
        UNION ALL
        SELECT 'MES_ANOMALY_ALERTS', 'MES Anomaly Alerts',
            'GOLD.MES_ANOMALY_ALERTS', 'CONFIG.BUILD_MES_ANOMALY_ALERTS',
            ARRAY_CONSTRUCT('CORE.MES_MACHINE_SIGNALS'),
            ARRAY_CONSTRUCT(),
            ARRAY_CONSTRUCT(),
            'Operations', 1, 60, FALSE,
            'Required dataset (MES_MACHINE_SIGNALS) not available in consumer onboarding.'
    ) src
    ON tgt.MART_ID = src.MID
    WHEN MATCHED THEN UPDATE SET
        MART_NAME = src.MN, OUTPUT_TABLE = src.OT, BUILDER_PROCEDURE = src.BP,
        SOURCE_CORE_TABLES = src.SCT, SOURCE_FEATURE_TABLES = src.SFT,
        SOURCE_ML_TABLES = src.SMT, DASHBOARD_PAGE = src.DP,
        VERSION = src.V, EXECUTION_ORDER = src.EO, ENABLED = src.EN,
        DISABLED_REASON = src.DR, UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (
        MART_ID, MART_NAME, OUTPUT_TABLE, BUILDER_PROCEDURE,
        SOURCE_CORE_TABLES, SOURCE_FEATURE_TABLES, SOURCE_ML_TABLES,
        DASHBOARD_PAGE, VERSION, EXECUTION_ORDER, ENABLED, DISABLED_REASON)
    VALUES (src.MID, src.MN, src.OT, src.BP, src.SCT, src.SFT, src.SMT,
        src.DP, src.V, src.EO, src.EN, src.DR);

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'marts_registered', 6);
END;
$$;


-- ============================================================================
-- 31a. BUILD_SUPPLIER_RISK_SCORECARD
-- ============================================================================
-- Adapted from provider Gold.sql MART 2.
-- Simplifications:
--   - No ALTERNATE_SUPPLIER (column not in consumer data)
--   - No ACTIVE_PO_COUNT (no PURCHASE_ORDERS data)
--   - No ACTIVE_DISRUPTION_COUNT (no DISRUPTION_EVENTS data)
--   - RISK_RANK preserved from original
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.BUILD_SUPPLIER_RISK_SCORECARD(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_warning VARCHAR DEFAULT NULL;
BEGIN
    CREATE OR REPLACE TABLE GOLD.SUPPLIER_RISK_SCORECARD AS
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
        srf.DEFECT_RATE_PPM,
        srf.DISRUPTION_HISTORY_COUNT,
        srf.ANNUAL_SPEND_USD,
        srf.IS_ACTIVE,
        -- Defaults for unavailable provider data
        NULL AS ALT_SUPPLIER_NAME,
        NULL AS ALT_SUPPLIER_COUNTRY,
        NULL AS ALT_RISK_SCORE,
        NULL AS ALT_LEAD_TIME_DAYS,
        NULL AS ALT_ON_TIME_DELIVERY_PCT,
        0 AS ACTIVE_PO_COUNT,
        srf.DISRUPTION_HISTORY_COUNT AS ACTIVE_DISRUPTION_COUNT,
        -- Risk rank (1 = highest risk) — preserved from original
        RANK() OVER (ORDER BY srf.COMPOSITE_RISK_SCORE DESC) AS RISK_RANK,
        -- Lineage
        :p_run_id AS RUN_ID,
        CURRENT_TIMESTAMP() AS MART_REFRESH_TS,
        '1.0' AS PIPELINE_VERSION,
        NULL AS MODEL_VERSION
    FROM FEATURES.SUPPLIER_RISK_FEATURES srf
    ORDER BY srf.COMPOSITE_RISK_SCORE DESC;

    SELECT COUNT(*) INTO :v_rows_out FROM GOLD.SUPPLIER_RISK_SCORECARD;

    GRANT SELECT ON TABLE GOLD.SUPPLIER_RISK_SCORECARD TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE GOLD.SUPPLIER_RISK_SCORECARD TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE GOLD.SUPPLIER_RISK_SCORECARD TO APPLICATION ROLE APP_VIEWER;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC, WARNING)
    SELECT :p_run_id, 1, 'BUILD_SUPPLIER_RISK_SCORECARD', 'SUPPLIERS', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :v_warning;

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'SUPPLIER_RISK_SCORECARD', 'rows_out', :v_rows_out),
        UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'SUPPLIER_RISK_SCORECARD', 'rows_out', :v_rows_out);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 1, 'BUILD_SUPPLIER_RISK_SCORECARD', 'SUPPLIERS', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'SUPPLIER_RISK_SCORECARD', 'error', :SQLERRM), UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'SUPPLIER_RISK_SCORECARD', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.BUILD_SUPPLIER_RISK_SCORECARD(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 31b. BUILD_SHIPMENT_DELAY_MART
-- ============================================================================
-- Adapted from provider Gold.sql MART 5.
-- Key change: reads from ML.DELAY_PREDICTIONS (pre-computed) instead of
-- calling MODEL!PREDICT inline. Gold never executes models.
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.BUILD_SHIPMENT_DELAY_MART(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_model_version VARCHAR DEFAULT NULL;
BEGIN
    -- Get model version from prediction metadata
    BEGIN
        SELECT MAX(ENGINE_VERSION) INTO :v_model_version FROM ML.DELAY_PREDICTIONS;
    EXCEPTION WHEN OTHER THEN
        v_model_version := 'UNKNOWN';
    END;

    CREATE OR REPLACE TABLE GOLD.SHIPMENT_DELAY_PREDICTIONS AS
    SELECT
        ddf.SHIPMENT_ID,
        ddf.PO_ID,
        ddf.CARRIER,
        ddf.TRANSPORT_MODE,
        ddf.SHIPMENT_STATUS,
        ddf.DELAY_DAYS,
        ddf.ORIGIN_PORT,
        ddf.DESTINATION_PORT,
        ddf.FREIGHT_COST_USD,
        ddf.CARRIER_AVG_DELAY,
        ddf.ROUTE_AVG_DELAY,
        ddf.DELAY_Z_SCORE,
        -- ML predictions (from pre-computed table, NOT model re-execution)
        mlp.DELAY_PREDICTION AS ML_DELAY_PREDICTED,
        mlp.DELAY_PROB_SCORE AS ML_DELAY_PROBABILITY,
        mlp.ENGINE_TYPE AS ML_ENGINE_TYPE,
        mlp.FALLBACK_USED AS ML_FALLBACK_USED,
        -- Lineage
        :p_run_id AS RUN_ID,
        CURRENT_TIMESTAMP() AS MART_REFRESH_TS,
        '1.0' AS PIPELINE_VERSION,
        :v_model_version AS MODEL_VERSION
    FROM FEATURES.DELAY_DISRUPTION_FEATURES ddf
    LEFT JOIN ML.DELAY_PREDICTIONS mlp ON mlp.SHIPMENT_ID = ddf.SHIPMENT_ID
    ORDER BY mlp.DELAY_PROB_SCORE DESC NULLS LAST;

    SELECT COUNT(*) INTO :v_rows_out FROM GOLD.SHIPMENT_DELAY_PREDICTIONS;

    GRANT SELECT ON TABLE GOLD.SHIPMENT_DELAY_PREDICTIONS TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE GOLD.SHIPMENT_DELAY_PREDICTIONS TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE GOLD.SHIPMENT_DELAY_PREDICTIONS TO APPLICATION ROLE APP_VIEWER;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC)
    SELECT :p_run_id, 2, 'BUILD_SHIPMENT_DELAY_PREDICTIONS', 'SHIPMENTS', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP());

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'SHIPMENT_DELAY_PREDICTIONS', 'rows_out', :v_rows_out),
        UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'SHIPMENT_DELAY_PREDICTIONS', 'rows_out', :v_rows_out);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 2, 'BUILD_SHIPMENT_DELAY_PREDICTIONS', 'SHIPMENTS', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'SHIPMENT_DELAY_PREDICTIONS', 'error', :SQLERRM), UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'SHIPMENT_DELAY_PREDICTIONS', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.BUILD_SHIPMENT_DELAY_MART(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 31c. BUILD_DISRUPTION_DASHBOARD
-- ============================================================================
-- Adapted from provider Gold.sql MART 1.
-- Key changes:
--   - No DISRUPTION_EVENTS table (consumer doesn't have it)
--   - Uses DISRUPTION_FLAG from shipments as proxy for disruption events
--   - Enriched with ML stockout predictions
--   - No MATERIAL_MASTER (defaults for material columns)
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.BUILD_DISRUPTION_DASHBOARD(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_model_version VARCHAR DEFAULT NULL;
BEGIN
    BEGIN
        SELECT MAX(ENGINE_VERSION) INTO :v_model_version FROM ML.STOCKOUT_PREDICTIONS;
    EXCEPTION WHEN OTHER THEN
        v_model_version := 'UNKNOWN';
    END;

    -- Disruption dashboard: shipments flagged as disrupted + ML enrichment
    -- NOTE: Supplier columns are NULL because CORE.DISRUPTIONS has no SUPPLIER_ID
    -- and no PO -> Supplier mapping table exists in the consumer app.
    -- This limitation is documented. Supplier info will populate when a mapping is available.
    CREATE OR REPLACE TABLE GOLD.DISRUPTION_DASHBOARD AS
    SELECT
        ddf.SHIPMENT_ID AS DISRUPTION_ID,
        'SHIPMENT_DELAY' AS DISRUPTION_TYPE,
        CASE
            WHEN ddf.DELAY_DAYS > 14 THEN 'CRITICAL'
            WHEN ddf.DELAY_DAYS > 7 THEN 'HIGH'
            WHEN ddf.DELAY_DAYS > 2 THEN 'MEDIUM'
            ELSE 'LOW'
        END AS SEVERITY,
        ddf.SHIPMENT_STATUS AS STATUS,
        ddf.DELAY_DAYS AS ESTIMATED_DELAY_DAYS,
        ddf.FREIGHT_COST_USD AS FINANCIAL_IMPACT_USD,
        -- Supplier columns: NULL (no deterministic PO -> Supplier mapping available)
        NULL AS SUPPLIER_NAME,
        NULL AS SUPPLIER_COUNTRY,
        NULL AS SUPPLIER_RISK_SCORE,
        NULL AS LATE_DELIVERY_RATE,
        -- ML predictions (from pre-computed table, never re-executes model)
        mlp.DELAY_PREDICTION AS ML_DELAY_PREDICTED,
        mlp.DELAY_PROB_SCORE AS ML_DELAY_PROBABILITY,
        -- RAG status (preserved from provider logic)
        CASE
            WHEN ddf.DELAY_DAYS >= 14 OR mlp.DELAY_PROB_SCORE >= 0.8 THEN 'RED'
            WHEN ddf.DELAY_DAYS >= 7 OR mlp.DELAY_PROB_SCORE >= 0.5 THEN 'AMBER'
            ELSE 'GREEN'
        END AS RAG_STATUS,
        -- Summary
        CONCAT(
            'Shipment ', ddf.SHIPMENT_ID, ' via ', ddf.CARRIER,
            ' (', ddf.ORIGIN_PORT, ' → ', ddf.DESTINATION_PORT, ')',
            ' delayed ', ddf.DELAY_DAYS, ' days.',
            ' ML delay probability: ', ROUND(COALESCE(mlp.DELAY_PROB_SCORE, 0) * 100, 1), '%.',
            ' Carrier avg delay: ', ROUND(ddf.CARRIER_AVG_DELAY, 1), ' days.'
        ) AS CORTEX_SUMMARY,
        -- Additional columns for dashboard
        ddf.CARRIER,
        ddf.ORIGIN_PORT,
        ddf.DESTINATION_PORT,
        ddf.TRANSPORT_MODE,
        ddf.PO_ID,
        -- Lineage
        :p_run_id AS RUN_ID,
        CURRENT_TIMESTAMP() AS MART_REFRESH_TS,
        '1.0' AS PIPELINE_VERSION,
        :v_model_version AS MODEL_VERSION
    FROM FEATURES.DELAY_DISRUPTION_FEATURES ddf
    LEFT JOIN ML.DELAY_PREDICTIONS mlp ON mlp.SHIPMENT_ID = ddf.SHIPMENT_ID
    WHERE ddf.DISRUPTION_FLAG = TRUE OR ddf.DELAY_DAYS > 2
    ORDER BY ddf.DELAY_DAYS DESC;

    SELECT COUNT(*) INTO :v_rows_out FROM GOLD.DISRUPTION_DASHBOARD;

    GRANT SELECT ON TABLE GOLD.DISRUPTION_DASHBOARD TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE GOLD.DISRUPTION_DASHBOARD TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE GOLD.DISRUPTION_DASHBOARD TO APPLICATION ROLE APP_VIEWER;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC)
    SELECT :p_run_id, 3, 'BUILD_DISRUPTION_DASHBOARD', 'SHIPMENTS', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP());

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'DISRUPTION_DASHBOARD', 'rows_out', :v_rows_out),
        UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'DISRUPTION_DASHBOARD', 'rows_out', :v_rows_out);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, DATASET_ID, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 3, 'BUILD_DISRUPTION_DASHBOARD', 'SHIPMENTS', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'DISRUPTION_DASHBOARD', 'error', :SQLERRM), UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'DISRUPTION_DASHBOARD', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.BUILD_DISRUPTION_DASHBOARD(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 31d. BUILD_KPI_OPS_SUMMARY (conditional — only if KPI data exists)
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.BUILD_KPI_OPS_SUMMARY(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_count INTEGER DEFAULT 0;
BEGIN
    -- Check if KPI data exists
    BEGIN
        SELECT COUNT(*) INTO :v_count FROM CORE.KPI_SUMMARY;
    EXCEPTION WHEN OTHER THEN
        v_count := 0;
    END;

    IF (v_count = 0) THEN
        UPDATE PIPELINE.LAST_BUILDER_RESULT SET
            RESULT = OBJECT_CONSTRUCT('status', 'SKIPPED', 'mart', 'KPI_OPS_SUMMARY', 'reason', 'No KPI data available'),
            UPDATED_AT = CURRENT_TIMESTAMP();
        RETURN OBJECT_CONSTRUCT('status', 'SKIPPED', 'mart', 'KPI_OPS_SUMMARY', 'reason', 'No KPI data available');
    END IF;

    -- Preserved from provider Gold.sql MART 4
    CREATE OR REPLACE TABLE GOLD.KPI_OPS_SUMMARY AS
    SELECT
        KPI_ID, KPI_NAME, KPI_CATEGORY, PERIOD_DATE, PERIOD_TYPE, PLANT_CODE,
        AIRCRAFT_TYPE, ACTUAL_VALUE, TARGET_VALUE, VARIANCE_PCT, TREND,
        RAG_STATUS, BENCHMARK_VALUE, YOY_CHANGE_PCT,
        CORTEX_KPI_ALERT_TEXT, SUPPLIER_NAME,
        :p_run_id AS RUN_ID,
        CURRENT_TIMESTAMP() AS MART_REFRESH_TS,
        '1.0' AS PIPELINE_VERSION,
        NULL AS MODEL_VERSION
    FROM CORE.KPI_SUMMARY
    ORDER BY RAG_STATUS DESC, PERIOD_DATE DESC;

    SELECT COUNT(*) INTO :v_rows_out FROM GOLD.KPI_OPS_SUMMARY;

    GRANT SELECT ON TABLE GOLD.KPI_OPS_SUMMARY TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE GOLD.KPI_OPS_SUMMARY TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE GOLD.KPI_OPS_SUMMARY TO APPLICATION ROLE APP_VIEWER;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC)
    SELECT :p_run_id, 4, 'BUILD_KPI_OPS_SUMMARY', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP());

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'KPI_OPS_SUMMARY', 'rows_out', :v_rows_out),
        UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'KPI_OPS_SUMMARY', 'rows_out', :v_rows_out);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 4, 'BUILD_KPI_OPS_SUMMARY', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'KPI_OPS_SUMMARY', 'error', :SQLERRM), UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'KPI_OPS_SUMMARY', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.BUILD_KPI_OPS_SUMMARY(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 31e. BUILD_AI_RECOMMENDATIONS_MART (conditional)
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.BUILD_AI_RECOMMENDATIONS_MART(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_step_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_rows_out INTEGER DEFAULT 0;
    v_count INTEGER DEFAULT 0;
BEGIN
    BEGIN
        SELECT COUNT(*) INTO :v_count FROM CORE.AI_RECOMMENDATIONS;
    EXCEPTION WHEN OTHER THEN
        v_count := 0;
    END;

    IF (v_count = 0) THEN
        UPDATE PIPELINE.LAST_BUILDER_RESULT SET
            RESULT = OBJECT_CONSTRUCT('status', 'SKIPPED', 'mart', 'AI_RECOMMENDATIONS_MART', 'reason', 'No AI recommendations data'),
            UPDATED_AT = CURRENT_TIMESTAMP();
        RETURN OBJECT_CONSTRUCT('status', 'SKIPPED', 'mart', 'AI_RECOMMENDATIONS_MART', 'reason', 'No AI recommendations data');
    END IF;

    -- Preserved from provider Gold.sql MART 3
    CREATE OR REPLACE TABLE GOLD.AI_RECOMMENDATIONS_MART AS
    SELECT
        RECOMMENDATION_ID, DISRUPTION_ID, RECOMMENDATION_TYPE, PRIORITY, STATUS,
        CONFIDENCE_SCORE, ESTIMATED_SAVINGS_USD, ESTIMATED_DELAY_REDUCTION_DAYS,
        ESTIMATED_COST_PREMIUM_USD, NET_BENEFIT_USD, REASONING_SUMMARY,
        REROUTE_RECOMMENDATION, AI_MODEL, ACTION_PRIORITY,
        CURRENT_SUPPLIER_NAME, RECOMMENDED_SUPPLIER_NAME, RECOMMENDED_SUPPLIER_RISK,
        DISRUPTION_TYPE, SEVERITY,
        ACTION_TYPE, ACTION_STATUS, SAP_DOCUMENT_NO, DELAY_SAVED_DAYS, VALUE_IMPACTED_USD,
        CREATED_TS, IS_EXPIRED, HUMAN_APPROVED, APPROVED_BY,
        :p_run_id AS RUN_ID,
        CURRENT_TIMESTAMP() AS MART_REFRESH_TS,
        '1.0' AS PIPELINE_VERSION,
        NULL AS MODEL_VERSION
    FROM CORE.AI_RECOMMENDATIONS
    ORDER BY ACTION_PRIORITY ASC, CONFIDENCE_SCORE DESC;

    SELECT COUNT(*) INTO :v_rows_out FROM GOLD.AI_RECOMMENDATIONS_MART;

    GRANT SELECT ON TABLE GOLD.AI_RECOMMENDATIONS_MART TO APPLICATION ROLE APP_ADMIN;
    GRANT SELECT ON TABLE GOLD.AI_RECOMMENDATIONS_MART TO APPLICATION ROLE APP_USER;
    GRANT SELECT ON TABLE GOLD.AI_RECOMMENDATIONS_MART TO APPLICATION ROLE APP_VIEWER;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC)
    SELECT :p_run_id, 5, 'BUILD_AI_RECOMMENDATIONS_MART', 'SUCCESS',
        :v_rows_out, :v_rows_out, :v_step_start, CURRENT_TIMESTAMP(),
        TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP());

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'AI_RECOMMENDATIONS_MART', 'rows_out', :v_rows_out),
        UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'mart', 'AI_RECOMMENDATIONS_MART', 'rows_out', :v_rows_out);

EXCEPTION WHEN OTHER THEN
    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, STATUS, STARTED_AT, ENDED_AT, DURATION_SEC, ERROR_MESSAGE)
    SELECT :p_run_id, 5, 'BUILD_AI_RECOMMENDATIONS_MART', 'FAILED',
        :v_step_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_step_start, CURRENT_TIMESTAMP()), :SQLERRM;
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'AI_RECOMMENDATIONS_MART', 'error', :SQLERRM), UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'mart', 'AI_RECOMMENDATIONS_MART', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.BUILD_AI_RECOMMENDATIONS_MART(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 32. RUN_GOLD_PIPELINE — metadata-driven orchestrator
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_GOLD_PIPELINE()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_run_id VARCHAR DEFAULT UUID_STRING();
    v_pipeline_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_result VARIANT;
    v_mart_results ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_built INTEGER DEFAULT 0;
    v_skipped INTEGER DEFAULT 0;
    v_failed INTEGER DEFAULT 0;
    v_mart_id VARCHAR;
    v_builder_proc VARCHAR;
    v_call_sql VARCHAR;
    c_marts CURSOR FOR
        SELECT MART_ID, BUILDER_PROCEDURE
        FROM CONFIG.GOLD_CATALOG
        WHERE ENABLED = TRUE
        ORDER BY EXECUTION_ORDER;
BEGIN
    INSERT INTO PIPELINE.RUN_HISTORY (RUN_ID, PIPELINE_NAME, STATUS, STARTED_AT)
    SELECT :v_run_id, 'GOLD_PIPELINE', 'RUNNING', :v_pipeline_start;

    INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
    SELECT :v_run_id, 'INFO', 'Gold pipeline started. Run ID: ' || :v_run_id;

    FOR rec IN c_marts DO
        v_mart_id := rec.MART_ID;
        v_builder_proc := rec.BUILDER_PROCEDURE;

        INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
        SELECT :v_run_id, 'INFO', 'Building mart: ' || :v_mart_id || ' via ' || :v_builder_proc;

        BEGIN
            v_call_sql := 'CALL ' || :v_builder_proc || '(''' || :v_run_id || ''')';
            EXECUTE IMMEDIATE :v_call_sql;

            SELECT RESULT INTO :v_result FROM PIPELINE.LAST_BUILDER_RESULT;

            IF (v_result:status::VARCHAR = 'SUCCESS') THEN
                v_built := :v_built + 1;
            ELSEIF (v_result:status::VARCHAR = 'SKIPPED') THEN
                v_skipped := :v_skipped + 1;
            ELSE
                v_failed := :v_failed + 1;
            END IF;
            v_mart_results := ARRAY_APPEND(:v_mart_results, :v_result);
        EXCEPTION WHEN OTHER THEN
            v_failed := :v_failed + 1;
            v_mart_results := ARRAY_APPEND(:v_mart_results,
                OBJECT_CONSTRUCT('mart', :v_mart_id, 'status', 'FAILED', 'error', :SQLERRM));

            INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
            SELECT :v_run_id, 'ERROR', :v_mart_id || ' failed: ' || :SQLERRM;
        END;
    END FOR;

    UPDATE PIPELINE.RUN_HISTORY SET
        STATUS = CASE
            WHEN :v_failed > 0 AND :v_built > 0 THEN 'PARTIAL'
            WHEN :v_failed > 0 AND :v_built = 0 THEN 'FAILED'
            ELSE 'SUCCESS'
        END,
        ENDED_AT = CURRENT_TIMESTAMP(),
        DURATION_SEC = TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()),
        FEATURES_BUILT = :v_built,
        FEATURES_SKIPPED = :v_skipped,
        FEATURES_FAILED = :v_failed,
        METADATA = OBJECT_CONSTRUCT('results', :v_mart_results)
    WHERE RUN_ID = :v_run_id;

    INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
    SELECT :v_run_id, 'INFO', 'Gold complete. Built: ' || :v_built || ' Skipped: ' || :v_skipped || ' Failed: ' || :v_failed;

    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'PIPELINE', 'GOLD_PIPELINE_COMPLETE', OBJECT_CONSTRUCT(
        'run_id', :v_run_id, 'built', :v_built, 'skipped', :v_skipped, 'failed', :v_failed,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()));

    RETURN OBJECT_CONSTRUCT(
        'status', CASE WHEN :v_failed > 0 AND :v_built > 0 THEN 'PARTIAL'
                       WHEN :v_failed > 0 AND :v_built = 0 THEN 'FAILED'
                       ELSE 'SUCCESS' END,
        'run_id', :v_run_id,
        'marts_built', :v_built,
        'marts_skipped', :v_skipped,
        'marts_failed', :v_failed,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()),
        'results', :v_mart_results);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_GOLD_PIPELINE() TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================


-- ╔══════════════════════════════════════════════════════════════════════════════╗
-- ║  MODULE: AI AGENTS                                                         ║
-- ║  Sections 33–37: Agent catalog, RECOMMENDATIONS, ACTIONS, builders         ║
-- ║  Agents read GOLD exclusively. No provider/BRONZE/SHARED_DATA dependencies.║
-- ║  Metadata-driven orchestration. Reuses PIPELINE logging.                   ║
-- ╚══════════════════════════════════════════════════════════════════════════════╝


-- ============================================================================
-- 33. AGENTS SCHEMA + TABLES
-- ============================================================================
CREATE SCHEMA IF NOT EXISTS AGENTS;

GRANT USAGE ON SCHEMA AGENTS TO APPLICATION ROLE APP_ADMIN;
GRANT USAGE ON SCHEMA AGENTS TO APPLICATION ROLE APP_USER;
GRANT USAGE ON SCHEMA AGENTS TO APPLICATION ROLE APP_VIEWER;

-- Recommendations: AI-generated supply chain actions
CREATE OR REPLACE TABLE AGENTS.RECOMMENDATIONS (
    RECOMMENDATION_ID VARCHAR(100) NOT NULL,
    SOURCE_AGENT VARCHAR(50) NOT NULL,
    SOURCE_GOLD_TABLE VARCHAR(200),
    SOURCE_GOLD_RECORD_ID VARCHAR(200),
    RECOMMENDATION_TYPE VARCHAR(50) NOT NULL,
    PRIORITY VARCHAR(20) NOT NULL,
    STATUS VARCHAR(30) DEFAULT 'DETECTED',
    MODEL_CONFIDENCE FLOAT,
    AI_CONFIDENCE FLOAT,
    SUMMARY VARCHAR(500),
    BUSINESS_REASON VARCHAR(1000),
    SUPPORTED_BY VARCHAR(500),
    EXPECTED_IMPACT VARCHAR(500),
    WHY_RECOMMENDED VARCHAR(2000),
    ESTIMATED_SAVINGS_USD FLOAT,
    ESTIMATED_DELAY_REDUCTION_DAYS FLOAT,
    FINANCIAL_IMPACT_USD FLOAT,
    AFFECTED_SUPPLIER_ID VARCHAR(100),
    AFFECTED_SUPPLIER_NAME VARCHAR(200),
    AFFECTED_SHIPMENT_ID VARCHAR(100),
    AFFECTED_MATERIAL_ID VARCHAR(100),
    ACTION_TYPE VARCHAR(50),
    HUMAN_APPROVED BOOLEAN DEFAULT FALSE,
    APPROVED_BY VARCHAR(100),
    GENERATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    EXPIRES_AT TIMESTAMP_NTZ,
    RUN_ID VARCHAR(36),
    PIPELINE_VERSION VARCHAR(20) DEFAULT '1.0',
    MODEL_VERSION VARCHAR(20),
    FEATURE_VERSION VARCHAR(20) DEFAULT '1',
    AGENT_VERSION VARCHAR(20) DEFAULT '1'
);

-- Actions: executed autonomous actions
CREATE OR REPLACE TABLE AGENTS.ACTIONS (
    ACTION_ID VARCHAR(100) NOT NULL,
    RECOMMENDATION_ID VARCHAR(100) NOT NULL,
    ACTION_TYPE VARCHAR(50) NOT NULL,
    EXECUTION_STATUS VARCHAR(30) DEFAULT 'PENDING',
    EXECUTION_NOTES VARCHAR(2000),
    EXECUTED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    RUN_ID VARCHAR(36)
);

-- Agent Runs: per-agent execution history
CREATE OR REPLACE TABLE AGENTS.AGENT_RUNS (
    RUN_ID VARCHAR(36) NOT NULL,
    AGENT_ID VARCHAR(50) NOT NULL,
    AGENT_VERSION VARCHAR(20),
    STARTED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    ENDED_AT TIMESTAMP_NTZ,
    INPUT_ROWS INTEGER DEFAULT 0,
    OUTPUT_ROWS INTEGER DEFAULT 0,
    STATUS VARCHAR(20) DEFAULT 'RUNNING',
    ERROR_MESSAGE VARCHAR(4000),
    PIPELINE_RUN_ID VARCHAR(36)
);

GRANT SELECT ON ALL TABLES IN SCHEMA AGENTS TO APPLICATION ROLE APP_ADMIN;
GRANT SELECT ON ALL TABLES IN SCHEMA AGENTS TO APPLICATION ROLE APP_USER;
GRANT SELECT ON ALL TABLES IN SCHEMA AGENTS TO APPLICATION ROLE APP_VIEWER;


-- ============================================================================
-- 34. CONFIG.AGENT_CATALOG
-- ============================================================================
CREATE OR REPLACE TABLE CONFIG.AGENT_CATALOG (
    AGENT_ID VARCHAR(50) PRIMARY KEY,
    AGENT_NAME VARCHAR(100) NOT NULL,
    DESCRIPTION VARCHAR(1000),
    INPUT_TABLES ARRAY NOT NULL,
    OUTPUT_TABLE VARCHAR(200) NOT NULL,
    BUILDER_PROCEDURE VARCHAR(200) NOT NULL,
    EXECUTION_ORDER INTEGER DEFAULT 100,
    ENABLED BOOLEAN DEFAULT TRUE,
    VERSION INTEGER DEFAULT 1,
    EXECUTION_MODE VARCHAR(30) DEFAULT 'RULE_ENGINE',
    PROMPT_TEMPLATE VARCHAR(4000),
    REQUIRED_GOLD_TABLES ARRAY,
    DISABLED_REASON VARCHAR(500),
    CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    UPDATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);


-- ============================================================================
-- 35. SEED_AGENT_CATALOG
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.SEED_AGENT_CATALOG()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
BEGIN
    MERGE INTO CONFIG.AGENT_CATALOG tgt
    USING (
        SELECT 'DISRUPTION_DETECTION' AS AID, 'Disruption Detection Agent' AS AN,
            'Scans GOLD.DISRUPTION_DASHBOARD for RED/AMBER disruptions and creates initial recommendations.' AS D,
            ARRAY_CONSTRUCT('GOLD.DISRUPTION_DASHBOARD') AS IT,
            'AGENTS.RECOMMENDATIONS' AS OT,
            'CONFIG.RUN_DISRUPTION_DETECTION' AS BP,
            10 AS EO, TRUE AS EN, 1 AS V, 'RULE_ENGINE' AS EM, NULL AS PT,
            ARRAY_CONSTRUCT('GOLD.DISRUPTION_DASHBOARD') AS RGT, NULL AS DR
        UNION ALL
        SELECT 'DECISION_REASONING', 'Decision & Reasoning Agent',
            'Evaluates detected recommendations using supplier risk, inventory health, and delay predictions.',
            ARRAY_CONSTRUCT('AGENTS.RECOMMENDATIONS', 'GOLD.SUPPLIER_RISK_SCORECARD', 'GOLD.SHIPMENT_DELAY_PREDICTIONS', 'FEATURES.INVENTORY_HEALTH_FEATURES'),
            'AGENTS.RECOMMENDATIONS',
            'CONFIG.RUN_DECISION_REASONING',
            20, TRUE, 1, 'RULE_ENGINE', NULL,
            ARRAY_CONSTRUCT('GOLD.SUPPLIER_RISK_SCORECARD', 'GOLD.SHIPMENT_DELAY_PREDICTIONS'), NULL
        UNION ALL
        SELECT 'AUTONOMOUS_ACTION', 'Autonomous Action Agent',
            'Executes approved recommendations by creating action records.',
            ARRAY_CONSTRUCT('AGENTS.RECOMMENDATIONS'),
            'AGENTS.ACTIONS',
            'CONFIG.RUN_AUTONOMOUS_ACTION',
            30, TRUE, 1, 'RULE_ENGINE', NULL,
            ARRAY_CONSTRUCT(), NULL
        UNION ALL
        SELECT 'HUMAN_APPROVAL', 'Human Approval Brief Agent',
            'Generates executive approval summaries for pending recommendations.',
            ARRAY_CONSTRUCT('AGENTS.RECOMMENDATIONS', 'GOLD.SUPPLIER_RISK_SCORECARD'),
            'AGENTS.RECOMMENDATIONS',
            'CONFIG.RUN_HUMAN_APPROVAL',
            40, TRUE, 1, 'RULE_ENGINE', NULL,
            ARRAY_CONSTRUCT('GOLD.SUPPLIER_RISK_SCORECARD'), NULL
    ) src
    ON tgt.AGENT_ID = src.AID
    WHEN MATCHED THEN UPDATE SET
        AGENT_NAME = src.AN, DESCRIPTION = src.D, INPUT_TABLES = src.IT,
        OUTPUT_TABLE = src.OT, BUILDER_PROCEDURE = src.BP,
        EXECUTION_ORDER = src.EO, ENABLED = src.EN, VERSION = src.V,
        EXECUTION_MODE = src.EM, PROMPT_TEMPLATE = src.PT,
        REQUIRED_GOLD_TABLES = src.RGT, DISABLED_REASON = src.DR,
        UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (
        AGENT_ID, AGENT_NAME, DESCRIPTION, INPUT_TABLES, OUTPUT_TABLE,
        BUILDER_PROCEDURE, EXECUTION_ORDER, ENABLED, VERSION,
        EXECUTION_MODE, PROMPT_TEMPLATE, REQUIRED_GOLD_TABLES, DISABLED_REASON)
    VALUES (src.AID, src.AN, src.D, src.IT, src.OT, src.BP,
        src.EO, src.EN, src.V, src.EM, src.PT, src.RGT, src.DR);

    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'agents_registered', 4);
END;
$$;


-- ============================================================================
-- 36a. RUN_DISRUPTION_DETECTION — Agent 1
-- ============================================================================
-- Reads: GOLD.DISRUPTION_DASHBOARD (RAG_STATUS = RED or AMBER)
-- Writes: AGENTS.RECOMMENDATIONS (new detections)
-- Skips disruptions that already have active recommendations.
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_DISRUPTION_DETECTION(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_inserted INTEGER DEFAULT 0;
    v_input_rows INTEGER DEFAULT 0;
BEGIN
    SELECT COUNT(*) INTO :v_input_rows
    FROM GOLD.DISRUPTION_DASHBOARD WHERE RAG_STATUS IN ('RED', 'AMBER');

    INSERT INTO AGENTS.RECOMMENDATIONS (
        RECOMMENDATION_ID, SOURCE_AGENT, SOURCE_GOLD_TABLE, SOURCE_GOLD_RECORD_ID,
        RECOMMENDATION_TYPE, PRIORITY, STATUS,
        MODEL_CONFIDENCE, AI_CONFIDENCE,
        SUMMARY, BUSINESS_REASON, SUPPORTED_BY, EXPECTED_IMPACT, WHY_RECOMMENDED,
        ESTIMATED_SAVINGS_USD, ESTIMATED_DELAY_REDUCTION_DAYS, FINANCIAL_IMPACT_USD,
        AFFECTED_SHIPMENT_ID, ACTION_TYPE,
        GENERATED_AT, EXPIRES_AT, RUN_ID, MODEL_VERSION, AGENT_VERSION
    )
    SELECT
        'REC-' || SUBSTR(UUID_STRING(), 1, 8) || '-' || dd.DISRUPTION_ID,
        'DISRUPTION_DETECTION',
        'GOLD.DISRUPTION_DASHBOARD',
        dd.DISRUPTION_ID,
        CASE
            WHEN dd.ESTIMATED_DELAY_DAYS >= 14 THEN 'EXPEDITE'
            WHEN dd.ML_DELAY_PROBABILITY >= 0.8 THEN 'REROUTE'
            ELSE 'MONITOR'
        END,
        CASE WHEN dd.RAG_STATUS = 'RED' THEN 'CRITICAL' ELSE 'HIGH' END,
        'DETECTED',
        dd.ML_DELAY_PROBABILITY,
        CASE WHEN dd.RAG_STATUS = 'RED' THEN 0.9 ELSE 0.7 END,
        'Disruption detected: ' || dd.DISRUPTION_TYPE || ' severity ' || dd.SEVERITY || ' on shipment ' || dd.DISRUPTION_ID,
        'Shipment delayed ' || dd.ESTIMATED_DELAY_DAYS || ' days via ' || COALESCE(dd.CARRIER, 'unknown carrier') || '. ML predicts ' || ROUND(COALESCE(dd.ML_DELAY_PROBABILITY, 0) * 100, 0) || '% delay probability.',
        'GOLD.DISRUPTION_DASHBOARD (RAG=' || dd.RAG_STATUS || ', ML_PROB=' || ROUND(COALESCE(dd.ML_DELAY_PROBABILITY, 0), 3) || ')',
        'Estimated financial impact: $' || ROUND(COALESCE(dd.FINANCIAL_IMPACT_USD, 0), 0) || '. Potential savings from early action.',
        'REASON: ' || dd.SEVERITY || ' disruption on ' || dd.DISRUPTION_ID || '. ACTION: ' || CASE WHEN dd.ESTIMATED_DELAY_DAYS >= 14 THEN 'EXPEDITE' WHEN dd.ML_DELAY_PROBABILITY >= 0.8 THEN 'REROUTE' ELSE 'MONITOR' END || '. CONFIDENCE: ' || ROUND(COALESCE(dd.ML_DELAY_PROBABILITY, 0) * 100, 0) || '%. SOURCE: GOLD.DISRUPTION_DASHBOARD',
        COALESCE(dd.FINANCIAL_IMPACT_USD * 0.25, 0),
        LEAST(dd.ESTIMATED_DELAY_DAYS * 0.5, 7),
        dd.FINANCIAL_IMPACT_USD,
        dd.DISRUPTION_ID,
        CASE WHEN dd.ESTIMATED_DELAY_DAYS >= 14 THEN 'EXPEDITE' WHEN dd.ML_DELAY_PROBABILITY >= 0.8 THEN 'REROUTE' ELSE 'MONITOR' END,
        CURRENT_TIMESTAMP(),
        DATEADD(HOUR, 24, CURRENT_TIMESTAMP()),
        :p_run_id,
        dd.MODEL_VERSION,
        '1'
    FROM GOLD.DISRUPTION_DASHBOARD dd
    WHERE dd.RAG_STATUS IN ('RED', 'AMBER')
      AND NOT EXISTS (
          SELECT 1 FROM AGENTS.RECOMMENDATIONS r
          WHERE r.SOURCE_GOLD_RECORD_ID = dd.DISRUPTION_ID
            AND r.STATUS IN ('DETECTED', 'PENDING_APPROVAL', 'APPROVED')
      );

    v_inserted := SQLROWCOUNT;

    INSERT INTO AGENTS.AGENT_RUNS (RUN_ID, AGENT_ID, AGENT_VERSION, STARTED_AT, ENDED_AT, INPUT_ROWS, OUTPUT_ROWS, STATUS, PIPELINE_RUN_ID)
    SELECT :p_run_id, 'DISRUPTION_DETECTION', '1', :v_start, CURRENT_TIMESTAMP(), :v_input_rows, :v_inserted, 'SUCCESS', :p_run_id;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC)
    SELECT :p_run_id, 1, 'DISRUPTION_DETECTION', 'SUCCESS', :v_input_rows, :v_inserted, :v_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_start, CURRENT_TIMESTAMP());

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'agent', 'DISRUPTION_DETECTION', 'recommendations_created', :v_inserted, 'input_disruptions', :v_input_rows),
        UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'agent', 'DISRUPTION_DETECTION', 'recommendations_created', :v_inserted);

EXCEPTION WHEN OTHER THEN
    INSERT INTO AGENTS.AGENT_RUNS (RUN_ID, AGENT_ID, AGENT_VERSION, STARTED_AT, ENDED_AT, STATUS, ERROR_MESSAGE, PIPELINE_RUN_ID)
    SELECT :p_run_id, 'DISRUPTION_DETECTION', '1', :v_start, CURRENT_TIMESTAMP(), 'FAILED', :SQLERRM, :p_run_id;
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'agent', 'DISRUPTION_DETECTION', 'error', :SQLERRM), UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'agent', 'DISRUPTION_DETECTION', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_DISRUPTION_DETECTION(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 36b. RUN_DECISION_REASONING — Agent 2
-- ============================================================================
-- Reads: AGENTS.RECOMMENDATIONS (DETECTED), GOLD.SUPPLIER_RISK_SCORECARD,
--        GOLD.SHIPMENT_DELAY_PREDICTIONS, FEATURES.INVENTORY_HEALTH_FEATURES
-- Updates: AGENTS.RECOMMENDATIONS (status, reasoning, savings)
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_DECISION_REASONING(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_processed INTEGER DEFAULT 0;
BEGIN
    -- Update DETECTED recommendations with decision logic
    UPDATE AGENTS.RECOMMENDATIONS r
    SET
        STATUS = CASE
            WHEN r.ESTIMATED_DELAY_REDUCTION_DAYS >= 5 AND r.FINANCIAL_IMPACT_USD >= 1000 THEN 'PENDING_APPROVAL'
            WHEN r.AI_CONFIDENCE >= 0.8 THEN 'APPROVED'
            WHEN r.RECOMMENDATION_TYPE = 'MONITOR' THEN 'APPROVED'
            ELSE 'PENDING_APPROVAL'
        END,
        ACTION_TYPE = CASE
            WHEN r.ESTIMATED_DELAY_REDUCTION_DAYS >= 7 THEN 'EXPEDITE'
            WHEN r.MODEL_CONFIDENCE >= 0.9 AND r.FINANCIAL_IMPACT_USD >= 5000 THEN 'SWITCH_SUPPLIER'
            WHEN r.RECOMMENDATION_TYPE = 'MONITOR' THEN 'MONITOR'
            ELSE 'EXPEDITE'
        END,
        HUMAN_APPROVED = CASE
            WHEN r.AI_CONFIDENCE >= 0.8 AND r.RECOMMENDATION_TYPE = 'MONITOR' THEN TRUE
            ELSE FALSE
        END,
        APPROVED_BY = CASE
            WHEN r.AI_CONFIDENCE >= 0.8 AND r.RECOMMENDATION_TYPE = 'MONITOR' THEN 'AGENT:DECISION_REASONING'
            ELSE NULL
        END
    WHERE r.STATUS = 'DETECTED'
      AND r.RUN_ID = :p_run_id;

    v_processed := SQLROWCOUNT;

    INSERT INTO AGENTS.AGENT_RUNS (RUN_ID, AGENT_ID, AGENT_VERSION, STARTED_AT, ENDED_AT, INPUT_ROWS, OUTPUT_ROWS, STATUS, PIPELINE_RUN_ID)
    SELECT :p_run_id, 'DECISION_REASONING', '1', :v_start, CURRENT_TIMESTAMP(), :v_processed, :v_processed, 'SUCCESS', :p_run_id;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC)
    SELECT :p_run_id, 2, 'DECISION_REASONING', 'SUCCESS', :v_processed, :v_processed, :v_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_start, CURRENT_TIMESTAMP());

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'agent', 'DECISION_REASONING', 'processed', :v_processed),
        UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'agent', 'DECISION_REASONING', 'processed', :v_processed);

EXCEPTION WHEN OTHER THEN
    INSERT INTO AGENTS.AGENT_RUNS (RUN_ID, AGENT_ID, AGENT_VERSION, STARTED_AT, ENDED_AT, STATUS, ERROR_MESSAGE, PIPELINE_RUN_ID)
    SELECT :p_run_id, 'DECISION_REASONING', '1', :v_start, CURRENT_TIMESTAMP(), 'FAILED', :SQLERRM, :p_run_id;
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'agent', 'DECISION_REASONING', 'error', :SQLERRM), UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'agent', 'DECISION_REASONING', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_DECISION_REASONING(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 36c. RUN_AUTONOMOUS_ACTION — Agent 3
-- ============================================================================
-- Reads: AGENTS.RECOMMENDATIONS (APPROVED)
-- Writes: AGENTS.ACTIONS + updates recommendation STATUS → EXECUTED
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_AUTONOMOUS_ACTION(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_executed INTEGER DEFAULT 0;
BEGIN
    INSERT INTO AGENTS.ACTIONS (ACTION_ID, RECOMMENDATION_ID, ACTION_TYPE, EXECUTION_STATUS, EXECUTION_NOTES, EXECUTED_AT, RUN_ID)
    SELECT
        'ACT-' || SUBSTR(UUID_STRING(), 1, 8) || '-' || r.RECOMMENDATION_ID,
        r.RECOMMENDATION_ID,
        COALESCE(r.ACTION_TYPE, 'MONITOR'),
        'EXECUTED',
        'Auto-executed by AUTONOMOUS_ACTION agent. ' || COALESCE(r.SUMMARY, ''),
        CURRENT_TIMESTAMP(),
        :p_run_id
    FROM AGENTS.RECOMMENDATIONS r
    WHERE r.STATUS = 'APPROVED'
      AND r.HUMAN_APPROVED = TRUE
      AND NOT EXISTS (
          SELECT 1 FROM AGENTS.ACTIONS a WHERE a.RECOMMENDATION_ID = r.RECOMMENDATION_ID
      );

    v_executed := SQLROWCOUNT;

    -- Mark executed recommendations
    UPDATE AGENTS.RECOMMENDATIONS
    SET STATUS = 'EXECUTED'
    WHERE STATUS = 'APPROVED'
      AND HUMAN_APPROVED = TRUE
      AND EXISTS (SELECT 1 FROM AGENTS.ACTIONS a WHERE a.RECOMMENDATION_ID = AGENTS.RECOMMENDATIONS.RECOMMENDATION_ID);

    INSERT INTO AGENTS.AGENT_RUNS (RUN_ID, AGENT_ID, AGENT_VERSION, STARTED_AT, ENDED_AT, INPUT_ROWS, OUTPUT_ROWS, STATUS, PIPELINE_RUN_ID)
    SELECT :p_run_id, 'AUTONOMOUS_ACTION', '1', :v_start, CURRENT_TIMESTAMP(), :v_executed, :v_executed, 'SUCCESS', :p_run_id;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC)
    SELECT :p_run_id, 3, 'AUTONOMOUS_ACTION', 'SUCCESS', :v_executed, :v_executed, :v_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_start, CURRENT_TIMESTAMP());

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'agent', 'AUTONOMOUS_ACTION', 'actions_executed', :v_executed),
        UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'agent', 'AUTONOMOUS_ACTION', 'actions_executed', :v_executed);

EXCEPTION WHEN OTHER THEN
    INSERT INTO AGENTS.AGENT_RUNS (RUN_ID, AGENT_ID, AGENT_VERSION, STARTED_AT, ENDED_AT, STATUS, ERROR_MESSAGE, PIPELINE_RUN_ID)
    SELECT :p_run_id, 'AUTONOMOUS_ACTION', '1', :v_start, CURRENT_TIMESTAMP(), 'FAILED', :SQLERRM, :p_run_id;
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'agent', 'AUTONOMOUS_ACTION', 'error', :SQLERRM), UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'agent', 'AUTONOMOUS_ACTION', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_AUTONOMOUS_ACTION(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 36d. RUN_HUMAN_APPROVAL — Agent 4
-- ============================================================================
-- Reads: AGENTS.RECOMMENDATIONS (PENDING_APPROVAL), GOLD.SUPPLIER_RISK_SCORECARD
-- Updates: AGENTS.RECOMMENDATIONS.WHY_RECOMMENDED with executive brief
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_HUMAN_APPROVAL(p_run_id VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_updated INTEGER DEFAULT 0;
BEGIN
    -- Generate executive approval briefs for pending recommendations
    UPDATE AGENTS.RECOMMENDATIONS r
    SET
        SUMMARY = 'Approval needed: ' || COALESCE(r.ACTION_TYPE, 'action') || ' for shipment ' || COALESCE(r.AFFECTED_SHIPMENT_ID, 'N/A') || '. Est. savings: $' || ROUND(COALESCE(r.ESTIMATED_SAVINGS_USD, 0), 0),
        WHY_RECOMMENDED = 'SITUATION: ' || r.BUSINESS_REASON || ' RECOMMENDATION: ' || COALESCE(r.ACTION_TYPE, 'EXPEDITE') || '. BUSINESS_CASE: Save $' || ROUND(COALESCE(r.ESTIMATED_SAVINGS_USD, 0), 0) || ' and reduce delay by ' || ROUND(COALESCE(r.ESTIMATED_DELAY_REDUCTION_DAYS, 0), 1) || ' days. CONFIDENCE: ' || ROUND(COALESCE(r.AI_CONFIDENCE, 0) * 100, 0) || '%. REQUIRES: Human approval before execution.'
    WHERE r.STATUS = 'PENDING_APPROVAL'
      AND r.WHY_RECOMMENDED IS NULL OR LENGTH(r.WHY_RECOMMENDED) < 50;

    v_updated := SQLROWCOUNT;

    INSERT INTO AGENTS.AGENT_RUNS (RUN_ID, AGENT_ID, AGENT_VERSION, STARTED_AT, ENDED_AT, INPUT_ROWS, OUTPUT_ROWS, STATUS, PIPELINE_RUN_ID)
    SELECT :p_run_id, 'HUMAN_APPROVAL', '1', :v_start, CURRENT_TIMESTAMP(), :v_updated, :v_updated, 'SUCCESS', :p_run_id;

    INSERT INTO PIPELINE.RUN_STEPS (RUN_ID, STEP_ORDER, STEP_NAME, STATUS, ROWS_IN, ROWS_OUT, STARTED_AT, ENDED_AT, DURATION_SEC)
    SELECT :p_run_id, 4, 'HUMAN_APPROVAL', 'SUCCESS', :v_updated, :v_updated, :v_start, CURRENT_TIMESTAMP(), TIMESTAMPDIFF(SECOND, :v_start, CURRENT_TIMESTAMP());

    UPDATE PIPELINE.LAST_BUILDER_RESULT SET
        RESULT = OBJECT_CONSTRUCT('status', 'SUCCESS', 'agent', 'HUMAN_APPROVAL', 'briefs_generated', :v_updated),
        UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'SUCCESS', 'agent', 'HUMAN_APPROVAL', 'briefs_generated', :v_updated);

EXCEPTION WHEN OTHER THEN
    INSERT INTO AGENTS.AGENT_RUNS (RUN_ID, AGENT_ID, AGENT_VERSION, STARTED_AT, ENDED_AT, STATUS, ERROR_MESSAGE, PIPELINE_RUN_ID)
    SELECT :p_run_id, 'HUMAN_APPROVAL', '1', :v_start, CURRENT_TIMESTAMP(), 'FAILED', :SQLERRM, :p_run_id;
    UPDATE PIPELINE.LAST_BUILDER_RESULT SET RESULT = OBJECT_CONSTRUCT('status', 'FAILED', 'agent', 'HUMAN_APPROVAL', 'error', :SQLERRM), UPDATED_AT = CURRENT_TIMESTAMP();
    RETURN OBJECT_CONSTRUCT('status', 'FAILED', 'agent', 'HUMAN_APPROVAL', 'error', :SQLERRM);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_HUMAN_APPROVAL(VARCHAR) TO APPLICATION ROLE APP_ADMIN;


-- ============================================================================
-- 37. RUN_AGENT_PIPELINE — metadata-driven orchestrator
-- ============================================================================
CREATE OR REPLACE PROCEDURE CONFIG.RUN_AGENT_PIPELINE()
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    v_run_id VARCHAR DEFAULT UUID_STRING();
    v_pipeline_start TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_result VARIANT;
    v_agent_results ARRAY DEFAULT ARRAY_CONSTRUCT();
    v_built INTEGER DEFAULT 0;
    v_skipped INTEGER DEFAULT 0;
    v_failed INTEGER DEFAULT 0;
    v_agent_id VARCHAR;
    v_builder_proc VARCHAR;
    v_call_sql VARCHAR;
    c_agents CURSOR FOR
        SELECT AGENT_ID, BUILDER_PROCEDURE
        FROM CONFIG.AGENT_CATALOG
        WHERE ENABLED = TRUE
        ORDER BY EXECUTION_ORDER;
BEGIN
    INSERT INTO PIPELINE.RUN_HISTORY (RUN_ID, PIPELINE_NAME, STATUS, STARTED_AT)
    SELECT :v_run_id, 'AGENT_PIPELINE', 'RUNNING', :v_pipeline_start;

    INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
    SELECT :v_run_id, 'INFO', 'Agent pipeline started. Run ID: ' || :v_run_id;

    FOR rec IN c_agents DO
        v_agent_id := rec.AGENT_ID;
        v_builder_proc := rec.BUILDER_PROCEDURE;

        INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
        SELECT :v_run_id, 'INFO', 'Running agent: ' || :v_agent_id || ' via ' || :v_builder_proc;

        BEGIN
            v_call_sql := 'CALL ' || :v_builder_proc || '(''' || :v_run_id || ''')';
            EXECUTE IMMEDIATE :v_call_sql;

            SELECT RESULT INTO :v_result FROM PIPELINE.LAST_BUILDER_RESULT;

            IF (v_result:status::VARCHAR = 'SUCCESS') THEN
                v_built := :v_built + 1;
            ELSE
                v_failed := :v_failed + 1;
            END IF;
            v_agent_results := ARRAY_APPEND(:v_agent_results, :v_result);
        EXCEPTION WHEN OTHER THEN
            v_failed := :v_failed + 1;
            v_agent_results := ARRAY_APPEND(:v_agent_results,
                OBJECT_CONSTRUCT('agent', :v_agent_id, 'status', 'FAILED', 'error', :SQLERRM));

            INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
            SELECT :v_run_id, 'ERROR', :v_agent_id || ' failed: ' || :SQLERRM;
        END;
    END FOR;

    UPDATE PIPELINE.RUN_HISTORY SET
        STATUS = CASE
            WHEN :v_failed > 0 AND :v_built > 0 THEN 'PARTIAL'
            WHEN :v_failed > 0 AND :v_built = 0 THEN 'FAILED'
            ELSE 'SUCCESS'
        END,
        ENDED_AT = CURRENT_TIMESTAMP(),
        DURATION_SEC = TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()),
        FEATURES_BUILT = :v_built,
        FEATURES_SKIPPED = :v_skipped,
        FEATURES_FAILED = :v_failed,
        METADATA = OBJECT_CONSTRUCT('results', :v_agent_results)
    WHERE RUN_ID = :v_run_id;

    INSERT INTO PIPELINE.PIPELINE_LOG (RUN_ID, LOG_LEVEL, MESSAGE)
    SELECT :v_run_id, 'INFO', 'Agent pipeline complete. Run: ' || :v_built || ' Failed: ' || :v_failed;

    INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
    SELECT 'PIPELINE', 'AGENT_PIPELINE_COMPLETE', OBJECT_CONSTRUCT(
        'run_id', :v_run_id, 'agents_run', :v_built, 'failed', :v_failed,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()));

    RETURN OBJECT_CONSTRUCT(
        'status', CASE WHEN :v_failed > 0 AND :v_built > 0 THEN 'PARTIAL'
                       WHEN :v_failed > 0 AND :v_built = 0 THEN 'FAILED'
                       ELSE 'SUCCESS' END,
        'run_id', :v_run_id,
        'agents_run', :v_built,
        'agents_failed', :v_failed,
        'duration_sec', TIMESTAMPDIFF(SECOND, :v_pipeline_start, CURRENT_TIMESTAMP()),
        'results', :v_agent_results);
END;
$$;

GRANT USAGE ON PROCEDURE CONFIG.RUN_AGENT_PIPELINE() TO APPLICATION ROLE APP_ADMIN;


-- 38. STREAMLIT APP
-- ============================================================================
CREATE OR REPLACE STREAMLIT CORE.ASCEND_DASHBOARD
FROM '/streamlit'
MAIN_FILE = '/streamlit_app.py';

GRANT USAGE ON STREAMLIT CORE.ASCEND_DASHBOARD TO APPLICATION ROLE APP_VIEWER;
GRANT USAGE ON STREAMLIT CORE.ASCEND_DASHBOARD TO APPLICATION ROLE APP_USER;
GRANT USAGE ON STREAMLIT CORE.ASCEND_DASHBOARD TO APPLICATION ROLE APP_ADMIN;
