# ASCEND Home page — enterprise landing page and navigation hub
# Co-authored with CoCo
"""
Home is the permanent entry point of ASCEND.

Behavior:
  - Always the first page shown on app launch (after init)
  - Two mode cards: Demo and Consumer
  - Consumer card adapts based on HAS_CONSUMER_CONFIGURATION
  - Environment Status section with AI mode display
  - Consumer Readiness section when not yet configured
  - Professional enterprise SaaS appearance

Navigation:
  - "Launch Demo" → RESET_TO_DEMO, APP_MODE=DEMO, page=dashboard
  - "Connect My Data" → page=consumer_setup
  - "Open Consumer Dashboard" → APP_MODE=CONSUMER, page=dashboard
  - "Reconfigure Data" → page=consumer_setup
"""

import streamlit as st
from config_service import set_setting, get_setting, log_telemetry_error
from ascend_preflight import HealthStatus, detect_capabilities

try:
    import snowflake.permissions as permissions
    HAS_PERMISSIONS_SDK = True
except ImportError:
    HAS_PERMISSIONS_SDK = False


def render_home(session, health: HealthStatus):
    """Render the Home page."""

    # ── Branding Header ──
    st.markdown("""
    <div style="max-width:800px;margin:40px auto 0 auto;text-align:center;">
        <div style="display:inline-flex;align-items:center;justify-content:center;
                    width:64px;height:64px;border-radius:16px;
                    background:linear-gradient(135deg,#1d4ed8,#06b6d4);
                    box-shadow:0 8px 24px rgba(29,78,216,0.25);margin-bottom:16px;">
            <span style="font-size:28px;color:#fff;font-weight:800;">A</span>
        </div>
        <div style="font-size:2rem;font-weight:700;color:#0f172a;letter-spacing:-0.03em;line-height:1.2;">
            ASCEND
        </div>
        <div style="font-size:0.88rem;color:#64748b;margin-top:6px;letter-spacing:0.02em;">
            Autonomous Supply Chain Intelligence
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div style="max-width:700px;margin:20px auto 32px auto;text-align:center;">
        <p style="font-size:0.88rem;color:#475569;line-height:1.7;margin:0;">
            AI-powered disruption detection, supplier risk scoring, and autonomous
            decision intelligence for your supply chain.
        </p>
    </div>
    """, unsafe_allow_html=True)

    # ── Mode Cards ──
    col1, col2 = st.columns(2, gap="large")

    with col1:
        st.markdown("""
        <div style="background:#ffffff;border:1px solid rgba(30,64,175,0.08);border-radius:16px;
                    padding:28px;min-height:180px;box-shadow:0 2px 8px rgba(15,23,42,0.04);">
            <div style="width:36px;height:36px;border-radius:10px;background:#eff6ff;
                        display:flex;align-items:center;justify-content:center;margin-bottom:14px;">
                <span style="font-size:16px;">◈</span>
            </div>
            <div style="font-size:1.05rem;font-weight:600;color:#0f172a;margin-bottom:8px;">Explore Demo</div>
            <div style="font-size:0.82rem;color:#64748b;line-height:1.6;">
                Explore ASCEND using bundled demonstration data. No configuration needed.
            </div>
        </div>
        """, unsafe_allow_html=True)
        if st.button("Launch Demo", type="primary", use_container_width=True, key="home_demo"):
            _activate_demo(session)

    with col2:
        if health.has_consumer_config:
            st.markdown("""
            <div style="background:#ffffff;border:1px solid rgba(5,150,105,0.12);border-radius:16px;
                        padding:28px;min-height:180px;box-shadow:0 2px 8px rgba(15,23,42,0.04);">
                <div style="width:36px;height:36px;border-radius:10px;background:#ecfdf5;
                            display:flex;align-items:center;justify-content:center;margin-bottom:14px;">
                    <span style="font-size:16px;">✓</span>
                </div>
                <div style="font-size:1.05rem;font-weight:600;color:#0f172a;margin-bottom:8px;">Consumer Environment Ready</div>
                <div style="font-size:0.82rem;color:#64748b;line-height:1.6;">
                    Your consumer data is configured. Open the dashboard or reconfigure your data sources.
                </div>
            </div>
            """, unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            with c1:
                if st.button("Open Consumer Dashboard", type="primary", use_container_width=True, key="home_consumer_dash"):
                    _activate_consumer_dashboard(session)
            with c2:
                if st.button("Reconfigure Data", use_container_width=True, key="home_reconfig"):
                    st.session_state["page"] = "consumer_setup"
                    st.rerun()
        else:
            st.markdown("""
            <div style="background:#ffffff;border:1px solid rgba(30,64,175,0.08);border-radius:16px;
                        padding:28px;min-height:180px;box-shadow:0 2px 8px rgba(15,23,42,0.04);">
                <div style="width:36px;height:36px;border-radius:10px;background:#eff6ff;
                            display:flex;align-items:center;justify-content:center;margin-bottom:14px;">
                    <span style="font-size:16px;">⬡</span>
                </div>
                <div style="font-size:1.05rem;font-weight:600;color:#0f172a;margin-bottom:8px;">Connect My Data</div>
                <div style="font-size:0.82rem;color:#64748b;line-height:1.6;">
                    Connect your own Snowflake tables or staged files. Guided setup in minutes.
                </div>
            </div>
            """, unsafe_allow_html=True)
            if st.button("Connect My Data", use_container_width=True, key="home_consumer_setup"):
                st.session_state["page"] = "consumer_setup"
                st.rerun()

    # ── Environment Status ──
    st.markdown("""
    <div style="max-width:800px;margin:40px auto 0 auto;">
        <div style="border-top:1px solid rgba(30,64,175,0.08);padding-top:24px;">
            <div style="font-size:0.78rem;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:16px;">Environment Status</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Compute AI mode from runtime state (session_state if available, else from health)
    cap_report = st.session_state.get("capability_report")
    if cap_report:
        ai_mode = "Cortex Enabled" if cap_report.cortex_available else "Rule-Based"
        warehouse_name = cap_report.warehouse_name or "Connected"
    else:
        ai_mode = "Cortex Enabled" if health.cortex_available else "Rule-Based"
        warehouse_name = _get_warehouse_name()

    # Last refresh
    last_refresh = _get_last_refresh(session)

    s1, s2, s3, s4, s5, s6 = st.columns(6)
    with s1:
        st.metric("Version", health.version)
    with s2:
        st.metric("Warehouse", warehouse_name or "—")
    with s3:
        mode_display = health.app_mode if health.app_mode else "—"
        st.metric("Data Source", mode_display)
    with s4:
        st.metric("AI Mode", ai_mode)
    with s5:
        health_display = "Healthy" if health.core_views_ok else "Issues"
        st.metric("Health", health_display)
    with s6:
        st.metric("Last Refresh", last_refresh)

    # Non-blocking CORE warnings
    if not health.core_views_ok:
        with st.expander("View details", expanded=False):
            for issue in health.core_issues:
                st.caption(issue)

    # ── Consumer Readiness ──
    if not health.has_consumer_config:
        _render_consumer_readiness(session)

    # ── Experimental: Stage Access ──
    st.markdown("---")
    if st.button("Stage Access (Experimental)", key="home_stage_proof"):
        st.session_state["page"] = "stage_proof"
        st.rerun()


def _render_consumer_readiness(session):
    """Show consumer readiness checklist when not yet configured."""
    st.markdown("""
    <div style="max-width:800px;margin:28px auto 0 auto;">
        <div style="border-top:1px solid rgba(30,64,175,0.08);padding-top:20px;">
            <div style="font-size:0.78rem;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:14px;">Consumer Readiness</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Check each readiness criterion
    warehouse_ready = bool(
        HAS_PERMISSIONS_SDK and permissions.get_reference_associations("consumer_warehouse")
    ) if HAS_PERMISSIONS_SDK else False

    data_source_ready = _check_data_source_bound(session)
    mapping_ready = _check_mapping_exists(session)
    validation_ready = _check_validation_passed(session)
    activation_ready = get_setting(session, "HAS_CONSUMER_CONFIGURATION") == "TRUE"

    checks = [
        ("Warehouse", warehouse_ready),
        ("Data Source", data_source_ready),
        ("Mapping", mapping_ready),
        ("Validation", validation_ready),
        ("Activation", activation_ready),
    ]

    cols = st.columns(len(checks))
    for col, (label, ready) in zip(cols, checks):
        with col:
            icon = "✓" if ready else "○"
            color = "#059669" if ready else "#94a3b8"
            status = "Ready" if ready else "Pending"
            st.markdown(
                f"<div style='text-align:center;'>"
                f"<div style='font-size:1.2rem;color:{color};'>{icon}</div>"
                f"<div style='font-size:0.75rem;color:#64748b;font-weight:600;'>{label}</div>"
                f"<div style='font-size:0.7rem;color:{color};'>{status}</div>"
                f"</div>",
                unsafe_allow_html=True
            )


def _check_data_source_bound(session) -> bool:
    """Check if any data source is bound (tables or stage)."""
    try:
        rows = session.sql("""
            SELECT COUNT(*) AS CNT FROM CONFIG.TABLE_BINDINGS
            WHERE BINDING_STATUS = 'BOUND'
        """).collect()
        if rows and rows[0]["CNT"] > 0:
            return True
    except Exception:
        pass
    # Also check if stage is bound
    if HAS_PERMISSIONS_SDK:
        try:
            if permissions.get_reference_associations("source_stage"):
                return True
        except Exception:
            pass
    return False


def _check_mapping_exists(session) -> bool:
    """Check if column mappings exist."""
    try:
        rows = session.sql("SELECT COUNT(*) AS CNT FROM CONFIG.COLUMN_MAPPINGS").collect()
        return rows[0]["CNT"] > 0 if rows else False
    except Exception:
        return False


def _check_validation_passed(session) -> bool:
    """Check if at least one dataset has passed validation."""
    try:
        rows = session.sql("""
            SELECT COUNT(*) AS CNT FROM CONFIG.VALIDATION_STATUS
            WHERE IS_VALID = TRUE
        """).collect()
        return rows[0]["CNT"] > 0 if rows else False
    except Exception:
        return False


def _get_warehouse_name() -> str:
    """Get warehouse name from reference association."""
    if not HAS_PERMISSIONS_SDK:
        return ""
    try:
        assoc = permissions.get_reference_associations("consumer_warehouse")
        return str(assoc[0]) if assoc else ""
    except Exception:
        return ""


def _get_last_refresh(session) -> str:
    """Get last refresh timestamp from DATA_SOURCE_STATUS."""
    try:
        rows = session.sql("""
            SELECT MAX(LAST_REBUILD_TS) AS LAST_TS
            FROM CONFIG.DATA_SOURCE_STATUS
            WHERE CURRENT_MODE = 'CONSUMER'
        """).collect()
        if rows and rows[0]["LAST_TS"]:
            ts = rows[0]["LAST_TS"]
            return str(ts)[:16]
    except Exception:
        pass
    return "—"


def _activate_demo(session):
    """Switch to demo data and navigate to dashboard."""
    try:
        session.sql("CALL CONFIG.RESET_TO_DEMO()").collect()
    except Exception as e:
        log_telemetry_error(session, "ACTIVATE_DEMO", str(e))
        st.error("Unable to initialize demo data. Please try again.")
        return
    set_setting(session, "APP_MODE", "DEMO")
    st.session_state["page"] = "dashboard"
    st.rerun()


def _activate_consumer_dashboard(session):
    """Set consumer mode active and navigate to dashboard."""
    set_setting(session, "APP_MODE", "CONSUMER")
    st.session_state["page"] = "dashboard"
    st.rerun()
