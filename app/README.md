# ASCEND — Autonomous Supply Chain Intelligence

## Overview

ASCEND is an AI-powered supply chain intelligence platform delivered as a Snowflake Native App. It connects to your existing supply chain data and delivers disruption detection, supplier risk scoring, inventory health monitoring, shipment delay prediction, and autonomous decision intelligence — powered by real ML models running entirely inside your account.

---

## Security

- **Customer data never leaves your Snowflake account.** All processing occurs in-place using your compute.
- **ML inference runs inside your account.** Models are packaged with the application — no external API calls.
- **No model training occurs on customer data.** Models are pre-trained by the provider.
- **No outbound network calls are required for analytics.** The entire pipeline runs within Snowflake.
- **Application roles control access.** APP_ADMIN, APP_USER, and APP_VIEWER provide least-privilege access.

---

## Architecture

After installation and activation, ASCEND builds a complete analytics pipeline inside your account:

```
Customer Tables
       │
       ▼
┌──────────────┐
│    CORE      │  Mapped customer data (standardized views)
├──────────────┤
│  FEATURES    │  Engineered analytics (risk scores, delay signals, health metrics)
├──────────────┤
│     ML       │  Packaged XGBoost model predictions (delay, stockout)
├──────────────┤
│    GOLD      │  Business-ready marts for dashboard consumption
├──────────────┤
│   AGENTS     │  AI-generated recommendations and autonomous actions
├──────────────┤
│  Dashboard   │  Interactive Streamlit analytics experience
└──────────────┘
```

Each layer reads only from the layer above it. No layer bypasses the pipeline. Gold and Agents never re-execute ML models — they consume pre-computed prediction tables.

---

## What ASCEND Creates

After installation, the application owns the following objects:

| Category | Objects |
|----------|---------|
| Schemas | CONFIG, CORE, DATA, FEATURES, ML, GOLD, AGENTS, PIPELINE, TELEMETRY |
| ML Models | FEATURES.ASCEND_DELAY_CLASSIFIER, FEATURES.ASCEND_STOCKOUT_SCORER |
| Feature Tables | SUPPLIER_RISK_FEATURES, DELAY_DISRUPTION_FEATURES, INVENTORY_HEALTH_FEATURES |
| Prediction Tables | ML.DELAY_PREDICTIONS, ML.STOCKOUT_PREDICTIONS |
| Gold Marts | SUPPLIER_RISK_SCORECARD, SHIPMENT_DELAY_PREDICTIONS, DISRUPTION_DASHBOARD, KPI_OPS_SUMMARY, AI_RECOMMENDATIONS_MART |
| Agent Tables | AGENTS.RECOMMENDATIONS, AGENTS.ACTIONS, AGENTS.AGENT_RUNS |
| Pipeline Logging | PIPELINE.RUN_HISTORY, PIPELINE.RUN_STEPS, PIPELINE.PIPELINE_LOG |
| Dashboard | Streamlit app (CORE.ASCEND_DASHBOARD) |

All objects are owned by the application and are removed when the application is dropped. **Your source tables are never modified or deleted.**

---

## Grants & Privileges

### Automatically Handled (No Manual SQL Required)

These are declared in the manifest and requested through the Snowsight installation UI:

| Item | Type | Mechanism |
|------|------|-----------|
| Compute Warehouse | Reference | Snowsight prompts you to select a warehouse |
| Suppliers Table | Reference | Snowsight prompts you to bind your supplier table |
| Shipments Table | Reference | Snowsight prompts you to bind your shipments table |
| Inventory Table (optional) | Reference | Snowsight prompts you to bind your inventory table |
| Source Stage (optional) | Reference | Snowsight prompts you to select a stage |
| EXECUTE TASK | Privilege | Requested automatically during installation |
| EXECUTE MANAGED TASK | Privilege | Requested automatically during installation |
| CREATE WAREHOUSE (optional) | Privilege | Requested automatically during installation |

No provider-specific grants are required. The application does not depend on any external databases, stages, or provider-side objects.

### Required Manual Grants

Run these as ACCOUNTADMIN after installation for full ML functionality:

```sql
GRANT DATABASE ROLE SNOWFLAKE.PYPI_REPOSITORY_USER TO APPLICATION <application_name>;
GRANT DATABASE ROLE SNOWFLAKE.ANACONDA_REPOSITORY_USER TO APPLICATION <application_name>;
```

**Why:** The packaged XGBoost models require Python package resolution from Snowflake's managed repositories at inference time. Without these grants, ML predictions automatically fall back to rule-based approximations. The application will still function normally with reduced prediction accuracy.

### Optional Manual Grants

```sql
-- Enables the AI chatbot feature (Cortex LLM)
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO APPLICATION <application_name>;
```

**Why:** The interactive supply chain chatbot uses Snowflake Cortex AI. Without this grant, the chatbot displays a "not available" message. All other features work normally.

---

## Recommended Warehouse Size

| Warehouse Size | Use Case |
|----------------|----------|
| X-SMALL | Testing with small datasets (< 10K rows) |
| SMALL | Small production datasets (< 100K rows) |
| **MEDIUM** | **Recommended.** Most production workloads (100K–1M rows) |
| LARGE | Large datasets (> 1M rows) or faster ML inference |

The full pipeline (Features + ML + Gold + Agents) runs in approximately 2 minutes on a MEDIUM warehouse with 1M shipment records.

---

## Clean Installation Checklist

### Step 1: Install
- Find ASCEND in the Snowflake Marketplace
- Click **Get** and follow the installation prompts
- Accept requested privileges when prompted

### Step 2: Grant ML Privileges
```sql
GRANT DATABASE ROLE SNOWFLAKE.PYPI_REPOSITORY_USER TO APPLICATION <application_name>;
GRANT DATABASE ROLE SNOWFLAKE.ANACONDA_REPOSITORY_USER TO APPLICATION <application_name>;
```

### Step 3: Open ASCEND
- Navigate to **Data Products → Apps → \<application_name\>**
- The initialization wizard starts automatically

### Step 4: Complete Initialization
- Select a compute warehouse when prompted
- ASCEND verifies environment capabilities

### Step 5: Connect Your Data
- Choose **Existing Snowflake Tables** or **Files in Stage**
- Grant SELECT on your tables when prompted by Snowsight
- Bind your Suppliers table (required)
- Bind your Shipments table (required)
- Bind your Inventory table (optional)

### Step 6: Map Columns
- ASCEND auto-suggests column mappings using fuzzy matching
- Review and confirm mappings for each dataset
- Required fields are highlighted; optional fields can be skipped

### Step 7: Validate & Preview
- Click **Validate** to verify required fields are mapped
- Click **Preview** to see sample transformed data

### Step 8: Activate
- Click **Activate** to build the analytics pipeline
- ASCEND automatically executes the full pipeline (~2 minutes)

### Step 9: Verify (see Smoke Test below)

### Step 10: Use ASCEND
- Explore dashboard pages
- Review AI recommendations
- Approve or reject agent suggestions
- Monitor pipeline health via Pipeline Monitor

---

## Smoke Test (Post-Installation Verification)

After activation, verify the installation is healthy:

| # | Check | How to Verify | Expected |
|---|-------|---------------|----------|
| 1 | App installed | App appears in Data Products → Apps | Visible |
| 2 | Warehouse selected | Initialization wizard completed | No errors |
| 3 | Data connected | At least Suppliers + Shipments bound | ACTIVE status |
| 4 | Mapping completed | Column mappings saved | No missing required fields |
| 5 | Activation completed | Pipeline ran after activation | SUCCESS |
| 6 | Feature Pipeline | Pipeline Monitor page | SUCCESS |
| 7 | ML Pipeline | Pipeline Monitor page | SUCCESS (or RULE_ENGINE) |
| 8 | Gold Pipeline | Pipeline Monitor page | SUCCESS |
| 9 | Agent Pipeline | Pipeline Monitor page | SUCCESS |
| 10 | Dashboard loads | Navigate to Control Tower | Data visible |
| 11 | Recommendations visible | AI Recommendations page | Recommendations listed |
| 12 | Pipeline Monitor green | Pipeline Monitor page | All phases SUCCESS |

### SQL Verification

```sql
-- Pipeline status
SELECT PIPELINE_NAME, STATUS, DURATION_SEC
FROM <application_name>.PIPELINE.RUN_HISTORY
ORDER BY STARTED_AT DESC LIMIT 5;

-- Feature tables populated
SELECT 'SUPPLIER_RISK' AS TBL, COUNT(*) AS ROWS FROM <application_name>.FEATURES.SUPPLIER_RISK_FEATURES
UNION ALL SELECT 'DELAY_DISRUPTION', COUNT(*) FROM <application_name>.FEATURES.DELAY_DISRUPTION_FEATURES
UNION ALL SELECT 'INVENTORY_HEALTH', COUNT(*) FROM <application_name>.FEATURES.INVENTORY_HEALTH_FEATURES;

-- ML predictions
SELECT ENGINE_TYPE, COUNT(*) AS PREDICTIONS
FROM <application_name>.ML.DELAY_PREDICTIONS GROUP BY 1;

-- Gold marts
SELECT 'SUPPLIER_SCORECARD' AS MART, COUNT(*) AS ROWS FROM <application_name>.GOLD.SUPPLIER_RISK_SCORECARD
UNION ALL SELECT 'DELAY_PREDICTIONS', COUNT(*) FROM <application_name>.GOLD.SHIPMENT_DELAY_PREDICTIONS
UNION ALL SELECT 'DISRUPTION_DASHBOARD', COUNT(*) FROM <application_name>.GOLD.DISRUPTION_DASHBOARD;

-- AI Recommendations
SELECT SOURCE_AGENT, STATUS, COUNT(*) AS CNT
FROM <application_name>.AGENTS.RECOMMENDATIONS GROUP BY 1, 2 ORDER BY 1, 2;
```

### If ML Shows "RULE_ENGINE"

The PyPI/Anaconda grants are missing. Run:
```sql
GRANT DATABASE ROLE SNOWFLAKE.PYPI_REPOSITORY_USER TO APPLICATION <application_name>;
GRANT DATABASE ROLE SNOWFLAKE.ANACONDA_REPOSITORY_USER TO APPLICATION <application_name>;
```
Then re-run the pipeline:
```sql
CALL <application_name>.CONFIG.RUN_ASCEND_ANALYTICS();
```

---

## Supported Datasets

### Required

**Suppliers / Vendors**
- Minimum: supplier identifier, supplier name, country or region
- Better with: risk scores, lead times, quality scores, spend, categories

**Shipments / Purchase Orders**
- Minimum: shipment identifier, carrier, status, delay days
- Better with: origin/destination, transport mode, cost, probability scores

### Optional

**Inventory / Stock Levels**
- Minimum: material identifier, quantity on hand
- Better with: days of supply, in-transit quantity, inventory turns, ABC class

---

## Application Roles

| Role | Access Level |
|------|-------------|
| APP_ADMIN | Full control — configuration, data connection, pipeline execution |
| APP_USER | Operations — approve recommendations, view dashboards |
| APP_VIEWER | Read-only — dashboards and reports only |

---

## Upgrades

When the provider releases a new version, the application upgrades automatically (or via `ALTER APPLICATION <application_name> UPGRADE`).

**Preserved across upgrades:**
- Customer dataset mappings
- Application configuration and settings
- Pipeline metadata and execution history
- Feature tables, ML predictions, Gold marts
- AI recommendations and actions
- Application state and lifecycle status

**Recreated on upgrade (always latest logic):**
- Stored procedures
- Streamlit dashboard
- CORE views

---

## Uninstall

```sql
DROP APPLICATION <application_name>;
```

This removes **only** application-owned objects (schemas, tables, models, procedures, Streamlit). It **never** deletes or modifies the customer's source tables, databases, or schemas.

---

## Known Limitations

1. **Supplier columns in Disruption Dashboard** — NULL when shipment data does not include a SUPPLIER_ID column. Resolves when a Purchase Orders dataset with supplier mapping is connected.

2. **ML feature coverage** — Delay model uses 6/14 features (8 use safe defaults). Stockout model uses 9/13. Prediction accuracy improves as richer datasets are connected.

3. **Cortex AI chatbot** — Requires SNOWFLAKE.CORTEX_USER grant. Shows "not available" if missing.

4. **KPI and AI Recommendations marts** — Require corresponding consumer datasets. Show demo data until replaced.

---

## Troubleshooting

| Symptom | Cause | Solution |
|---------|-------|----------|
| ML shows RULE_ENGINE | PyPI/Anaconda grants missing | Grant PYPI_REPOSITORY_USER + ANACONDA_REPOSITORY_USER |
| Chatbot says "not available" | Cortex grant missing | Grant SNOWFLAKE.CORTEX_USER |
| Inventory features SKIPPED | Inventory dataset not connected | Connect inventory table via onboarding |
| Dashboard shows empty pages | Pipeline not run | `CALL <application_name>.CONFIG.RUN_ASCEND_ANALYTICS();` |
| Pipeline shows PARTIAL | One phase had issues | Check `<application_name>.PIPELINE.RUN_STEPS` for error details |

---

## Version History

| Version | Patch | Description |
|---------|-------|-------------|
| V1.0 | 25 | Full analytics pipeline: Features + ML + Gold + Agents + Dashboard |

---

## Support

Contact provider through Snowflake Marketplace listing.
