# Centralized configuration service for ASCEND Native App
# Co-authored with CoCo
"""
All CONFIG.APP_SETTINGS access goes through this module.
Provides MERGE-based upsert writes and cached reads.

No Streamlit page should execute raw SQL for settings directly.
All onboarding, settings, diagnostics, and future pages use this service.

Design principles:
  - set_setting() uses MERGE (upsert) — works whether row exists or not
  - get_setting() returns None if key doesn't exist (no exception)
  - get_all_settings() returns a dict of all key/value pairs
  - ensure_defaults() seeds missing keys without overwriting existing values
"""

from typing import Optional, Dict


def _esc(val: str) -> str:
    """Escape single quotes for SQL literals."""
    return val.replace("'", "''") if val else ""


def get_setting(session, key: str) -> Optional[str]:
    """Read a single setting value. Returns None if key doesn't exist."""
    try:
        rows = session.sql(f"""
            SELECT SETTING_VALUE FROM CONFIG.APP_SETTINGS
            WHERE SETTING_KEY = '{_esc(key)}'
        """).collect()
        return rows[0]["SETTING_VALUE"] if rows else None
    except Exception:
        return None


def set_setting(session, key: str, value: str):
    """
    Write a setting using MERGE (upsert).
    Creates the row if it doesn't exist; updates if it does.
    This eliminates the class of bugs where UPDATE affects 0 rows.
    """
    session.sql(f"""
        MERGE INTO CONFIG.APP_SETTINGS tgt
        USING (SELECT '{_esc(key)}' AS K, '{_esc(value)}' AS V) src
        ON tgt.SETTING_KEY = src.K
        WHEN MATCHED THEN UPDATE SET
            SETTING_VALUE = src.V, UPDATED_AT = CURRENT_TIMESTAMP()
        WHEN NOT MATCHED THEN INSERT (SETTING_KEY, SETTING_VALUE)
            VALUES (src.K, src.V)
    """).collect()


def get_all_settings(session) -> Dict[str, Optional[str]]:
    """Read all settings as a dictionary."""
    try:
        rows = session.sql(
            "SELECT SETTING_KEY, SETTING_VALUE FROM CONFIG.APP_SETTINGS"
        ).collect()
        return {row["SETTING_KEY"]: row["SETTING_VALUE"] for row in rows}
    except Exception:
        return {}


def ensure_defaults(session, defaults: Dict[str, str]):
    """
    Ensure default settings exist without overwriting existing values.
    Uses individual MERGEs with WHEN NOT MATCHED only.
    """
    for key, value in defaults.items():
        try:
            val_literal = f"'{_esc(value)}'" if value is not None else "NULL"
            session.sql(f"""
                MERGE INTO CONFIG.APP_SETTINGS tgt
                USING (SELECT '{_esc(key)}' AS K, {val_literal} AS V) src
                ON tgt.SETTING_KEY = src.K
                WHEN NOT MATCHED THEN INSERT (SETTING_KEY, SETTING_VALUE)
                    VALUES (src.K, src.V)
            """).collect()
        except Exception:
            pass


def log_telemetry_error(session, context: str, detail: str):
    """
    Log an error to TELEMETRY.APP_EVENTS for diagnostics.
    Never raises — telemetry failure must never block the user.
    Used by all modules to record technical details while showing
    friendly messages to users.
    """
    try:
        safe_context = _esc(context[:100])
        safe_detail = _esc(detail[:1000])
        session.sql(f"""
            INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
            SELECT 'ERROR', '{safe_context}',
                   OBJECT_CONSTRUCT(
                       'detail', '{safe_detail}',
                       'ts', CURRENT_TIMESTAMP()::STRING
                   )
        """).collect()
    except Exception:
        pass
