# ASCEND Stage Access proof of concept — validates direct stage access without REFERENCE()
# Co-authored with CoCo
"""
Isolated experimental module proving that a Native App can:
1. Accept a fully-qualified stage path from the consumer
2. Execute LIST @stage using direct grants (no REFERENCE)
3. Display discovered CSV/Parquet files
4. Infer schema from a selected file
5. Materialize a RAW table via CREATE TABLE AS SELECT

This module is standalone. It does not modify existing onboarding,
activation, mapping, validation, or preview flows.

Prerequisite grants (consumer must run):
  GRANT USAGE ON DATABASE <db> TO APPLICATION <app_name>;
  GRANT USAGE ON SCHEMA <db>.<schema> TO APPLICATION <app_name>;
  GRANT READ ON STAGE <db>.<schema>.<stage> TO APPLICATION <app_name>;
"""

import streamlit as st
from config_service import log_telemetry_error


SUPPORTED_EXTENSIONS = {"csv", "parquet"}


def render_stage_proof(session):
    """Render the Stage Access proof of concept page."""
    _render_header()

    # Back to Home
    if st.button("← Home", key="stage_proof_back"):
        st.session_state["page"] = "home"
        st.rerun()

    # Step 1: Stage path input
    stage_path = _render_stage_input()
    if not stage_path:
        return

    # Step 2: Validate & list files
    files = _render_validation(session, stage_path)
    if not files:
        return

    # Step 3: File selection & schema discovery
    selected_file = _render_file_list(files)
    if not selected_file:
        return

    # Step 4: Schema preview
    schema = _render_schema_discovery(session, stage_path, selected_file)
    if not schema:
        return

    # Step 5: Materialization proof
    _render_materialization(session, stage_path, selected_file)


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1: STAGE INPUT
# ─────────────────────────────────────────────────────────────────────────────

def _render_stage_input() -> str:
    """Render stage path input. Returns normalized path or empty string."""
    st.markdown("""
    <div style="max-width:640px;margin:0 auto 16px auto;">
        <div style="font-size:1.1rem;font-weight:600;color:#0f172a;margin-bottom:6px;">
            Stage Access Proof of Concept
        </div>
        <div style="font-size:0.84rem;color:#64748b;line-height:1.6;">
            Enter the fully-qualified path to your Snowflake Stage.
            ASCEND will verify access and list available files.
        </div>
    </div>
    """, unsafe_allow_html=True)

    raw_path = st.text_input(
        "Stage Path",
        placeholder="MY_DB.MY_SCHEMA.MY_STAGE",
        help="Fully qualified: DATABASE.SCHEMA.STAGE (with or without @ prefix)",
        key="stage_proof_path"
    )

    if not raw_path:
        st.caption("Example: `MY_DB.RAW.STAGE_FILES` or `@MY_DB.RAW.STAGE_FILES`")
        return ""

    # Normalize: strip @, whitespace
    normalized = raw_path.strip().lstrip("@").strip()
    return normalized


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2: VALIDATION & FILE LISTING
# ─────────────────────────────────────────────────────────────────────────────

def _render_validation(session, stage_path: str) -> list:
    """Validate stage access and return file list. Returns empty list on failure."""

    if "stage_proof_files" in st.session_state and st.session_state.get("stage_proof_validated_path") == stage_path:
        return st.session_state["stage_proof_files"]

    if st.button("Validate Stage Access", type="primary", key="stage_proof_validate"):
        with st.spinner("Checking stage access..."):
            files = _execute_list(session, stage_path)
            if files is not None:
                st.session_state["stage_proof_files"] = files
                st.session_state["stage_proof_validated_path"] = stage_path
                st.rerun()
        return []

    return st.session_state.get("stage_proof_files", [])


def _execute_list(session, stage_path: str):
    """Execute LIST @stage. Returns file list or None on failure (displays error)."""
    try:
        rows = session.sql(f"LIST @{stage_path}").collect()
    except Exception as e:
        _handle_list_error(stage_path, str(e))
        return None

    if not rows:
        st.warning("Stage is accessible but contains no files.")
        return []

    # Parse LIST results
    files = []
    for row in rows:
        row_dict = row.as_dict() if hasattr(row, 'as_dict') else {}
        raw_name = row_dict.get("name", str(row[0])) if row_dict else str(row[0])
        size = int(row_dict.get("size", row[1] if len(row) > 1 else 0))
        md5 = row_dict.get("md5", str(row[2]) if len(row) > 2 else "") if row_dict else ""
        last_modified = row_dict.get("last_modified", str(row[3]) if len(row) > 3 else "") if row_dict else ""

        # Extract filename from full path
        filename = raw_name.split("/")[-1] if "/" in raw_name else raw_name
        if not filename:
            continue

        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

        files.append({
            "name": filename,
            "full_path": raw_name,
            "extension": ext,
            "size": size,
            "last_modified": last_modified,
        })

    # Filter to supported formats
    supported = [f for f in files if f["extension"] in SUPPORTED_EXTENSIONS]
    unsupported = [f for f in files if f["extension"] not in SUPPORTED_EXTENSIONS and f["extension"]]

    if not supported:
        st.success("Stage access verified.")
        if unsupported:
            st.warning(
                f"No CSV or Parquet files found. "
                f"Found {len(unsupported)} file(s) in unsupported formats: "
                f"{', '.join(set(f['extension'] for f in unsupported))}"
            )
        else:
            st.warning("Stage is empty or contains only directories.")
        return []

    st.success(f"Stage access verified. Found {len(supported)} supported file(s).")
    return supported


def _handle_list_error(stage_path: str, error_msg: str):
    """Display friendly error message with exact GRANT statements."""
    err_lower = error_msg.lower()

    # Parse stage path components
    parts = stage_path.split(".")
    if len(parts) == 3:
        db, schema, stage = parts
    elif len(parts) == 2:
        db, stage = parts[0], parts[1]
        schema = "PUBLIC"
    else:
        db, schema, stage = stage_path, "PUBLIC", stage_path

    # Determine the current app name
    app_name = "ASCEND_TEST_APP"  # Will be dynamic in production
    try:
        pass  # Could query CURRENT_DATABASE() but keep it simple for POC
    except Exception:
        pass

    if "does not exist" in err_lower or "not found" in err_lower or "object does not exist" in err_lower:
        st.error(f"Stage not found: `@{stage_path}`")
        st.markdown("""
        **Possible causes:**
        - The stage name is incorrect
        - The stage does not exist
        - The database or schema name is misspelled
        """)
    elif "access" in err_lower or "privilege" in err_lower or "denied" in err_lower or "insufficient" in err_lower:
        st.error("Access denied. The application does not have permission to read this stage.")
        st.markdown("**Run these SQL commands as ACCOUNTADMIN:**")
        st.code(f"""GRANT USAGE ON DATABASE {db} TO APPLICATION {app_name};
GRANT USAGE ON SCHEMA {db}.{schema} TO APPLICATION {app_name};
GRANT READ ON STAGE {db}.{schema}.{stage} TO APPLICATION {app_name};""", language="sql")
    else:
        st.error("Unable to access stage.")
        st.caption(f"Error: {error_msg[:300]}")
        st.markdown("**Ensure the following grants are in place:**")
        st.code(f"""GRANT USAGE ON DATABASE {db} TO APPLICATION {app_name};
GRANT USAGE ON SCHEMA {db}.{schema} TO APPLICATION {app_name};
GRANT READ ON STAGE {db}.{schema}.{stage} TO APPLICATION {app_name};""", language="sql")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3: FILE LIST DISPLAY
# ─────────────────────────────────────────────────────────────────────────────

def _render_file_list(files: list) -> dict:
    """Display file list and return selected file dict."""
    st.markdown("---")
    st.markdown("#### Discovered Files")

    # Display as a table
    import pandas as pd
    display_data = []
    for f in files:
        display_data.append({
            "Filename": f["name"],
            "Format": f["extension"].upper(),
            "Size": _format_size(f["size"]),
            "Modified": f["last_modified"][:19] if f["last_modified"] else "—",
        })

    st.dataframe(pd.DataFrame(display_data), use_container_width=True, hide_index=True)

    # File selector
    file_options = [f["name"] for f in files]
    selected_name = st.selectbox(
        "Select a file for schema discovery:",
        options=file_options,
        key="stage_proof_file_select"
    )

    selected = next((f for f in files if f["name"] == selected_name), None)
    return selected


# ─────────────────────────────────────────────────────────────────────────────
# STEP 4: SCHEMA DISCOVERY
# ─────────────────────────────────────────────────────────────────────────────

def _render_schema_discovery(session, stage_path: str, selected_file: dict) -> list:
    """Infer and display schema from selected file. Returns column list."""

    if "stage_proof_schema" in st.session_state and st.session_state.get("stage_proof_schema_file") == selected_file["name"]:
        schema = st.session_state["stage_proof_schema"]
        _display_schema(schema)
        return schema

    if st.button("Discover Schema", type="primary", key="stage_proof_discover"):
        with st.spinner(f"Inferring schema from {selected_file['name']}..."):
            schema = _infer_schema(session, stage_path, selected_file)
            if schema:
                st.session_state["stage_proof_schema"] = schema
                st.session_state["stage_proof_schema_file"] = selected_file["name"]
                st.rerun()
            return []

    schema = st.session_state.get("stage_proof_schema", [])
    if schema:
        _display_schema(schema)
    return schema


def _infer_schema(session, stage_path: str, file_info: dict) -> list:
    """Infer schema by reading 0 rows from the file. Returns list of {name, type}."""
    ext = file_info["extension"]
    full_path = file_info["full_path"]

    # Determine format
    if ext == "csv":
        format_name = "DATA.ASCEND_CSV_FORMAT"
    elif ext == "parquet":
        format_name = "DATA.ASCEND_PARQUET_FORMAT"
    else:
        st.error(f"Unsupported format: {ext}")
        return []

    # Build query — use the full_path from LIST which includes the stage prefix
    # LIST returns paths like "stage_name/path/file.ext" — we need @stage/path/file.ext
    # Since full_path from LIST includes the stage name, construct from stage_path + filename
    file_path = file_info["name"]

    try:
        df = session.sql(
            f"SELECT * FROM @{stage_path}/{file_path} "
            f"(FILE_FORMAT => '{format_name}') LIMIT 0"
        )
        columns = [
            {"name": f.name, "type": str(f.datatype)}
            for f in df.schema.fields
        ]
        return columns
    except Exception as e:
        log_telemetry_error(session, "STAGE_PROOF_SCHEMA", str(e))
        st.error(f"Schema inference failed: {str(e)[:200]}")
        return []


def _display_schema(schema: list):
    """Display discovered schema."""
    st.markdown("---")
    st.markdown(f"#### Schema Discovery — {len(schema)} columns")

    import pandas as pd
    schema_df = pd.DataFrame(schema)
    schema_df.columns = ["Column Name", "Detected Type"]
    st.dataframe(schema_df, use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# STEP 5: MATERIALIZATION
# ─────────────────────────────────────────────────────────────────────────────

def _render_materialization(session, stage_path: str, selected_file: dict):
    """Materialize the selected file into DATA.RAW_TEST."""
    st.markdown("---")
    st.markdown("#### Materialization Proof")
    st.caption("Create `DATA.RAW_TEST` from the selected file.")

    if st.button("Materialize →", type="primary", key="stage_proof_materialize"):
        ext = selected_file["extension"]
        format_name = "DATA.ASCEND_CSV_FORMAT" if ext == "csv" else "DATA.ASCEND_PARQUET_FORMAT"
        file_path = selected_file["name"]

        with st.spinner("Materializing..."):
            try:
                session.sql(f"""
                    CREATE OR REPLACE TABLE DATA.RAW_TEST AS
                    SELECT * FROM @{stage_path}/{file_path}
                    (FILE_FORMAT => '{format_name}')
                """).collect()

                # Verify
                count_rows = session.sql("SELECT COUNT(*) AS CNT FROM DATA.RAW_TEST").collect()
                row_count = count_rows[0]["CNT"] if count_rows else 0

                col_rows = session.sql("""
                    SELECT COUNT(*) AS CNT
                    FROM INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = 'DATA' AND TABLE_NAME = 'RAW_TEST'
                """).collect()
                col_count = col_rows[0]["CNT"] if col_rows else 0

                st.success(f"DATA.RAW_TEST created successfully!")
                c1, c2 = st.columns(2)
                with c1:
                    st.metric("Rows", f"{row_count:,}")
                with c2:
                    st.metric("Columns", col_count)

                # Show sample
                sample = session.sql("SELECT * FROM DATA.RAW_TEST LIMIT 5").to_pandas()
                if not sample.empty:
                    st.markdown("**Sample rows:**")
                    st.dataframe(sample, use_container_width=True, hide_index=True)

            except Exception as e:
                log_telemetry_error(session, "STAGE_PROOF_MATERIALIZE", str(e))
                st.error(f"Materialization failed: {str(e)[:300]}")


# ─────────────────────────────────────────────────────────────────────────────
# UTILITIES
# ─────────────────────────────────────────────────────────────────────────────

def _format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"


def _render_header():
    st.markdown("""
    <div style="max-width:700px;margin:24px auto;display:flex;align-items:center;gap:14px;">
        <div style="width:44px;height:44px;border-radius:12px;background:linear-gradient(135deg,#1d4ed8,#06b6d4);
                    display:flex;align-items:center;justify-content:center;box-shadow:0 4px 12px rgba(29,78,216,0.25);">
            <span style="font-size:18px;color:#fff;font-weight:800;">A</span>
        </div>
        <div>
            <div style="font-size:1.4rem;font-weight:700;color:#0f172a;">ASCEND</div>
            <div style="font-size:0.8rem;color:#64748b;">Stage Access — Experimental</div>
        </div>
    </div>
    """, unsafe_allow_html=True)
