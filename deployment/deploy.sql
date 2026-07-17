-- ASCEND Native App — Provider-side deployment pipeline
-- Co-authored with CoCo
-- ============================================================================
-- Run these scripts in order from a provider account with ACCOUNTADMIN
-- to create the application package, upload code, register version, test, publish.
-- ============================================================================


-- ============================================================================
-- STEP 1: PROVIDER SETUP
-- ============================================================================
USE ROLE ACCOUNTADMIN;

CREATE DATABASE IF NOT EXISTS ASCEND_APP_DB
    COMMENT = 'Provider-side database for ASCEND Native App artifacts';

CREATE SCHEMA IF NOT EXISTS ASCEND_APP_DB.STAGES;

CREATE STAGE IF NOT EXISTS ASCEND_APP_DB.STAGES.APP_SRC_STAGE
    DIRECTORY = (ENABLE = TRUE)
    COMMENT = 'Code stage for ASCEND application package';


-- ============================================================================
-- STEP 2: UPLOAD ALL FILES TO STAGE
-- Run from SnowSQL CLI in the ASCEND_NATIVE_APP_STRICT directory
-- ============================================================================

-- Core app files (required by manifest)
PUT file://app/manifest.yml @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;
PUT file://app/setup.sql @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;
PUT file://app/README.md @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;

-- Streamlit (verbatim copy of original)
PUT file://streamlit/streamlit_app.py @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/streamlit/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;

-- Source reference files (for documentation / consumer execution outside app)
PUT file://src/Bronze_layer.sql @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/src/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;
PUT file://src/Silver.sql @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/src/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;
PUT file://src/Feature_Engineering.sql @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/src/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;
PUT file://src/Gold.sql @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/src/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;
PUT file://src/Agent.sql @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/src/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;
PUT file://src/Ascend_model.ipynb @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/src/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;
PUT file://src/setup.sql @ASCEND_APP_DB.STAGES.APP_SRC_STAGE/src/ OVERWRITE=TRUE AUTO_COMPRESS=FALSE;

-- Verify
LIST @ASCEND_APP_DB.STAGES.APP_SRC_STAGE;


-- ============================================================================
-- STEP 3: CREATE APPLICATION PACKAGE
-- ============================================================================
USE ROLE ACCOUNTADMIN;

CREATE APPLICATION PACKAGE IF NOT EXISTS ASCEND_APP_PKG
    COMMENT = 'ASCEND - Autonomous Supply Chain Engine for Networked Decisions'
    DISTRIBUTION = EXTERNAL;

GRANT USAGE ON DATABASE ASCEND_APP_DB TO APPLICATION PACKAGE ASCEND_APP_PKG;
GRANT USAGE ON SCHEMA ASCEND_APP_DB.STAGES TO APPLICATION PACKAGE ASCEND_APP_PKG;
GRANT READ ON STAGE ASCEND_APP_DB.STAGES.APP_SRC_STAGE TO APPLICATION PACKAGE ASCEND_APP_PKG;


-- ============================================================================
-- STEP 4: REGISTER VERSION
-- ============================================================================

-- First version
ALTER APPLICATION PACKAGE ASCEND_APP_PKG
    ADD VERSION V1_0
    USING '@ASCEND_APP_DB.STAGES.APP_SRC_STAGE';

-- Set release directive
ALTER APPLICATION PACKAGE ASCEND_APP_PKG
    SET DEFAULT RELEASE DIRECTIVE
    VERSION = V1_0
    PATCH = 0;

-- For subsequent patches (same version, updated code):
-- ALTER APPLICATION PACKAGE ASCEND_APP_PKG
--     ADD PATCH FOR VERSION V1_0
--     USING '@ASCEND_APP_DB.STAGES.APP_SRC_STAGE';

-- Verify
SHOW VERSIONS IN APPLICATION PACKAGE ASCEND_APP_PKG;


-- ============================================================================
-- STEP 5: LOCAL TESTING
-- ============================================================================

-- Create test application
CREATE APPLICATION IF NOT EXISTS ASCEND_APP_TEST
    FROM APPLICATION PACKAGE ASCEND_APP_PKG
    USING VERSION V1_0;

-- Verify roles created
SHOW APPLICATION ROLES IN APPLICATION ASCEND_APP_TEST;

-- Grant test resources
CREATE WAREHOUSE IF NOT EXISTS WH_ASCEND WAREHOUSE_SIZE = 'MEDIUM' AUTO_SUSPEND = 120 AUTO_RESUME = TRUE;
GRANT USAGE, OPERATE ON WAREHOUSE WH_ASCEND TO APPLICATION ASCEND_APP_TEST;
GRANT USAGE, CREATE SCHEMA, CREATE TABLE, CREATE VIEW ON DATABASE ASCEND_DB TO APPLICATION ASCEND_APP_TEST;

-- Configure references
CALL ASCEND_APP_TEST.CONFIG.REGISTER_WAREHOUSE_REFERENCE('consumer_warehouse', 'ADD', 'WH_ASCEND');
CALL ASCEND_APP_TEST.CONFIG.REGISTER_DATABASE_REFERENCE('consumer_database', 'ADD', 'ASCEND_DB');

-- Test agent execution
CALL ASCEND_APP_TEST.CORE.RUN_ALL_AGENTS();

-- Cleanup (when done):
-- DROP APPLICATION ASCEND_APP_TEST;


-- ============================================================================
-- STEP 6: PUBLISH TO MARKETPLACE
-- ============================================================================

-- Ensure external distribution
ALTER APPLICATION PACKAGE ASCEND_APP_PKG SET DISTRIBUTION = EXTERNAL;

-- Create listing via Snowsight Provider Studio:
-- Provider Studio > Listings > Create Listing
-- Title: ASCEND — Autonomous Supply Chain Engine for Networked Decisions
-- Category: Supply Chain & Logistics
-- Auto-fulfillment: Enabled
-- Regions: All available

-- Verify consumer installations:
-- SELECT * FROM SNOWFLAKE.DATA_SHARING_USAGE.LISTING_EVENTS_DAILY;
