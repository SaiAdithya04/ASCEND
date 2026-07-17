# ASCEND consumer activation orchestrator: preflight → mapping → validation → preview → apply
# Co-authored with CoCo
"""
Orchestrates the post-binding consumer activation pipeline.
Called after all required data sources are bound (tables or stage files).

Steps:
  1. PREFLIGHT — validate data accessibility before mapping
  2. MAPPING   — per-dataset column mapping UI
  3. VALIDATE  — run validation rules
  4. PREVIEW   — show sample transformed rows
  5. APPLY     — call CONFIG.APPLY_CONFIGURATION()

Source-agnostic: operates through DataSource abstraction.
Never branches on whether data came from tables or stage files.
"""

import streamlit as st
from config_service import set_setting, log_telemetry_error
from ascend_mapping import render_mapping_ui, save_mappings, load_existing_mappings
from ascend_validation import validate_dataset, render_validation_report
from ascend_preview import render_preview
from data_source import DataSource, DatasetRef, SOURCE_TYPE_TABLES, SOURCE_TYPE_STAGE, assess_dataset_fit, resolve_query_target, rebuild_data_source_from_config

try:
    import snowflake.permissions as permissions
    HAS_PERMISSIONS_SDK = True
except ImportError:
    HAS_PERMISSIONS_SDK = False


ACTIVATION_STEPS = ["PREFLIGHT", "MAPPING", "VALIDATE", "PREVIEW", "APPLY", "COMPLETE"]


def render_activation_flow(session):
    """Main entry for consumer activation pipeline."""
    step = st.session_state.get("activation_step", "PREFLIGHT")

    # COMPLETE is terminal — show success UI, no back button
    if step == "COMPLETE":
        _step_complete(session)
        return

    # Back button to return to onboarding (only during active steps)
    if st.button("← Back to Data Source", key="activation_back_btn"):
        st.session_state.pop("onboarding_stage", None)
        st.session_state.pop("activation_step", None)
        st.session_state.pop("activation_dataset_idx", None)
        st.rerun()

    if "activation_step" not in st.session_state:
        st.session_state["activation_step"] = "PREFLIGHT"
    if "activation_dataset_idx" not in st.session_state:
        st.session_state["activation_dataset_idx"] = 0

    step = st.session_state["activation_step"]
    _render_progress_bar(step)

    if step == "PREFLIGHT":
        _step_preflight(session)
    elif step == "MAPPING":
        _step_mapping(session)
    elif step == "VALIDATE":
        _step_validate(session)
    elif step == "PREVIEW":
        _step_preview(session)
    elif step == "APPLY":
        _step_apply(session)


def _render_progress_bar(current_step: str):
    """Show current position in the activation pipeline."""
    labels = ["Pre-flight", "Column Mapping", "Validation", "Preview", "Activate"]
    current_idx = ACTIVATION_STEPS.index(current_step) if current_step in ACTIVATION_STEPS else 0

    cols = st.columns(len(labels))
    for i, (col, label) in enumerate(zip(cols, labels)):
        with col:
            if i < current_idx:
                st.markdown(f"<div style='text-align:center;color:#059669;font-size:0.78rem;font-weight:600;'>✓ {label}</div>", unsafe_allow_html=True)
            elif i == current_idx:
                st.markdown(f"<div style='text-align:center;color:#1d4ed8;font-size:0.78rem;font-weight:700;'>● {label}</div>", unsafe_allow_html=True)
            else:
                st.markdown(f"<div style='text-align:center;color:#94a3b8;font-size:0.78rem;'>○ {label}</div>", unsafe_allow_html=True)
    st.markdown("---")


# ─────────────────────────────────────────────────────────────────────────────
# PREFLIGHT
# ─────────────────────────────────────────────────────────────────────────────

def _step_preflight(session):
    """Validate data sources are accessible before mapping."""
    st.markdown("### Pre-flight Validation")
    st.caption("Verifying your data sources are accessible and ready for mapping.")

    data_source = st.session_state.get("data_source")

    # Reconstruct from persistent CONFIG if session state was lost (refresh/reconnect)
    if not data_source:
        data_source = rebuild_data_source_from_config(session)
        if data_source:
            st.session_state["data_source"] = data_source

    if not data_source:
        st.error("No data source configured. Please return to the previous step.")
        return

    all_passed = True
    has_blocking = False
    results = []

    for ds_ref in data_source.datasets.values():
        if not ds_ref.is_bound():
            if ds_ref.required:
                results.append((ds_ref, "error", "Not connected (required)", []))
                has_blocking = True
                all_passed = False
            else:
                results.append((ds_ref, "skip", "Not connected (optional)", []))
            continue

        # Validate the query target — source-agnostic
        query_target = ds_ref.get_query_target()
        status, message, columns = _validate_query_target(session, ds_ref, query_target)
        results.append((ds_ref, status, message, columns))

        if status == "error" and ds_ref.required:
            has_blocking = True
            all_passed = False

    # Display results
    for ds_ref, status, message, columns in results:
        if status == "success":
            st.success(f"  {ds_ref.label} — {message}")
            # Plausibility check (non-blocking hint)
            if columns:
                confidence, hint = assess_dataset_fit(columns, ds_ref.dataset_id)
                if confidence == "low":
                    st.warning(f"    Hint: {hint}")
        elif status == "error":
            st.error(f"  {ds_ref.label} — {message}")
        elif status == "warning":
            st.warning(f"  {ds_ref.label} — {message}")
        else:
            st.info(f"  {ds_ref.label} — {message}")

    st.markdown("---")

    if all_passed and not has_blocking:
        st.success("All data sources validated successfully.")
        if st.button("Continue to Mapping →", type="primary", use_container_width=True):
            st.session_state["activation_step"] = "MAPPING"
            st.rerun()
    elif has_blocking:
        st.error("Required data sources have issues. Please resolve them before continuing.")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("← Back", use_container_width=True):
                st.session_state.pop("activation_step", None)
                st.rerun()
        with col2:
            if st.button("Retry", type="primary", use_container_width=True):
                st.rerun()


def _validate_query_target(session, ds_ref: DatasetRef, query_target: str) -> tuple:
    """
    Validate a query target is readable and not empty.
    Returns (status, message, column_names).
    Source-agnostic — works with REFERENCE(), RAW tables, or stage queries.
    """
    if not query_target:
        return ("error", "No query target configured.", [])

    # Check accessibility
    try:
        session.sql(f"SELECT * FROM {query_target} LIMIT 0").collect()
    except Exception as e:
        log_telemetry_error(session, "PREFLIGHT_ACCESS", f"{ds_ref.dataset_id}: {str(e)}")
        return ("error", "Unable to access data. Verify permissions are granted.", [])

    # Get column names
    columns = []
    try:
        df = session.sql(f"SELECT * FROM {query_target} LIMIT 0")
        columns = [c.name for c in df.schema.fields] if hasattr(df, 'schema') else []
    except Exception:
        pass

    # Check row count
    try:
        rows = session.sql(f"SELECT COUNT(*) AS CNT FROM {query_target}").collect()
        count = rows[0]["CNT"] if rows else 0
        if count == 0:
            return ("warning", "Data source is empty (0 rows). ASCEND needs data to analyze.", columns)
        col_info = f", {len(columns)} columns" if columns else ""
        return ("success", f"{count:,} rows{col_info}", columns)
    except Exception as e:
        log_telemetry_error(session, "PREFLIGHT_COUNT", f"{ds_ref.dataset_id}: {str(e)}")
        return ("warning", "Accessible but unable to count rows.", columns)


# ─────────────────────────────────────────────────────────────────────────────
# MAPPING
# ─────────────────────────────────────────────────────────────────────────────

def _get_bindable_datasets(session):
    """Load datasets that are bound and customer-bindable."""
    rows = session.sql("""
        SELECT dr.DATASET_ID, dr.DISPLAY_NAME, dr.REFERENCE_NAME
        FROM CONFIG.DATASET_REGISTRY dr
        JOIN CONFIG.TABLE_BINDINGS tb ON tb.DATASET_ID = dr.DATASET_ID
        WHERE dr.IS_CUSTOMER_BINDABLE = TRUE
          AND tb.BINDING_STATUS = 'BOUND'
        ORDER BY dr.SORT_ORDER
    """).collect()
    return rows


def _get_consumer_datasets(session):
    """
    Load consumer-bound datasets from DATA_SOURCE_STATUS.
    Returns list of dicts with DATASET_ID and DISPLAY_NAME.
    This is the reliable source — does not depend on TABLE_BINDINGS or session state.
    """
    rows = session.sql("""
        SELECT dss.DATASET_ID, dr.DISPLAY_NAME
        FROM CONFIG.DATA_SOURCE_STATUS dss
        JOIN CONFIG.DATASET_REGISTRY dr ON dr.DATASET_ID = dss.DATASET_ID
        WHERE dss.CURRENT_MODE = 'CONSUMER'
        ORDER BY dr.SORT_ORDER
    """).collect()
    if rows:
        return [{"DATASET_ID": r["DATASET_ID"], "DISPLAY_NAME": r["DISPLAY_NAME"]} for r in rows]

    # Fallback: session state
    data_source = st.session_state.get("data_source")
    if data_source:
        return [
            {"DATASET_ID": ds.dataset_id, "DISPLAY_NAME": ds.label}
            for ds in data_source.bound_datasets
        ]
    return []


def _step_mapping(session):
    """Per-dataset column mapping with smart-mapping shortcut."""
    st.markdown("### Map Your Columns")
    st.caption("Match your columns to ASCEND's logical fields. Column names don't need to match — ASCEND handles the translation.")

    datasets = _get_consumer_datasets(session)
    if not datasets:
        # Legacy fallback for TABLE_BINDINGS path
        datasets = _get_bindable_datasets(session)
        if not datasets:
            data_source = st.session_state.get("data_source")
            if data_source:
                datasets = [
                    {"DATASET_ID": ds.dataset_id, "DISPLAY_NAME": ds.label}
                    for ds in data_source.bound_datasets
                ]

    if not datasets:
        st.warning("No bound datasets found. Return to data connection.")
        return

    idx = st.session_state["activation_dataset_idx"]
    if idx >= len(datasets):
        st.session_state["activation_step"] = "VALIDATE"
        st.session_state["activation_dataset_idx"] = 0
        st.rerun()
        return

    ds = datasets[idx]
    dataset_id = ds["DATASET_ID"] if isinstance(ds, dict) else ds.get("DATASET_ID", "")
    display_name = ds["DISPLAY_NAME"] if isinstance(ds, dict) else ds.get("DISPLAY_NAME", "")

    # Resolve query target via the central helper
    query_target = resolve_query_target(session, dataset_id)

    st.markdown(f"**Dataset {idx + 1} of {len(datasets)}: {display_name}**")
    st.caption(f"Source: `{query_target or '(unresolved)'}`")

    # ── Smart-mapping shortcut ──
    # If auto_map already ran during onboarding and fully mapped this dataset,
    # show a summary instead of the full mapping UI.
    auto_map_results = st.session_state.get("auto_map_results", {})
    auto_result = auto_map_results.get(dataset_id)

    if auto_result and auto_result.get("mapped", 0) == auto_result.get("total", 0) and auto_result["total"] > 0:
        total = auto_result["total"]
        st.success(f"✓ {total}/{total} fields mapped automatically")
        with st.expander("Review mappings", expanded=False):
            mappings = render_mapping_ui(session, dataset_id, query_target)

        col1, col2 = st.columns(2)
        with col1:
            if idx > 0 and st.button("← Previous", use_container_width=True, key=f"smart_prev_{idx}"):
                st.session_state["activation_dataset_idx"] = idx - 1
                st.rerun()
        with col2:
            btn_label = "Continue →" if idx < len(datasets) - 1 else "Continue to Validation →"
            if st.button(btn_label, type="primary", use_container_width=True, key=f"smart_next_{idx}"):
                st.session_state["activation_dataset_idx"] = idx + 1
                st.rerun()
        return
    # ── End smart-mapping shortcut ──

    mappings = render_mapping_ui(session, dataset_id, query_target)
    if mappings is None:
        return

    # Check required fields
    has_required = session.sql(f"""
        SELECT FIELD_NAME FROM CONFIG.FIELD_REGISTRY
        WHERE DATASET_ID = '{dataset_id}' AND IS_REQUIRED = TRUE AND IS_COMPUTED = FALSE
    """).collect()
    required_fields = {r["FIELD_NAME"] for r in has_required}
    blocking_missing = [f for f in required_fields if not mappings.get(f)]

    col1, col2 = st.columns(2)
    with col1:
        if idx > 0 and st.button("← Previous", use_container_width=True):
            st.session_state["activation_dataset_idx"] = idx - 1
            st.rerun()
    with col2:
        btn_label = "Save & Next →" if idx < len(datasets) - 1 else "Save & Validate →"
        if st.button(btn_label, type="primary", use_container_width=True, disabled=bool(blocking_missing)):
            save_mappings(session, dataset_id, mappings)
            st.session_state["activation_dataset_idx"] = idx + 1
            st.rerun()

    if blocking_missing:
        st.error(f"Required fields must be mapped: {', '.join(blocking_missing)}")


# ─────────────────────────────────────────────────────────────────────────────
# VALIDATION
# ─────────────────────────────────────────────────────────────────────────────

def _step_validate(session):
    """Run validation rules against mapped datasets."""
    st.markdown("### Validate Your Data")
    st.caption("Checking data quality against ASCEND requirements.")

    datasets = _get_consumer_datasets(session)

    has_blocking = False
    for ds in datasets:
        dataset_id = ds["DATASET_ID"]
        query_target = resolve_query_target(session, dataset_id)

        with st.expander(f"{ds['DISPLAY_NAME']}", expanded=True):
            # Pipeline trace: show resolved target
            st.caption(f"Query target: `{query_target or '(unresolved)'}`")

            if not query_target:
                st.error(f"Cannot resolve query target for {dataset_id}. Check DATA_SOURCE_STATUS.RAW_TABLE.")
                has_blocking = True
                continue

            try:
                report = validate_dataset(session, dataset_id, query_target)
                render_validation_report(report)
                if not report.is_valid:
                    has_blocking = True
            except Exception as e:
                import traceback
                log_telemetry_error(session, "VALIDATION", f"{dataset_id}: {str(e)}")
                st.error(f"Validation failed — {type(e).__name__}: {str(e)}")
                st.code(traceback.format_exc(), language="text")
                has_blocking = True

    st.markdown("---")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("← Back to Mapping", use_container_width=True):
            st.session_state["activation_step"] = "MAPPING"
            st.session_state["activation_dataset_idx"] = 0
            st.rerun()
    with col2:
        if has_blocking:
            if st.button("Proceed Anyway →", use_container_width=True):
                st.session_state["activation_step"] = "PREVIEW"
                st.rerun()
        else:
            if st.button("Continue to Preview →", type="primary", use_container_width=True):
                st.session_state["activation_step"] = "PREVIEW"
                st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# PREVIEW
# ─────────────────────────────────────────────────────────────────────────────

def _step_preview(session):
    """Show sample transformed rows."""
    st.markdown("### Preview Transformed Data")
    st.caption("Verify your data will appear correctly in ASCEND.")

    datasets = _get_consumer_datasets(session)

    for ds in datasets:
        dataset_id = ds["DATASET_ID"]
        query_target = resolve_query_target(session, dataset_id)

        mappings = load_existing_mappings(session, dataset_id)
        if mappings:
            with st.expander(f"{ds['DISPLAY_NAME']}", expanded=True):
                st.caption(f"Query target: `{query_target or '(unresolved)'}`")
                if not query_target:
                    st.error(f"Cannot resolve query target for {dataset_id}.")
                    continue
                try:
                    render_preview(session, dataset_id, query_target, mappings)
                except Exception as e:
                    import traceback
                    log_telemetry_error(session, "PREVIEW", f"{dataset_id}: {str(e)}")
                    st.error(f"Preview failed — {type(e).__name__}: {str(e)}")
                    st.code(traceback.format_exc(), language="text")

    st.markdown("---")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("← Back to Validation", use_container_width=True):
            st.session_state["activation_step"] = "VALIDATE"
            st.rerun()
    with col2:
        if st.button("Activate Consumer Data →", type="primary", use_container_width=True):
            st.session_state["activation_step"] = "APPLY"
            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# APPLY
# ─────────────────────────────────────────────────────────────────────────────

def _step_apply(session):
    """Call RUN_FULL_PIPELINE to validate, build silver views, and activate."""
    st.markdown("### Activating Your Data")

    with st.spinner("Validating mappings and building data pipeline..."):
        try:
            result = session.sql("CALL CONFIG.RUN_FULL_PIPELINE()").collect()
            result_obj = result[0][0] if result else None
        except Exception as e:
            import traceback
            log_telemetry_error(session, "RUN_FULL_PIPELINE", str(e))
            st.error(f"Pipeline activation failed — {type(e).__name__}: {str(e)}")
            st.code(traceback.format_exc(), language="text")
            if st.button("← Back to Preview"):
                st.session_state["activation_step"] = "PREVIEW"
                st.rerun()
            return

    if result_obj:
        import json
        if isinstance(result_obj, str):
            try:
                result_obj = json.loads(result_obj)
            except (json.JSONDecodeError, TypeError):
                result_obj = {"status": "SUCCESS"}
        status = result_obj.get("status", "UNKNOWN") if isinstance(result_obj, dict) else "SUCCESS"
    else:
        status = "SUCCESS"

    if status == "VALIDATION_FAILED":
        st.error("Required column mappings are missing.")
        issues = result_obj.get("issues", []) if isinstance(result_obj, dict) else []
        for issue in issues:
            ds_name = issue.get("dataset", "Unknown")
            missing_fields = issue.get("missing", [])
            st.warning(f"**{ds_name}**: Missing mappings for: {', '.join(missing_fields)}")
        if st.button("← Back to Mapping"):
            st.session_state["activation_step"] = "MAPPING"
            st.session_state["activation_dataset_idx"] = 0
            st.rerun()
    elif status in ("SUCCESS", "PARTIAL"):
        st.success("Consumer data activated successfully!")
        set_setting(session, "HAS_CONSUMER_CONFIGURATION", "TRUE")

        # Show details
        if isinstance(result_obj, dict):
            rebuilt = result_obj.get("datasets_rebuilt", [])
            failed = result_obj.get("datasets_failed", [])
            if rebuilt:
                st.caption(f"Datasets activated: {', '.join(rebuilt)}")
            if failed:
                for f in failed:
                    st.warning(f"Failed: {f.get('dataset', '?')} — {f.get('error', 'Unknown')[:200]}")

        # Transition to terminal COMPLETE state
        st.session_state["activation_step"] = "COMPLETE"
        st.rerun()
    else:
        st.error("Activation did not complete successfully.")
        if isinstance(result_obj, dict):
            failed = result_obj.get("datasets_failed", [])
            for f in failed:
                st.warning(f"Failed: {f.get('dataset', '?')} — {f.get('error', 'Unknown')[:200]}")
        if st.button("← Back to Preview"):
            st.session_state["activation_step"] = "PREVIEW"
            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# COMPLETE (terminal state)
# ─────────────────────────────────────────────────────────────────────────────

def _step_complete(session):
    """Terminal activation state. Pipeline completed. User can launch dashboard."""
    st.markdown("### Activation Complete")
    st.success("Your data has been activated and the ASCEND analytics pipeline has finished processing.")
    st.caption("Feature Engineering, ML Predictions, Gold Layer, and AI Agents are ready.")

    if st.button("Launch Dashboard →", type="primary", use_container_width=True):
        # Clean all onboarding session state — activation is done
        for key in ["activation_step", "activation_dataset_idx", "onboarding_stage",
                    "data_source", "registry_datasets", "onboarding_session",
                    "auto_map_results"]:
            st.session_state.pop(key, None)
        st.session_state["page"] = "dashboard"
        st.rerun()
