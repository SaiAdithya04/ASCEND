# ASCEND data preview module — shows sample transformed rows before activation
# Co-authored with CoCo
"""
Generates and displays a preview of how customer data will look after
column mapping is applied. Shows 10 sample rows with mapped column names
so the customer can verify their mappings produce correct results.

Source-agnostic: works with any SQL target (REFERENCE, RAW table, future sources).
This module only executes SELECT queries. It never creates or modifies objects.
"""

import streamlit as st
import pandas as pd
from typing import Dict, List, Optional


def generate_preview_sql(query_target: str, mappings: Dict[str, str]) -> str:
    """
    Build a SELECT statement that applies column mappings to the data source.
    query_target: resolved SQL target (e.g., REFERENCE('x') or DATA.RAW_X)
    Returns SQL string that produces mapped output.
    """
    if not mappings:
        return f'SELECT * FROM {query_target} LIMIT 10'

    select_parts = []
    for logical_name, source_col in mappings.items():
        if source_col:
            select_parts.append(f'"{source_col}" AS "{logical_name}"')

    if not select_parts:
        return f'SELECT * FROM {query_target} LIMIT 10'

    select_clause = ", ".join(select_parts)
    return f'SELECT {select_clause} FROM {query_target} LIMIT 10'


def load_preview(session, query_target: str, mappings: Dict[str, str]) -> Optional[pd.DataFrame]:
    """
    Execute preview query and return a DataFrame of sample rows.
    Returns None on failure.
    """
    sql = generate_preview_sql(query_target, mappings)
    try:
        return session.sql(sql).to_pandas()
    except Exception as e:
        st.error(f"Preview failed: {str(e)[:300]}")
        return None


def render_preview(session, dataset_id: str, query_target: str, mappings: Dict[str, str]) -> bool:
    """
    Render the preview step. Shows sample transformed rows.
    query_target: resolved SQL target (source-agnostic).
    Returns True if preview renders successfully.
    """
    st.markdown(f"""
    <div style="margin-bottom:16px;">
        <div style="font-size:1rem;font-weight:600;color:#0f172a;margin-bottom:4px;">
            Preview: {dataset_id}
        </div>
        <div style="font-size:0.82rem;color:#64748b;">
            Sample rows showing how your data will appear in ASCEND after mapping.
            Verify that column values look correct.
        </div>
    </div>
    """, unsafe_allow_html=True)

    df = load_preview(session, query_target, mappings)

    if df is None:
        return False

    if df.empty:
        st.warning("No rows returned. The table may be empty or filtered out.")
        return False

    # Display the dataframe
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.markdown(f"""
    <div style="font-size:0.75rem;color:#94a3b8;margin-top:4px;">
        Showing {len(df)} sample row(s) · {len(mappings)} mapped column(s)
    </div>
    """, unsafe_allow_html=True)

    return True
