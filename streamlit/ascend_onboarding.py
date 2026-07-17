# ASCEND Unified Consumer Onboarding — source-agnostic framework
# Co-authored with CoCo
"""
Unified onboarding orchestrator. Three ingestion methods share one pipeline:
  1. Snowflake Tables (working)
  2. Snowflake Stage — Internal or External (implementing)
  3. File Upload (future-ready)

Architecture:
  Source Selection → Discovery → Inference → Review → Materialize → Auto Map → Activation

  Only discovery/materialization differs by source.
  Everything after materialization is identical regardless of source.

  All dataset definitions come from CONFIG.DATASET_REGISTRY.
  All field definitions come from CONFIG.FIELD_REGISTRY.
  Discovery returns List[DiscoveredAsset].
  Inference scores assets against FIELD_REGISTRY using business-key-driven matching.
  Materialization calls CONFIG.MATERIALIZE_DATASET (single SQL dispatcher).
  Mapping reuses ascend_mapping.py (auto_map, save_mappings).
  Activation reuses ascend_activation.py (validate, preview, apply).
"""

import streamlit as st
import json
from config_service import set_setting, log_telemetry_error
from ascend_activation import render_activation_flow
from ascend_mapping import (
    auto_map, discover_columns, load_logical_fields, save_mappings,
    HIGH_CONFIDENCE,
)
from data_source import (
    DataSource, DatasetRef,
    SOURCE_TYPE_TABLES, SOURCE_TYPE_STAGE, SOURCE_TYPE_UPLOAD,
    SUPPORTED_SOURCE_TYPES,
    DiscoveredAsset, DatasetSuggestion, OnboardingSession,
    CONFIDENCE_AUTO_ASSIGN, CONFIDENCE_SUGGEST,
    discover_assets, infer_dataset_assignments, materialize_dataset,
    load_bindable_datasets, get_file_extension, is_supported_format,
)


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

def render_consumer_setup(session):
    """Unified onboarding orchestrator — single entry point for all sources."""
    _render_header()

    # Load datasets from registry
    if "registry_datasets" not in st.session_state:
        st.session_state["registry_datasets"] = load_bindable_datasets(session)

    datasets = st.session_state["registry_datasets"]
    if not datasets:
        st.error("No datasets configured. Please reinstall the application.")
        st.stop()

    # Back to Home
    if st.button("← Home", key="consumer_back_home"):
        st.session_state["page"] = "home"
        st.rerun()

    # Get or create OnboardingSession
    obs = _get_session()

    # Check if we've entered the activation flow
    if obs.step == "activation" or st.session_state.get("onboarding_stage") == "activation":
        render_activation_flow(session)
        st.stop()

    # Step router
    if obs.step == "source":
        _step_source_selection(session, obs, datasets)
    elif obs.step == "discover":
        _step_discover(session, obs, datasets)
    elif obs.step == "review":
        _step_smart_review(session, obs, datasets)
    elif obs.step == "materialize":
        _step_materialize(session, obs, datasets)
    elif obs.step == "auto_map":
        _step_auto_map(session, obs, datasets)

    st.stop()


# ═══════════════════════════════════════════════════════════════════════════════
# SESSION MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

def _get_session() -> OnboardingSession:
    """Get or create the OnboardingSession from st.session_state."""
    if "onboarding_session" not in st.session_state:
        st.session_state["onboarding_session"] = OnboardingSession()
    return st.session_state["onboarding_session"]


def _save_session(obs: OnboardingSession):
    """Persist the session back to st.session_state."""
    st.session_state["onboarding_session"] = obs


def _advance(obs: OnboardingSession, step: str):
    """Advance to the next step and rerun."""
    obs.step = step
    _save_session(obs)
    st.rerun()


def _reset_session():
    """Reset onboarding session to start."""
    st.session_state.pop("onboarding_session", None)
    st.rerun()


# ═══════════════════════════════════════════════════════════════════════════════
# STEP 1: SOURCE SELECTION
# ═══════════════════════════════════════════════════════════════════════════════

def _step_source_selection(session, obs: OnboardingSession, datasets):
    """Select ingestion method. Each tab handles only source-specific discovery setup."""

    tab_tables, tab_stage = st.tabs([
        "Snowflake Tables", "Snowflake Stage"
    ])

    with tab_tables:
        _source_tables_tab(session, obs, datasets)

    with tab_stage:
        _source_stage_tab(session, obs)


def _source_tables_tab(session, obs: OnboardingSession, datasets):
    """Tables source: select database/schema, discover tables."""
    st.markdown("""
    <div style="font-size:0.84rem;color:#64748b;margin-bottom:16px;">
        Select tables that ASCEND has been granted access to.
        Only tables visible to the application are shown.
    </div>
    """, unsafe_allow_html=True)

    databases = _show_databases(session)
    if not databases:
        _render_no_access_message("databases", "tables")
        return

    col1, col2 = st.columns(2)
    with col1:
        db_options = ["— Select database —"] + databases
        selected_db = st.selectbox("Database", options=db_options, key="tbl_db_select")
        if selected_db == "— Select database —":
            selected_db = ""
    with col2:
        schemas = _show_schemas(session, selected_db) if selected_db else []
        schema_options = ["— Select schema —"] + schemas if schemas else ["— Select database first —"]
        selected_schema = st.selectbox("Schema", options=schema_options, key="tbl_schema_select")
        if selected_schema.startswith("—"):
            selected_schema = ""

    if not selected_db or not selected_schema:
        st.caption("Select a database and schema to browse tables.")
        return

    tables = _show_tables(session, selected_db, selected_schema)
    if not tables:
        st.info(f"No accessible tables in `{selected_db}.{selected_schema}`. Verify SELECT grants are applied.")
        return

    st.markdown(f"**Found {len(tables)} table(s)** in `{selected_db}.{selected_schema}`")

    if st.button("Discover & Analyze Tables →", type="primary", use_container_width=True, key="tbl_discover_btn"):
        obs.source_type = "TABLE"
        obs.database = selected_db
        obs.schema = selected_schema
        # Store table names for discovery step
        obs.metadata = {"tables": tables}
        _save_session(obs)
        _advance(obs, "discover")


def _source_stage_tab(session, obs: OnboardingSession):
    """Stage source: select database/schema/stage."""
    st.markdown("""
    <div style="font-size:0.84rem;color:#64748b;margin-bottom:16px;">
        Select a Snowflake Stage that ASCEND has been granted access to.
        Supports Internal and External stages with CSV or Parquet files.
    </div>
    """, unsafe_allow_html=True)

    databases = _show_databases(session)
    if not databases:
        _render_no_access_message("databases", "stage")
        return

    col1, col2, col3 = st.columns(3)
    with col1:
        db_options = ["— Select database —"] + databases
        selected_db = st.selectbox("Database", options=db_options, key="stg_db_select")
        if selected_db == "— Select database —":
            selected_db = ""
    with col2:
        schemas = _show_schemas(session, selected_db) if selected_db else []
        schema_options = ["— Select schema —"] + schemas if schemas else ["— Select database first —"]
        selected_schema = st.selectbox("Schema", options=schema_options, key="stg_schema_select")
        if selected_schema.startswith("—"):
            selected_schema = ""
    with col3:
        stages = _show_stages(session, selected_db, selected_schema) if (selected_db and selected_schema) else []
        stage_options = ["— Select stage —"] + stages if stages else ["— Select schema first —"]
        selected_stage = st.selectbox("Stage", options=stage_options, key="stg_stage_select")
        if selected_stage.startswith("—"):
            selected_stage = ""

    if selected_db and selected_schema and selected_stage:
        full_path = f"{selected_db}.{selected_schema}.{selected_stage}"
        st.caption(f"Will connect to: `@{full_path}`")

        if st.button("Discover Stage Files →", type="primary", use_container_width=True, key="stg_discover_btn"):
            with st.spinner("Validating stage access..."):
                try:
                    rows = session.sql(f"LIST @{full_path}").collect()
                    if not rows:
                        st.warning("Stage is accessible but contains no files. Upload CSV or Parquet files first.")
                        return
                    obs.source_type = "STAGE"
                    obs.stage_path = full_path
                    _save_session(obs)
                    _advance(obs, "discover")
                except Exception as e:
                    log_telemetry_error(session, "STAGE_VALIDATE", str(e))
                    st.error(f"Cannot read stage. Verify READ access is granted on `@{full_path}`.")
    else:
        st.caption("Select database, schema, and stage to connect.")



# ═══════════════════════════════════════════════════════════════════════════════
# STEP 2: DISCOVERY
# ═══════════════════════════════════════════════════════════════════════════════

def _step_discover(session, obs: OnboardingSession, datasets):
    """Source-specific discovery → produces List[DiscoveredAsset]."""
    st.markdown("#### Discovering Your Data")

    if obs.source_type == "TABLE":
        _discover_tables(session, obs)
    elif obs.source_type == "STAGE":
        _discover_stage(session, obs)
    else:
        st.error(f"Unknown source type: {obs.source_type}")
        return

    # If assets were discovered, advance to review
    if obs.discovered_assets:
        _advance(obs, "review")


def _discover_tables(session, obs: OnboardingSession):
    """Discover table assets — schema inference via SELECT LIMIT 0."""
    tables = obs.metadata.get("tables", [])

    with st.spinner(f"Analyzing {len(tables)} table(s)..."):
        assets = discover_assets(
            session,
            source_type="TABLE",
            database=obs.database,
            schema=obs.schema,
            tables=tables,
        )
        obs.discovered_assets = assets
        _save_session(obs)


def _discover_stage(session, obs: OnboardingSession):
    """Discover stage file assets — LIST + INFER_SCHEMA."""
    with st.spinner(f"Scanning stage `@{obs.stage_path}`..."):
        # List files
        files = _list_stage_files(session, obs.stage_path)
        if files is None:
            st.error("Unable to list stage files.")
            return

        supported = [f for f in files if is_supported_format(f["name"])]
        if not supported:
            st.warning("No CSV or Parquet files found in your stage.")
            if st.button("← Back"):
                _reset_session()
            return

        st.info(f"Found {len(supported)} supported file(s). Inferring schemas...")

        assets = discover_assets(
            session,
            source_type="STAGE",
            stage_path=obs.stage_path,
            files=supported,
        )
        obs.discovered_assets = assets
        _save_session(obs)




# ═══════════════════════════════════════════════════════════════════════════════
# STEP 3: SMART REVIEW (shared — all sources)
# ═══════════════════════════════════════════════════════════════════════════════

def _step_smart_review(session, obs: OnboardingSession, datasets):
    """Show inferred dataset assignments. User confirms or overrides."""
    st.markdown("#### Smart Dataset Assignment")

    # Run inference if not already done
    if not obs.suggestions:
        with st.spinner("Analyzing columns and inferring datasets..."):
            obs.suggestions = infer_dataset_assignments(session, obs.discovered_assets)
            _save_session(obs)

    if not obs.suggestions:
        st.warning("Could not infer dataset assignments. Please go back and check your data.")
        if st.button("← Back to Source Selection"):
            _reset_session()
        return

    # Get available dataset IDs
    available_datasets = [ds["id"] for ds in datasets]
    dataset_labels = {ds["id"]: ds["label"] for ds in datasets}

    # Track assignments: {dataset_id: [assets]}
    assignments: dict = {}
    override_keys = []

    st.markdown("""
    <div style="font-size:0.82rem;color:#64748b;margin-bottom:12px;">
        ASCEND analyzed your data columns and inferred which dataset each asset belongs to.
        Review the suggestions below. Override any incorrect assignments.
    </div>
    """, unsafe_allow_html=True)

    for i, suggestion in enumerate(obs.suggestions):
        asset = suggestion.asset
        conf = suggestion.confidence
        inferred_id = suggestion.dataset_id

        # Confidence badge
        if conf >= CONFIDENCE_AUTO_ASSIGN:
            badge_color = "#059669"
            badge_icon = "✓"
        elif conf >= CONFIDENCE_SUGGEST:
            badge_color = "#d97706"
            badge_icon = "?"
        else:
            badge_color = "#dc2626"
            badge_icon = "⚠"

        col1, col2, col3, col4 = st.columns([3, 2.5, 0.7, 0.8])

        with col1:
            size_str = f" · {_format_size(asset.size_bytes)}" if asset.size_bytes else ""
            row_str = f" · {asset.row_count:,} rows" if asset.row_count else ""
            st.markdown(f"**{asset.name}**")
            col_info = f"{len(asset.columns)} columns" if asset.columns else "no columns detected"
            st.caption(f"{asset.source_type}{size_str}{row_str} · {col_info}")
            # Show warning for files with schema inference issues
            warning = asset.metadata.get("warning")
            if warning:
                st.caption(f"⚠ {warning}")

        with col2:
            # Show override dropdown, preselected to inferred dataset
            # If user previously removed this asset, default to Skip
            options = ["— Skip —"] + available_datasets
            if i in obs.removed_indices:
                default_idx = 0  # "— Skip —"
            elif inferred_id in available_datasets:
                default_idx = options.index(inferred_id)
            else:
                default_idx = 0

            selected = st.selectbox(
                f"Dataset for {asset.name}",
                options=options,
                index=default_idx,
                key=f"review_assign_{i}",
                format_func=lambda x: dataset_labels.get(x, x) if x != "— Skip —" else "— Skip —",
                label_visibility="collapsed",
            )
            override_keys.append((i, selected))

        with col3:
            st.markdown(
                f"<span style='color:{badge_color};font-size:0.82rem;font-weight:600;'>"
                f"{badge_icon} {conf:.0%}</span>",
                unsafe_allow_html=True,
            )

        with col4:
            if i not in obs.removed_indices:
                if st.button("🗑", key=f"review_remove_{i}", help="Remove this asset from onboarding"):
                    obs.removed_indices.append(i)
                    _save_session(obs)
                    st.rerun()

    # Build confirmed assignments from user selections
    for i, selected in override_keys:
        if selected != "— Skip —":
            asset = obs.suggestions[i].asset
            assignments.setdefault(selected, []).append(asset)

    # Show multi-file merge info
    for did, asset_list in assignments.items():
        if len(asset_list) > 1:
            names = ", ".join(a.name for a in asset_list)
            st.info(f"**{dataset_labels.get(did, did)}**: {len(asset_list)} files will be merged ({names})")

    # Check required datasets
    required_ds = [ds for ds in datasets if ds["required"]]
    missing = [ds["label"] for ds in required_ds if ds["id"] not in assignments]
    if missing:
        st.warning(f"Required datasets not assigned: {', '.join(missing)}")

    col_back, col_next = st.columns(2)
    with col_back:
        if st.button("← Back", use_container_width=True, key="review_back"):
            _reset_session()
    with col_next:
        if st.button("Materialize →", type="primary", use_container_width=True,
                     disabled=bool(missing), key="review_confirm"):
            obs.confirmed = {did: assets for did, assets in assignments.items()}
            _save_session(obs)
            _advance(obs, "materialize")


# ═══════════════════════════════════════════════════════════════════════════════
# STEP 4: MATERIALIZE (shared — dispatches to SQL)
# ═══════════════════════════════════════════════════════════════════════════════

def _step_materialize(session, obs: OnboardingSession, datasets):
    """
    Source-aware materialization dispatcher.
    
    TABLE: Preserves the proven flow — calls SAVE_DATA_SOURCE() directly.
           RAW_TABLE points at the customer's table FQN. No intermediate copy.
    STAGE/UPLOAD: Materializes into DATA.RAW_<DATASET> via MATERIALIZE_DATASET().
    """
    st.markdown("#### Connecting Your Data")

    results = {}
    total = len(obs.confirmed)
    progress = st.progress(0)

    for idx, (dataset_id, assets) in enumerate(obs.confirmed.items()):
        label = next((ds["label"] for ds in datasets if ds["id"] == dataset_id), dataset_id)

        with st.spinner(f"Loading {label}..."):
            if obs.source_type == "TABLE":
                # ── TABLES: preserve existing proven flow ──
                # Call SAVE_DATA_SOURCE exactly as the old working implementation.
                # RAW_TABLE = customer table FQN. No intermediate CTAS.
                asset = assets[0]  # Tables: one asset per dataset
                table_fqn = asset.source_ref
                result = _materialize_table_source(session, dataset_id, table_fqn)
            else:
                # ── STAGE / UPLOAD: materialize into DATA.RAW_<DATASET> ──
                sources = []
                for asset in assets:
                    source_entry = {"location": asset.source_ref, "format": asset.file_format}
                    if asset.metadata.get("stage_path"):
                        source_entry["stage_path"] = asset.metadata["stage_path"]
                    sources.append(source_entry)

                result = materialize_dataset(
                    session,
                    dataset_id=dataset_id,
                    source_type=obs.source_type,
                    sources=sources,
                    batch_id=obs.batch_id,
                )

            results[dataset_id] = result

        progress.progress((idx + 1) / total)

    # Display results
    st.markdown("---")
    all_success = True
    for dataset_id, result in results.items():
        label = next((ds["label"] for ds in datasets if ds["id"] == dataset_id), dataset_id)
        if result.get("status") == "SUCCESS":
            row_count = result.get("row_count", 0)
            if row_count:
                st.success(f"  {label} — {row_count:,} rows loaded")
            else:
                st.success(f"  {label} — Connected")
        else:
            all_success = False
            error = result.get("error", "Unknown error")
            st.error(f"  {label} — Failed: {error[:300]}")

    obs.materialized = results
    _save_session(obs)

    if all_success:
        _advance(obs, "auto_map")
    else:
        st.error("Some datasets failed to materialize. Stale data will NOT be used downstream. "
                 "Please fix the issue and retry.")
        st.caption("Common causes: stage not accessible, file format mismatch, or permission issues.")
        if st.button("Retry Failed", type="primary", key="mat_retry"):
            _advance(obs, "materialize")


def _materialize_table_source(session, dataset_id: str, table_fqn: str) -> dict:
    """
    TABLE materialization — preserves the EXACT existing proven flow.
    Calls CONFIG.SAVE_DATA_SOURCE() which:
      - Sets DATA_SOURCE_STATUS.RAW_TABLE = customer table FQN
      - Sets CURRENT_MODE = 'CONSUMER'
      - Updates DATASET_REGISTRY
    Silver pipeline then reads directly from the customer table.
    No intermediate DATA.RAW_<DATASET> is created.
    """
    try:
        esc_did = dataset_id.replace("'", "''")
        esc_fqn = table_fqn.replace("'", "''")
        rows = session.sql(
            f"CALL CONFIG.SAVE_DATA_SOURCE('{esc_did}', 'TABLE', '{esc_fqn}')"
        ).collect()

        # Parse result
        if rows:
            import json
            raw = rows[0][0]
            if isinstance(raw, str):
                result = json.loads(raw)
            elif hasattr(raw, 'as_dict'):
                result = raw.as_dict()
            else:
                result = {"status": "SUCCESS", "dataset_id": dataset_id, "raw_table": table_fqn}
        else:
            result = {"status": "SUCCESS", "dataset_id": dataset_id, "raw_table": table_fqn}

        # Ensure raw_table is in the result for downstream use
        if "raw_table" not in result:
            result["raw_table"] = table_fqn

        return result

    except Exception as e:
        return {"status": "ERROR", "error": str(e)[:500], "dataset_id": dataset_id}


# ═══════════════════════════════════════════════════════════════════════════════
# STEP 5: AUTO COLUMN MAPPING (shared — reuses ascend_mapping.py)
# ═══════════════════════════════════════════════════════════════════════════════

def _step_auto_map(session, obs: OnboardingSession, datasets):
    """Automatically map columns using FIELD_REGISTRY. Show summary."""
    st.markdown("#### Auto Column Mapping")

    mapping_results = {}

    for dataset_id, result in obs.materialized.items():
        if result.get("status") != "SUCCESS":
            continue

        raw_table = result.get("raw_table", f"DATA.RAW_{dataset_id.upper()}")
        label = next((ds["label"] for ds in datasets if ds["id"] == dataset_id), dataset_id)

        # Discover columns from materialized table
        source_columns = discover_columns(session, raw_table)
        logical_fields = load_logical_fields(session, dataset_id)

        if not source_columns or not logical_fields:
            mapping_results[dataset_id] = {
                "total": len(logical_fields),
                "mapped": 0,
                "unmapped_fields": [f.field_name for f in logical_fields],
            }
            continue

        # Run auto_map
        suggestions = auto_map(logical_fields, source_columns)

        # Save high-confidence mappings automatically
        auto_mappings = {}
        unmapped = []
        for s in suggestions:
            if s.preselected and s.source_column:
                auto_mappings[s.field_name] = s.source_column
            elif s.source_column and s.confidence >= HIGH_CONFIDENCE:
                auto_mappings[s.field_name] = s.source_column
            else:
                unmapped.append(s.field_name)

        # Save to COLUMN_MAPPINGS
        if auto_mappings:
            save_mappings(session, dataset_id, auto_mappings)

        mapping_results[dataset_id] = {
            "total": len(logical_fields),
            "mapped": len(auto_mappings),
            "unmapped_fields": unmapped,
        }

    obs.mapping_results = mapping_results
    _save_session(obs)

    # Display summary
    all_fully_mapped = True
    for dataset_id, mr in mapping_results.items():
        label = next((ds["label"] for ds in datasets if ds["id"] == dataset_id), dataset_id)
        total = mr["total"]
        mapped = mr["mapped"]

        if mapped == total:
            st.success(f"✓ **{label}** — {mapped}/{total} fields mapped automatically")
        elif mapped > 0:
            all_fully_mapped = False
            st.warning(f"  **{label}** — {mapped}/{total} fields mapped. "
                       f"Missing: {', '.join(mr['unmapped_fields'][:5])}")
        else:
            all_fully_mapped = False
            st.error(f"  **{label}** — No fields could be auto-mapped")

    st.markdown("---")

    # Store auto_map results for the activation flow's smart-mapping shortcut
    st.session_state["auto_map_results"] = mapping_results

    st.caption("Any missing or automatically mapped fields can still be reviewed and changed before activation.")

    if st.button("Review & Activate →", type="primary", use_container_width=True, key="automap_continue"):
        # Build DataSource for activation flow compatibility
        data_source = DataSource(source_type=obs.source_type)
        for dataset_id, result in obs.materialized.items():
            if result.get("status") == "SUCCESS":
                ds_info = next((ds for ds in datasets if ds["id"] == dataset_id), None)
                data_source.datasets[dataset_id] = DatasetRef(
                    dataset_id=dataset_id,
                    label=ds_info["label"] if ds_info else dataset_id,
                    required=ds_info["required"] if ds_info else False,
                    raw_table=result.get("raw_table", f"DATA.RAW_{dataset_id.upper()}"),
                )

        st.session_state["data_source"] = data_source
        st.session_state["onboarding_stage"] = "activation"
        obs.step = "activation"
        _save_session(obs)
        st.rerun()


# ═══════════════════════════════════════════════════════════════════════════════
# DISCOVERY HELPERS (preserved from original — used by adapters)
# ═══════════════════════════════════════════════════════════════════════════════

def _show_databases(session) -> list:
    """Return list of database names accessible to the app."""
    try:
        rows = session.sql("SHOW DATABASES").collect()
        if rows:
            names = _extract_names(rows)
            app_db = _get_current_db(session)
            names = [n for n in names if n != app_db]
            if names:
                return sorted(names)
    except Exception:
        pass

    # Fallback: parse grants
    try:
        app_name = _get_current_db(session)
        grant_rows = session.sql(f"SHOW GRANTS TO APPLICATION {app_name}").collect()
        dbs = set()
        for r in grant_rows:
            row_dict = r.as_dict() if hasattr(r, 'as_dict') else {}
            privilege = _get_col(r, row_dict, "privilege", 1)
            granted_on = _get_col(r, row_dict, "granted_on", 2)
            name = _get_col(r, row_dict, "name", 3)
            if granted_on == "DATABASE" and privilege == "USAGE" and name:
                dbs.add(name)
        if dbs:
            return sorted(dbs)
    except Exception:
        pass

    return []


def _show_schemas(session, database: str) -> list:
    """Return list of schema names in a database."""
    try:
        rows = session.sql(f'SHOW SCHEMAS IN DATABASE "{database}"').collect()
        names = _extract_names(rows)
        filtered = [n for n in names if n not in ("INFORMATION_SCHEMA",)]
        if filtered:
            return sorted(filtered)
    except Exception:
        pass

    try:
        rows = session.sql(f"""
            SELECT SCHEMA_NAME FROM "{database}".INFORMATION_SCHEMA.SCHEMATA
            WHERE SCHEMA_NAME != 'INFORMATION_SCHEMA'
            ORDER BY SCHEMA_NAME
        """).collect()
        names = [str(r[0]) for r in rows if r[0]]
        if names:
            return sorted(names)
    except Exception:
        pass

    try:
        app_name = _get_current_db(session)
        grant_rows = session.sql(f"SHOW GRANTS TO APPLICATION {app_name}").collect()
        schemas = set()
        for r in grant_rows:
            row_dict = r.as_dict() if hasattr(r, 'as_dict') else {}
            privilege = _get_col(r, row_dict, "privilege", 1)
            granted_on = _get_col(r, row_dict, "granted_on", 2)
            name = _get_col(r, row_dict, "name", 3)
            if granted_on == "SCHEMA" and privilege == "USAGE" and name:
                parts = name.split(".")
                if len(parts) >= 2 and parts[0] == database:
                    schemas.add(parts[1])
        if schemas:
            return sorted(schemas)
    except Exception:
        pass

    return []


def _show_stages(session, database: str, schema: str) -> list:
    """Return list of stage names in a schema."""
    try:
        rows = session.sql(f'SHOW STAGES IN SCHEMA "{database}"."{schema}"').collect()
        return sorted(_extract_names(rows))
    except Exception:
        pass

    try:
        app_name = _get_current_db(session)
        grant_rows = session.sql(f"SHOW GRANTS TO APPLICATION {app_name}").collect()
        stages = set()
        for r in grant_rows:
            row_dict = r.as_dict() if hasattr(r, 'as_dict') else {}
            privilege = _get_col(r, row_dict, "privilege", 1)
            granted_on = _get_col(r, row_dict, "granted_on", 2)
            name = _get_col(r, row_dict, "name", 3)
            if granted_on == "STAGE" and privilege == "READ" and name:
                parts = name.split(".")
                if len(parts) >= 3 and parts[0] == database and parts[1] == schema:
                    stages.add(parts[2])
        if stages:
            return sorted(stages)
    except Exception:
        pass

    return []


def _show_tables(session, database: str, schema: str) -> list:
    """Return list of table names in a schema."""
    try:
        rows = session.sql(f'SHOW TABLES IN SCHEMA "{database}"."{schema}"').collect()
        return sorted(_extract_names(rows))
    except Exception:
        pass

    try:
        app_name = _get_current_db(session)
        grant_rows = session.sql(f"SHOW GRANTS TO APPLICATION {app_name}").collect()
        tables = set()
        for r in grant_rows:
            row_dict = r.as_dict() if hasattr(r, 'as_dict') else {}
            privilege = _get_col(r, row_dict, "privilege", 1)
            granted_on = _get_col(r, row_dict, "granted_on", 2)
            name = _get_col(r, row_dict, "name", 3)
            if granted_on == "TABLE" and privilege == "SELECT" and name:
                parts = name.split(".")
                if len(parts) >= 3 and parts[0] == database and parts[1] == schema:
                    tables.add(parts[2])
        if tables:
            return sorted(tables)
    except Exception:
        pass

    return []


def _list_stage_files(session, stage_path: str):
    """List files from stage. Returns list of dicts or None."""
    cache_key = f"stage_files_{stage_path}"
    if cache_key in st.session_state:
        return st.session_state[cache_key]

    try:
        rows = session.sql(f"LIST @{stage_path}").collect()
    except Exception as e:
        log_telemetry_error(session, "STAGE_LIST", str(e))
        return None

    files = []
    for row in rows:
        row_dict = row.as_dict() if hasattr(row, 'as_dict') else {}
        raw_name = row_dict.get("name", str(row[0])) if row_dict else str(row[0])
        size = int(row_dict.get("size", row[1] if len(row) > 1 else 0))

        display_name = raw_name.split("/")[-1] if "/" in raw_name else raw_name

        # Extract relative_path correctly for both internal and external stages
        if raw_name.startswith(("s3://", "azure://", "gcs://", "https://")):
            # External stage: LIST returns full URL (e.g., s3://bucket/path/file.csv)
            # Strip protocol + bucket/container to get relative path
            parts = raw_name.split("/", 3)
            relative_path = parts[3] if len(parts) > 3 else display_name
        else:
            # Internal stage: LIST returns stage_name/path/file.csv
            # Strip the first segment (stage identifier)
            relative_path = "/".join(raw_name.split("/")[1:]) if "/" in raw_name else raw_name

        if not display_name or (size == 0 and "." not in display_name):
            continue
        files.append({
            "name": display_name,
            "relative_path": relative_path,
            "full_path": raw_name,
            "size": size
        })

    st.session_state[cache_key] = files
    return files


# ═══════════════════════════════════════════════════════════════════════════════
# UTILITIES
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_names(rows) -> list:
    """Extract 'name' from SHOW command results using multiple access methods."""
    names = []
    for r in rows:
        name = None
        if hasattr(r, 'as_dict'):
            rd = r.as_dict()
            name = rd.get("name") or rd.get("NAME") or rd.get("Name")
        if not name:
            try:
                name = str(r[1]) if len(r) > 1 else None
            except Exception:
                pass
        if name:
            names.append(name)
    return names


def _get_col(row, row_dict, key: str, index: int) -> str:
    """Get column value from row using dict key or positional index."""
    val = row_dict.get(key) or row_dict.get(key.upper()) or row_dict.get(key.lower())
    if val:
        return str(val)
    try:
        return str(row[index]) if len(row) > index else ""
    except Exception:
        return ""


def _get_current_db(session) -> str:
    """Get current database (app name)."""
    try:
        rows = session.sql("SELECT CURRENT_DATABASE() AS DB").collect()
        return rows[0]["DB"] if rows else ""
    except Exception:
        return ""


def _format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"


def _render_no_access_message(object_type: str, purpose: str):
    """Show message when no objects are discoverable."""
    st.markdown(f"""
    <div style="padding:20px;background:#fef9c3;border-radius:12px;border:1px solid #fde047;margin:12px 0;">
        <div style="font-size:0.92rem;font-weight:600;color:#854d0e;margin-bottom:8px;">
            No Accessible {object_type.title()}
        </div>
        <div style="font-size:0.82rem;color:#92400e;line-height:1.6;">
            ASCEND cannot discover any {object_type} to browse. Please ensure the required
            grants have been applied before opening the application.<br><br>
            See the <b>Installation Guide</b> for the required SQL commands.
        </div>
    </div>
    """, unsafe_allow_html=True)


def _render_header():
    st.markdown("""
    <div style="max-width:700px;margin:24px auto;display:flex;align-items:center;gap:14px;">
        <div style="width:44px;height:44px;border-radius:12px;background:linear-gradient(135deg,#1d4ed8,#06b6d4);
                    display:flex;align-items:center;justify-content:center;box-shadow:0 4px 12px rgba(29,78,216,0.25);">
            <span style="font-size:18px;color:#fff;font-weight:800;">A</span>
        </div>
        <div>
            <div style="font-size:1.4rem;font-weight:700;color:#0f172a;">ASCEND</div>
            <div style="font-size:0.8rem;color:#64748b;">Consumer Data</div>
        </div>
    </div>
    """, unsafe_allow_html=True)
