# ASCEND application health check — verifies CORE, CONFIG, and Cortex availability
# Co-authored with CoCo
"""
Pure health check. Does NOT decide navigation or routing.

Responsibilities:
  - Verify CORE views are accessible
  - Verify CONFIG schema is accessible
  - Report application version
  - Report current data source (APP_MODE)
  - Report consumer configuration status
  - Check Cortex availability

If unhealthy: render error screen and st.stop().
If healthy: return health dict. Let the router decide what to show.
"""

import streamlit as st
from dataclasses import dataclass, field
from typing import List
from config_service import get_setting, get_all_settings


REQUIRED_CORE_VIEWS = [
    "CORE.DISRUPTIONS",
    "CORE.AI_RECOMMENDATIONS",
    "CORE.SUPPLIER_RISK",
    "CORE.INVENTORY",
    "CORE.LOGISTICS",
    "CORE.KPI_SUMMARY",
]


@dataclass
class HealthStatus:
    healthy: bool = True
    core_views_ok: bool = True
    core_issues: List[str] = field(default_factory=list)
    config_ok: bool = True
    version: str = "1.0.0"
    app_mode: str = ""
    has_consumer_config: bool = False
    cortex_available: bool = False


def check_app_health(session) -> HealthStatus:
    """Run all health checks. Returns status without making routing decisions."""
    status = HealthStatus()

    # Read settings
    settings = get_all_settings(session)
    status.version = settings.get("APP_VERSION", "1.0.0")
    status.app_mode = settings.get("APP_MODE", "")
    status.has_consumer_config = settings.get("HAS_CONSUMER_CONFIGURATION") == "TRUE"

    # Check CONFIG accessibility
    try:
        session.sql("SELECT 1 FROM CONFIG.APP_SETTINGS LIMIT 0").collect()
    except Exception:
        status.config_ok = False
        status.healthy = False

    # Check CORE views
    for view in REQUIRED_CORE_VIEWS:
        try:
            session.sql(f"SELECT 1 FROM {view} LIMIT 0").collect()
        except Exception as e:
            status.core_issues.append(f"{view}: {str(e)[:150]}")

    if status.core_issues:
        status.core_views_ok = False

    # Check Cortex availability
    try:
        session.sql(
            "SELECT SNOWFLAKE.CORTEX.COMPLETE('mistral-large', 'ping') AS R"
        ).collect()
        status.cortex_available = True
    except Exception:
        status.cortex_available = False

    return status


def render_critical_error(status: HealthStatus):
    """Render error screen for critical failures (CONFIG inaccessible)."""
    st.markdown("""
    <div style="max-width:720px;margin:60px auto;font-family:'Segoe UI',system-ui,sans-serif;">
        <h2 style="color:#dc2626;">Application Error</h2>
        <p style="color:#64748b;">ASCEND cannot start because critical application objects are inaccessible.</p>
    </div>
    """, unsafe_allow_html=True)

    if not status.config_ok:
        st.error("CONFIG schema is inaccessible. The application may not be installed correctly.")

    if status.core_issues:
        st.markdown("**CORE view issues:**")
        for issue in status.core_issues:
            st.error(issue)

    st.markdown("""
    <div style="max-width:720px;margin:20px auto;padding:16px;background:#fef2f2;border-radius:8px;font-size:0.88rem;color:#991b1b;">
        <b>Resolution:</b> Try reinstalling the application or contact your administrator.
    </div>
    """, unsafe_allow_html=True)
    st.stop()


# ─────────────────────────────────────────────────────────────────────────────
# RUNTIME CAPABILITY DETECTION
# ─────────────────────────────────────────────────────────────────────────────
# Pure runtime state — not persisted. Computed on demand during initialization
# and available via session_state for the current session only.

REQUIRED_PRIVILEGES = ["EXECUTE TASK", "EXECUTE MANAGED TASK"]


@dataclass
class CapabilityReport:
    """Runtime environment capabilities. Never persisted to CONFIG."""
    warehouse_connected: bool = False
    warehouse_name: str = ""
    native_app_healthy: bool = False
    dashboard_healthy: bool = False
    dashboard_issues: List[str] = field(default_factory=list)
    privileges_granted: bool = False
    missing_privileges: List[str] = field(default_factory=list)
    references_available: bool = False
    stage_supported: bool = False
    cortex_available: bool = False
    cortex_mode: str = "rule_based"  # "cortex" or "rule_based"
    cortex_failure_reason: str = ""  # "", "missing_role", "unsupported_region", "unknown"


def detect_capabilities(session) -> CapabilityReport:
    """
    Run full environment capability detection.
    All checks are runtime — nothing is written to CONFIG.
    Returns a CapabilityReport with all findings.
    """
    try:
        import snowflake.permissions as permissions
        has_sdk = True
    except ImportError:
        has_sdk = False

    report = CapabilityReport()

    # References API
    report.references_available = has_sdk

    if not has_sdk:
        return report

    # Warehouse
    try:
        assoc = permissions.get_reference_associations("consumer_warehouse")
        if assoc:
            report.warehouse_connected = True
            report.warehouse_name = str(assoc[0]) if assoc else ""
    except Exception:
        pass

    # Privileges
    try:
        missing = permissions.get_missing_account_privileges(REQUIRED_PRIVILEGES)
        report.missing_privileges = list(missing) if missing else []
        report.privileges_granted = len(report.missing_privileges) == 0
    except Exception:
        report.missing_privileges = list(REQUIRED_PRIVILEGES)

    # Native App healthy (CONFIG accessible)
    try:
        session.sql("SELECT 1 FROM CONFIG.APP_SETTINGS LIMIT 0").collect()
        report.native_app_healthy = True
    except Exception:
        pass

    # Dashboard healthy (all CORE views)
    all_ok = True
    for view in REQUIRED_CORE_VIEWS:
        try:
            session.sql(f"SELECT 1 FROM {view} LIMIT 0").collect()
        except Exception as e:
            all_ok = False
            report.dashboard_issues.append(f"{view}: {str(e)[:100]}")
    report.dashboard_healthy = all_ok

    # Stage support (reference declared — always true per manifest, but verify SDK)
    try:
        # Stage is supported if the reference is declared.
        # It may not be bound yet — that's fine, it's "supported" not "configured".
        report.stage_supported = True
    except Exception:
        pass

    # Cortex availability
    try:
        session.sql(
            "SELECT SNOWFLAKE.CORTEX.COMPLETE('mistral-large', 'ping') AS R"
        ).collect()
        report.cortex_available = True
        report.cortex_mode = "cortex"
        report.cortex_failure_reason = ""
    except Exception as e:
        report.cortex_available = False
        report.cortex_mode = "rule_based"
        err_msg = str(e).lower()
        if "cortex_user" in err_msg:
            report.cortex_failure_reason = "missing_role"
        elif "region" in err_msg:
            report.cortex_failure_reason = "unsupported_region"
        else:
            report.cortex_failure_reason = "unknown"

    return report
