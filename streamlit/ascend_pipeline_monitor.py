# Pipeline Monitor — developer-facing execution log and analytics pipeline controls
# Co-authored with CoCo
"""
Pipeline Monitor displays structured execution progress for the ASCEND analytics pipeline.
Reads from PIPELINE.RUN_HISTORY, PIPELINE.RUN_STEPS, PIPELINE.PIPELINE_LOG,
CONFIG.FEATURE_CATALOG, and CONFIG.PIPELINE_CAPABILITIES.
During development: shows detailed step-by-step progress with full diagnostics.
Production: will be simplified for Marketplace customers.
"""

import streamlit as st
import pandas as pd
import json
from config_service import log_telemetry_error


def render_pipeline_monitor(session):
    """Render the Pipeline Monitor page."""
    st.markdown("## Pipeline Monitor")
    st.caption("Developer view — analytics pipeline execution and diagnostics.")

    # Action buttons
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Run Analytics Pipeline", type="primary", use_container_width=True):
            _run_analytics_pipeline(session)
    with col2:
        if st.button("Run Feature Pipeline Only", use_container_width=True):
            _run_feature_pipeline(session)
    with col3:
        if st.button("Refresh Capabilities", use_container_width=True):
            _refresh_capabilities(session)

    st.markdown("---")

    # Pipeline Capabilities
    _render_capabilities(session)

    st.markdown("---")

    # Feature Catalog
    _render_feature_catalog(session)

    st.markdown("---")

    # Recent Runs
    _render_run_history(session)

    # Feature Table Status
    _render_feature_status(session)


def _run_analytics_pipeline(session):
    """Execute RUN_ASCEND_ANALYTICS and display results."""
    progress_container = st.container()
    with progress_container:
        st.markdown("### Running ASCEND Analytics Engine...")
        progress_bar = st.progress(0, text="Starting...")

        try:
            progress_bar.progress(10, text="Seeding feature catalog...")
            result = session.sql("CALL CONFIG.RUN_ASCEND_ANALYTICS()").collect()
            progress_bar.progress(100, text="Complete")

            result_val = result[0][0] if result else None
            if result_val:
                if isinstance(result_val, str):
                    result_val = json.loads(result_val)
                _display_analytics_result(result_val)
            else:
                st.success("Analytics pipeline completed.")
        except Exception as e:
            progress_bar.progress(100, text="Failed")
            st.error(f"Analytics pipeline error: {type(e).__name__}: {str(e)}")
            log_telemetry_error(session, "ANALYTICS_PIPELINE", str(e))

    # Show latest run details
    _render_latest_run_steps(session)


def _run_feature_pipeline(session):
    """Execute RUN_FEATURE_PIPELINE and display results."""
    with st.spinner("Running Feature Pipeline..."):
        try:
            result = session.sql("CALL CONFIG.RUN_FEATURE_PIPELINE()").collect()
            result_val = result[0][0] if result else None
            if result_val:
                if isinstance(result_val, str):
                    result_val = json.loads(result_val)
                _display_feature_result(result_val)
            else:
                st.success("Feature Pipeline completed.")
        except Exception as e:
            st.error(f"Feature Pipeline error: {type(e).__name__}: {str(e)}")
            log_telemetry_error(session, "FEATURE_PIPELINE", str(e))

    _render_latest_run_steps(session)


def _refresh_capabilities(session):
    """Run capability discovery and display results."""
    with st.spinner("Discovering pipeline capabilities..."):
        try:
            result = session.sql("CALL CONFIG.DISCOVER_PIPELINE_CAPABILITIES()").collect()
            st.success("Capabilities refreshed.")
            st.rerun()
        except Exception as e:
            st.error(f"Capability discovery error: {str(e)}")


def _display_analytics_result(result_val):
    """Display structured analytics result."""
    status = result_val.get("status", "UNKNOWN")
    duration = result_val.get("duration_sec", 0)

    if status == "SUCCESS":
        st.success(f"Analytics Engine completed successfully in {duration}s")
    elif status == "PARTIAL":
        st.warning(f"Analytics Engine partially completed in {duration}s")
    else:
        st.error(f"Analytics Engine failed after {duration}s")

    # Show phase details
    phases = result_val.get("phases", [])
    for phase in phases:
        phase_name = phase.get("phase", "UNKNOWN")
        phase_result = phase.get("result", {})
        phase_status = phase_result.get("status", "UNKNOWN")
        icon = {"SUCCESS": "✅", "PARTIAL": "⚠️", "FAILED": "❌"}.get(phase_status, "❓")
        st.markdown(f"{icon} **{phase_name}** — Built: {phase_result.get('features_built', 0)}, "
                    f"Skipped: {phase_result.get('features_skipped', 0)}, "
                    f"Failed: {phase_result.get('features_failed', 0)}")


def _display_feature_result(result_val):
    """Display structured feature pipeline result."""
    status = result_val.get("status", "UNKNOWN")
    built = result_val.get("features_built", 0)
    skipped = result_val.get("features_skipped", 0)
    failed = result_val.get("features_failed", 0)
    duration = result_val.get("duration_sec", 0)

    if status == "SUCCESS":
        st.success(f"Feature Pipeline: {built} features built in {duration}s")
    elif status == "PARTIAL":
        st.warning(f"Feature Pipeline: {built} built, {failed} failed in {duration}s")
    else:
        st.error(f"Feature Pipeline failed: {failed} features failed")

    # Show individual results
    results = result_val.get("results", [])
    for r in results:
        feature = r.get("feature", "UNKNOWN")
        r_status = r.get("status", "UNKNOWN")
        icon = {"SUCCESS": "✅", "SKIPPED": "⏭️", "FAILED": "❌"}.get(r_status, "❓")

        detail = ""
        if r_status == "SUCCESS":
            detail = f"— {r.get('rows_in', 0):,} rows in → {r.get('rows_out', 0):,} rows out"
        elif r_status == "SKIPPED":
            detail = f"— {r.get('reason', '')}"
        elif r_status == "FAILED":
            detail = f"— {r.get('error', '')}"

        st.markdown(f"  {icon} **{feature}** {detail}")

        warning = r.get("warning")
        if warning:
            st.caption(f"  ⚠️ {warning}")


def _render_capabilities(session):
    """Display current pipeline capabilities."""
    st.markdown("### Pipeline Capabilities")

    try:
        df = session.sql("""
            SELECT DATASET_ID, IS_AVAILABLE, ROW_COUNT,
                   ARRAY_SIZE(COALESCE(AVAILABLE_FIELDS, ARRAY_CONSTRUCT())) AS FIELD_COUNT,
                   DISCOVERED_AT
            FROM CONFIG.PIPELINE_CAPABILITIES
            ORDER BY DATASET_ID
        """).to_pandas()
    except Exception:
        st.info("No capabilities discovered yet. Run the pipeline or click 'Refresh Capabilities'.")
        return

    if df.empty:
        st.info("No capabilities discovered yet. Run the pipeline or click 'Refresh Capabilities'.")
        return

    cols = st.columns(min(len(df), 4))
    for i, (_, row) in enumerate(df.iterrows()):
        with cols[i % len(cols)]:
            avail = row["IS_AVAILABLE"]
            icon = "🟢" if avail else "🔴"
            status_text = "Available" if avail else "Not Connected"
            st.markdown(f"{icon} **{row['DATASET_ID']}**")
            st.caption(f"{status_text} | {int(row['ROW_COUNT']):,} rows | {int(row['FIELD_COUNT'])} fields")


def _render_feature_catalog(session):
    """Display feature catalog with dependency info."""
    st.markdown("### Feature Catalog")

    try:
        df = session.sql("""
            SELECT FEATURE_ID, FEATURE_NAME, DESCRIPTION, OUTPUT_TABLE,
                   REQUIRED_DATASETS, OPTIONAL_DATASETS,
                   ENABLED, DISABLED_REASON, EXECUTION_ORDER
            FROM CONFIG.FEATURE_CATALOG
            ORDER BY EXECUTION_ORDER
        """).to_pandas()
    except Exception:
        st.info("Feature catalog not yet seeded. Run the analytics pipeline to initialize.")
        return

    if df.empty:
        st.info("Feature catalog not yet seeded. Run the analytics pipeline to initialize.")
        return

    for _, row in df.iterrows():
        enabled = row["ENABLED"]
        icon = "🟢" if enabled else "🔴"
        st.markdown(f"{icon} **{row['FEATURE_NAME']}** (`{row['OUTPUT_TABLE']}`)")

        col1, col2 = st.columns(2)
        with col1:
            req = row["REQUIRED_DATASETS"]
            if isinstance(req, str):
                try:
                    req = json.loads(req)
                except Exception:
                    pass
            st.caption(f"Required: {req}")
        with col2:
            opt = row["OPTIONAL_DATASETS"]
            if isinstance(opt, str):
                try:
                    opt = json.loads(opt)
                except Exception:
                    pass
            if opt:
                st.caption(f"Optional: {opt}")

        if not enabled and row["DISABLED_REASON"]:
            st.caption(f"Disabled: {row['DISABLED_REASON']}")


def _render_run_history(session):
    """Display recent pipeline run history with expandable step details."""
    st.markdown("### Recent Runs")

    try:
        df = session.sql("""
            SELECT RUN_ID, PIPELINE_NAME, STATUS, STARTED_AT, ENDED_AT,
                   DURATION_SEC, FEATURES_BUILT, FEATURES_SKIPPED, FEATURES_FAILED
            FROM PIPELINE.RUN_HISTORY
            ORDER BY STARTED_AT DESC
            LIMIT 10
        """).to_pandas()
    except Exception:
        st.info("No pipeline runs yet. Click 'Run Analytics Pipeline' to start.")
        return

    if df.empty:
        st.info("No pipeline runs yet. Click 'Run Analytics Pipeline' to start.")
        return

    for _, row in df.iterrows():
        status = row["STATUS"]
        icon = {"SUCCESS": "✅", "PARTIAL": "⚠️", "FAILED": "❌", "RUNNING": "🔄"}.get(status, "❓")
        duration = f"{row['DURATION_SEC']:.1f}s" if pd.notna(row["DURATION_SEC"]) else "running..."
        started = row["STARTED_AT"]

        run_id = row["RUN_ID"]
        summary = (f"{icon} **{row['PIPELINE_NAME']}** — {status} — {duration} — "
                   f"Built: {int(row['FEATURES_BUILT'])}, Skipped: {int(row['FEATURES_SKIPPED'])}, "
                   f"Failed: {int(row['FEATURES_FAILED'])}")

        with st.expander(f"{icon} {run_id[:8]}... | {started} | {status} | {duration}", expanded=False):
            st.markdown(summary)
            _render_run_steps_for_id(session, run_id)


def _render_latest_run_steps(session):
    """Show steps from the most recent run."""
    st.markdown("### Latest Run Steps")
    try:
        runs = session.sql("""
            SELECT RUN_ID FROM PIPELINE.RUN_HISTORY
            ORDER BY STARTED_AT DESC LIMIT 1
        """).to_pandas()
        if not runs.empty:
            _render_run_steps_for_id(session, runs.iloc[0]["RUN_ID"])
    except Exception:
        pass


def _render_run_steps_for_id(session, run_id):
    """Display steps for a specific run ID."""
    try:
        steps_df = session.sql(f"""
            SELECT STEP_ORDER, STEP_NAME, DATASET_ID, STATUS,
                   ROWS_IN, ROWS_OUT, DURATION_SEC, WARNING, ERROR_MESSAGE
            FROM PIPELINE.RUN_STEPS
            WHERE RUN_ID = '{run_id}'
            ORDER BY STEP_ORDER
        """).to_pandas()
    except Exception:
        return

    if steps_df.empty:
        st.caption("No step details recorded.")
        return

    for _, step in steps_df.iterrows():
        s_status = step["STATUS"]
        s_icon = {"SUCCESS": "✅", "SKIPPED": "⏭️", "FAILED": "❌", "RUNNING": "🔄"}.get(s_status, "❓")
        duration = f"{step['DURATION_SEC']:.1f}s" if pd.notna(step["DURATION_SEC"]) else ""
        rows_info = ""
        if pd.notna(step["ROWS_IN"]) and step["ROWS_IN"] > 0:
            rows_info = f" | {int(step['ROWS_IN']):,} → {int(step['ROWS_OUT']):,} rows"

        st.markdown(f"  {s_icon} **{step['STEP_NAME']}** [{duration}{rows_info}]")

        if pd.notna(step["WARNING"]) and step["WARNING"]:
            st.caption(f"  ⚠️ {step['WARNING']}")
        if pd.notna(step["ERROR_MESSAGE"]) and step["ERROR_MESSAGE"]:
            st.error(f"  {step['ERROR_MESSAGE']}")


def _render_feature_status(session):
    """Check if feature tables exist and show row counts."""
    st.markdown("---")
    st.markdown("### Feature Tables (Current State)")

    feature_tables = [
        "FEATURES.SUPPLIER_RISK_FEATURES",
        "FEATURES.DELAY_DISRUPTION_FEATURES",
        "FEATURES.INVENTORY_HEALTH_FEATURES"
    ]

    for table in feature_tables:
        try:
            rows = session.sql(f"SELECT COUNT(*) AS CNT FROM {table}").collect()
            count = rows[0]["CNT"]
            st.markdown(f"✅ **{table}** — {count:,} rows")
        except Exception:
            st.markdown(f"⬜ **{table}** — not built yet")
