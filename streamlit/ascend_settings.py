# ASCEND Settings page — data source status and consumer management
# Co-authored with CoCo
"""
Settings page accessible from sidebar navigation on dashboard.

Capabilities:
  - Current data source status
  - Data source health per dataset
  - Consumer reconfigure (re-run mapping/validation)
  - Refresh consumer data (re-run pipeline)
  - Application version
"""

import streamlit as st
from config_service import get_all_settings
from ascend_activation import render_activation_flow


def render_settings_page(session):
    """Render the Settings/Administration page."""
    settings = get_all_settings(session)
    app_mode = settings.get("APP_MODE", "")
    has_config = settings.get("HAS_CONSUMER_CONFIGURATION") == "TRUE"
    version = settings.get("APP_VERSION", "1.0.0")

    st.markdown("## Settings")

    # ── Current Status ──
    st.markdown("### Current Configuration")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Data Source", app_mode if app_mode else "Not set")
    with col2:
        st.metric("Consumer Configured", "Yes" if has_config else "No")
    with col3:
        st.metric("Version", version)

    st.markdown("---")

    # ── Data Source Status ──
    st.markdown("### Data Source Status")
    try:
        rows = session.sql(
            "SELECT DATASET_ID, CURRENT_MODE, LAST_REBUILD_STATUS "
            "FROM CONFIG.DATA_SOURCE_STATUS ORDER BY DATASET_ID"
        ).collect()
        if rows:
            for row in rows:
                icon = "✓" if row["LAST_REBUILD_STATUS"] == "SUCCESS" else "○"
                st.write(f"{icon} **{row['DATASET_ID']}** — {row['CURRENT_MODE']}")
        else:
            st.caption("No data source status available.")
    except Exception:
        st.caption("Data source status not available.")

    # ── Consumer Data Management ──
    if app_mode == "CONSUMER" and has_config:
        st.markdown("---")
        st.markdown("### Consumer Data Management")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Refresh Consumer Data", use_container_width=True,
                         help="Re-run the full consumer pipeline"):
                with st.spinner("Refreshing consumer data..."):
                    try:
                        result = session.sql("CALL CONFIG.APPLY_CONFIGURATION('ALL')").collect()
                        st.success("Consumer data refreshed successfully.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Refresh failed: {str(e)[:300]}")

        with col2:
            if st.button("Reconfigure Mappings", use_container_width=True,
                         help="Re-run column mapping and validation"):
                st.session_state["settings_reconfigure"] = True
                st.rerun()

        if st.session_state.get("settings_reconfigure"):
            st.markdown("---")
            render_activation_flow(session)
            if st.button("Cancel Reconfiguration"):
                st.session_state.pop("settings_reconfigure", None)
                for key in ["activation_step", "activation_dataset_idx"]:
                    st.session_state.pop(key, None)
                st.rerun()
