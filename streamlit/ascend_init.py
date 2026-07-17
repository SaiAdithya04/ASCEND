# ASCEND initialization wizard — polished setup experience for Marketplace-quality onboarding
# Co-authored with CoCo
"""
One-time initialization before the Home page is accessible.

Three-step wizard:
  1. WELCOME   — Branding, product description, "Begin Setup"
  2. INFRA     — Grant privileges + bind warehouse
  3. ENV_CHECK — Runtime capability detection + environment checklist

Initialization is complete when:
  - All required privileges are granted
  - consumer_warehouse reference is bound

The environment check is informational — only warehouse and dashboard
health are blocking. Everything else (Cortex, stage) is non-blocking.
"""

import streamlit as st
from config_service import log_telemetry_error
from ascend_preflight import detect_capabilities, CapabilityReport

try:
    import snowflake.permissions as permissions
    HAS_PERMISSIONS_SDK = True
except ImportError:
    HAS_PERMISSIONS_SDK = False


REQUIRED_PRIVILEGES = ["EXECUTE TASK", "EXECUTE MANAGED TASK"]


def is_initialized() -> bool:
    """Check if application initialization is complete."""
    if not HAS_PERMISSIONS_SDK:
        return False
    missing = permissions.get_missing_account_privileges(REQUIRED_PRIVILEGES)
    if missing:
        return False
    if not permissions.get_reference_associations("consumer_warehouse"):
        return False
    return True


def render_init(session):
    """Render the initialization wizard."""
    if not HAS_PERMISSIONS_SDK:
        st.error("Permissions SDK is not available in this environment.")
        st.stop()

    if "init_step" not in st.session_state:
        st.session_state["init_step"] = "WELCOME"

    step = st.session_state["init_step"]

    if step == "WELCOME":
        _render_welcome()
    elif step == "INFRA":
        _render_infrastructure()
    elif step == "ENV_CHECK":
        _render_environment_check(session)

    st.stop()


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1: WELCOME
# ─────────────────────────────────────────────────────────────────────────────

def _render_welcome():
    """Branding + product introduction + Begin Setup."""
    st.markdown("""
    <div style="max-width:640px;margin:60px auto 0 auto;text-align:center;">
        <div style="display:inline-flex;align-items:center;justify-content:center;
                    width:72px;height:72px;border-radius:18px;
                    background:linear-gradient(135deg,#1d4ed8,#06b6d4);
                    box-shadow:0 10px 30px rgba(29,78,216,0.3);margin-bottom:20px;">
            <span style="font-size:32px;color:#fff;font-weight:800;">A</span>
        </div>
        <div style="font-size:2.2rem;font-weight:700;color:#0f172a;letter-spacing:-0.03em;">
            ASCEND
        </div>
        <div style="font-size:0.92rem;color:#64748b;margin-top:6px;letter-spacing:0.02em;">
            Autonomous Supply Chain Intelligence
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div style="max-width:580px;margin:32px auto 0 auto;text-align:center;">
        <p style="font-size:0.92rem;color:#475569;line-height:1.8;margin:0;">
            AI-powered disruption detection, supplier risk scoring, and autonomous
            decision intelligence for your supply chain.
        </p>
        <p style="font-size:0.84rem;color:#94a3b8;margin-top:16px;line-height:1.7;">
            ASCEND connects to your existing data — Snowflake tables or staged files —
            and delivers real-time supply chain intelligence with no infrastructure to manage.
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("<div style='height:32px'></div>", unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        if st.button("Begin Setup", type="primary", use_container_width=True):
            st.session_state["init_step"] = "INFRA"
            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2: INFRASTRUCTURE
# ─────────────────────────────────────────────────────────────────────────────

def _render_infrastructure():
    """Grant privileges and bind warehouse."""
    _render_step_header(
        step_num=1,
        total_steps=2,
        title="Infrastructure Setup",
        subtitle="ASCEND needs compute access to analyze your data."
    )

    # Determine current sub-state
    missing_privs = permissions.get_missing_account_privileges(REQUIRED_PRIVILEGES)
    warehouse_bound = bool(permissions.get_reference_associations("consumer_warehouse"))

    # ── Privileges Section ──
    st.markdown("""
    <div style="max-width:540px;margin:0 auto;">
        <div style="font-size:0.88rem;font-weight:600;color:#0f172a;margin-bottom:12px;">
            Account Privileges
        </div>
    </div>
    """, unsafe_allow_html=True)

    granted = permissions.get_held_account_privileges(REQUIRED_PRIVILEGES)
    for p in REQUIRED_PRIVILEGES:
        if p in (granted or []):
            st.success(f"  {p}")
        else:
            st.warning(f"  {p} — required")

    if missing_privs:
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        if st.button("Grant Privileges", type="primary", use_container_width=True):
            permissions.request_account_privileges(missing_privs)
        return

    # ── Warehouse Section ──
    st.markdown("""
    <div style="max-width:540px;margin:24px auto 0 auto;">
        <div style="font-size:0.88rem;font-weight:600;color:#0f172a;margin-bottom:8px;">
            Compute Warehouse
        </div>
        <div style="font-size:0.82rem;color:#64748b;margin-bottom:12px;">
            Choose a warehouse for ASCEND to use for queries and processing.
        </div>
    </div>
    """, unsafe_allow_html=True)

    if warehouse_bound:
        st.success("  Warehouse connected")
        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)
        if st.button("Continue to Environment Check →", type="primary", use_container_width=True):
            st.session_state["init_step"] = "ENV_CHECK"
            st.rerun()
    else:
        if st.button("Select Warehouse", type="primary", use_container_width=True):
            permissions.request_reference("consumer_warehouse")


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3: ENVIRONMENT CHECK
# ─────────────────────────────────────────────────────────────────────────────

def _render_environment_check(session):
    """Run capability detection and display results."""
    _render_step_header(
        step_num=2,
        total_steps=2,
        title="Environment Check",
        subtitle="Verifying your environment is ready for ASCEND."
    )

    # Run detection
    with st.spinner("Checking environment capabilities..."):
        try:
            report = detect_capabilities(session)
        except Exception as e:
            log_telemetry_error(session, "ENV_CHECK", str(e))
            st.error("Unable to complete environment check. Please try again.")
            if st.button("Retry", type="primary"):
                st.rerun()
            return

    # Display checklist
    st.markdown("""
    <div style="max-width:540px;margin:8px auto 0 auto;">
        <div style="font-size:0.82rem;font-weight:600;color:#94a3b8;letter-spacing:0.05em;
                    text-transform:uppercase;margin-bottom:16px;">Environment Status</div>
    </div>
    """, unsafe_allow_html=True)

    # Warehouse (blocking)
    if report.warehouse_connected:
        wh_display = f"Warehouse Connected — {report.warehouse_name}" if report.warehouse_name else "Warehouse Connected"
        st.success(wh_display)
    else:
        st.error("Warehouse — Not connected (required)")

    # Native App (blocking)
    if report.native_app_healthy:
        st.success("Native App Healthy")
    else:
        st.error("Native App — Configuration error detected")

    # Dashboard (blocking)
    if report.dashboard_healthy:
        st.success("Dashboard Ready")
    else:
        st.warning("Dashboard — Some views unavailable (may resolve after demo initialization)")

    # Privileges
    if report.privileges_granted:
        st.success("Required Privileges Granted")
    else:
        st.warning(f"Privileges — Missing: {', '.join(report.missing_privileges)}")

    # References
    if report.references_available:
        st.success("References Available")
    else:
        st.error("References API — Unavailable")

    # Stage (non-blocking)
    if report.stage_supported:
        st.success("Stage Supported")
    else:
        st.info("Stage — Not available in this environment")

    # Cortex (non-blocking)
    if report.cortex_available:
        st.success("Cortex AI Available")
    else:
        _render_cortex_info(report)

    # Blocking check
    blocking = not report.warehouse_connected or not report.native_app_healthy
    if blocking:
        st.markdown("---")
        st.error("Critical requirements not met. Please resolve the issues above before continuing.")
        if st.button("Retry Check", type="primary", use_container_width=True):
            st.rerun()
    else:
        st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            if st.button("Continue to Home →", type="primary", use_container_width=True):
                # Store capability report in session for Home page to use
                st.session_state["capability_report"] = report
                st.session_state["page"] = "home"
                st.session_state.pop("init_step", None)
                st.rerun()


def _render_cortex_info(report: CapabilityReport):
    """Display Cortex status with helpful context."""
    if report.cortex_failure_reason == "missing_role":
        st.info(
            "Cortex AI — Unavailable (SNOWFLAKE.CORTEX_USER role not granted). "
            "ASCEND will use rule-based intelligence. Grant the role to enable AI features."
        )
    elif report.cortex_failure_reason == "unsupported_region":
        st.info(
            "Cortex AI — Unavailable in this region. "
            "ASCEND will use rule-based intelligence. AI features are available in supported regions."
        )
    else:
        st.info(
            "Cortex AI — Unavailable. "
            "ASCEND will use rule-based intelligence. All core features remain functional."
        )


# ─────────────────────────────────────────────────────────────────────────────
# SHARED UI HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _render_step_header(step_num: int, total_steps: int, title: str, subtitle: str):
    """Render consistent step header."""
    st.markdown(f"""
    <div style="max-width:640px;margin:40px auto 0 auto;text-align:center;">
        <div style="display:inline-flex;align-items:center;justify-content:center;
                    width:56px;height:56px;border-radius:14px;
                    background:linear-gradient(135deg,#1d4ed8,#06b6d4);
                    box-shadow:0 6px 20px rgba(29,78,216,0.25);margin-bottom:16px;">
            <span style="font-size:22px;color:#fff;font-weight:800;">A</span>
        </div>
        <div style="font-size:0.78rem;color:#94a3b8;font-weight:600;letter-spacing:0.05em;
                    text-transform:uppercase;margin-bottom:6px;">
            Step {step_num} of {total_steps}
        </div>
        <div style="font-size:1.4rem;font-weight:700;color:#0f172a;">{title}</div>
        <div style="font-size:0.86rem;color:#64748b;margin-top:6px;">{subtitle}</div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
