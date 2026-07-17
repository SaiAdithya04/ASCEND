# ASCEND dataset discovery and column mapping with metadata-driven auto-suggest
# Co-authored with CoCo
"""
Handles customer dataset discovery and column mapping for consumer mode.

Responsibilities:
  - Discover columns from bound customer tables via REFERENCE()
  - Read logical field definitions from CONFIG.FIELD_REGISTRY
  - Auto-suggest mappings using synonym matching and fuzzy similarity
  - Render mapping UI with confidence indicators
  - Only preselect HIGH confidence (>=0.85) matches; others require user confirmation
  - Save confirmed mappings to CONFIG.COLUMN_MAPPINGS
  - Archive mapping snapshots to CONFIG.MAPPING_HISTORY

This module never generates DDL. It only reads metadata and writes configuration.
"""

import streamlit as st
from difflib import SequenceMatcher
from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple


# ─────────────────────────────────────────────────────────────────────────────
# CONFIDENCE THRESHOLDS
# ─────────────────────────────────────────────────────────────────────────────
HIGH_CONFIDENCE = 0.85   # Preselected automatically
MEDIUM_CONFIDENCE = 0.50  # Shown as suggestion, NOT preselected
LOW_CONFIDENCE = 0.30     # Shown but grayed out


# ─────────────────────────────────────────────────────────────────────────────
# DATA CLASSES
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class LogicalField:
    dataset_id: str
    field_name: str
    display_name: str
    data_type: str
    is_required: bool
    is_computed: bool
    synonyms: List[str]
    description: str
    sort_order: int


@dataclass
class MappingSuggestion:
    field_name: str
    source_column: str
    confidence: float
    match_reason: str
    preselected: bool  # True only if confidence >= HIGH_CONFIDENCE


@dataclass
class SourceColumn:
    name: str
    data_type: str


# ─────────────────────────────────────────────────────────────────────────────
# DISCOVERY: Read columns from data source (source-agnostic)
# ─────────────────────────────────────────────────────────────────────────────
def discover_columns(session, query_target: str) -> List[SourceColumn]:
    """
    Read column names and types from a data source.
    query_target is the resolved SQL target — could be:
      - REFERENCE('customer_suppliers')   (tables path)
      - DATA.RAW_SUPPLIERS                (stage path)
      - Any future source
    This function never assumes the source type.
    """
    try:
        schema_df = session.sql(f"SELECT * FROM {query_target} LIMIT 0")
        return [
            SourceColumn(name=f.name, data_type=str(f.datatype))
            for f in schema_df.schema.fields
        ]
    except Exception:
        return []


# ─────────────────────────────────────────────────────────────────────────────
# DISCOVERY: Read logical field definitions from CONFIG.FIELD_REGISTRY
# ─────────────────────────────────────────────────────────────────────────────
def load_logical_fields(session, dataset_id: str) -> List[LogicalField]:
    """
    Read field definitions for a dataset from CONFIG.FIELD_REGISTRY.
    Only returns non-computed fields (computed fields are handled by SQL generation).
    """
    rows = session.sql(f"""
        SELECT FIELD_NAME, DISPLAY_NAME, DATA_TYPE, IS_REQUIRED, IS_COMPUTED,
               SYNONYMS, DESCRIPTION, SORT_ORDER
        FROM CONFIG.FIELD_REGISTRY
        WHERE DATASET_ID = '{dataset_id}' AND IS_COMPUTED = FALSE
        ORDER BY SORT_ORDER
    """).collect()

    fields = []
    for row in rows:
        synonyms_str = row["SYNONYMS"] or ""
        synonyms = [s.strip() for s in synonyms_str.split(",") if s.strip()]
        fields.append(LogicalField(
            dataset_id=dataset_id,
            field_name=row["FIELD_NAME"],
            display_name=row["DISPLAY_NAME"] or row["FIELD_NAME"],
            data_type=row["DATA_TYPE"],
            is_required=row["IS_REQUIRED"],
            is_computed=False,
            synonyms=synonyms,
            description=row["DESCRIPTION"] or "",
            sort_order=row["SORT_ORDER"] or 100,
        ))
    return fields


# ─────────────────────────────────────────────────────────────────────────────
# AUTO-MAPPING ENGINE
# ─────────────────────────────────────────────────────────────────────────────

def _normalize(name: str) -> str:
    """Normalize a column name for comparison."""
    return name.lower().replace("-", "_").replace(" ", "_").replace(".", "_").strip()


def _similarity(a: str, b: str) -> float:
    """Compute string similarity ratio (0-1)."""
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


def _type_compatible(source_type: str, logical_type: str) -> bool:
    """Check broad type compatibility."""
    st_upper = source_type.upper() if source_type else ""
    lt = logical_type.upper()
    if lt == "VARCHAR":
        return True  # Anything can be cast to VARCHAR
    elif lt == "NUMBER":
        return any(t in st_upper for t in ["NUMBER", "INT", "FLOAT", "DECIMAL", "NUMERIC", "DOUBLE", "REAL"])
    elif lt == "TIMESTAMP":
        return any(t in st_upper for t in ["TIMESTAMP", "DATE", "DATETIME", "TIME"])
    elif lt == "BOOLEAN":
        return any(t in st_upper for t in ["BOOLEAN", "BOOL", "BIT"])
    return True


def auto_map(
    logical_fields: List[LogicalField],
    source_columns: List[SourceColumn],
) -> List[MappingSuggestion]:
    """
    Generate mapping suggestions for each logical field.
    Only HIGH confidence matches (>=0.85) are preselected.
    """
    suggestions = []
    used_source_cols = set()

    for field in logical_fields:
        best_match = ""
        best_score = 0.0
        best_reason = ""

        for src in source_columns:
            if src.name in used_source_cols:
                continue

            src_norm = _normalize(src.name)
            score = 0.0
            reason = ""

            # Exact match
            if src_norm == _normalize(field.field_name):
                score = 1.0
                reason = "exact name match"
            else:
                # Synonym exact match
                for syn in field.synonyms:
                    if src_norm == _normalize(syn):
                        score = 0.92
                        reason = f"synonym: {syn}"
                        break

                # Fuzzy match against field name
                if score < 0.85:
                    direct_sim = _similarity(src_norm, field.field_name)
                    if direct_sim > score:
                        score = direct_sim
                        reason = f"name similarity ({direct_sim:.0%})"

                # Fuzzy match against synonyms
                if score < 0.85:
                    for syn in field.synonyms:
                        syn_sim = _similarity(src_norm, syn)
                        if syn_sim > score:
                            score = syn_sim
                            reason = f"synonym similarity: {syn} ({syn_sim:.0%})"

            # Type compatibility adjustment
            if score > LOW_CONFIDENCE:
                if not _type_compatible(src.data_type, field.data_type):
                    score *= 0.6
                    reason += " [type mismatch]"

            if score > best_score:
                best_score = score
                best_match = src.name
                best_reason = reason

        # Only include matches above LOW_CONFIDENCE threshold
        if best_match and best_score >= LOW_CONFIDENCE:
            suggestions.append(MappingSuggestion(
                field_name=field.field_name,
                source_column=best_match,
                confidence=round(best_score, 2),
                match_reason=best_reason,
                preselected=(best_score >= HIGH_CONFIDENCE),
            ))
            if best_score >= HIGH_CONFIDENCE:
                used_source_cols.add(best_match)
        else:
            suggestions.append(MappingSuggestion(
                field_name=field.field_name,
                source_column="",
                confidence=0.0,
                match_reason="no match found",
                preselected=False,
            ))

    return suggestions


# ─────────────────────────────────────────────────────────────────────────────
# MAPPING UI
# ─────────────────────────────────────────────────────────────────────────────

def render_mapping_ui(
    session,
    dataset_id: str,
    query_target: str,
) -> Optional[Dict[str, str]]:
    """
    Render the column mapping UI for a dataset.
    query_target: resolved SQL target (e.g., REFERENCE('x') or DATA.RAW_X)
    Returns confirmed mappings dict {field_name: source_column} or None if columns can't be read.
    """
    # Discover source columns
    source_columns = discover_columns(session, query_target)
    if not source_columns:
        st.error(f"Cannot read columns from data source for '{dataset_id}'. Ensure the data is accessible.")
        return None

    # Load logical fields from metadata
    logical_fields = load_logical_fields(session, dataset_id)
    if not logical_fields:
        st.error(f"No field definitions found for dataset '{dataset_id}' in CONFIG.FIELD_REGISTRY.")
        return None

    # Auto-map
    suggestions = auto_map(logical_fields, source_columns)
    suggestion_map = {s.field_name: s for s in suggestions}

    # Build source column options list
    source_col_names = ["— not mapped —"] + [c.name for c in source_columns]
    field_map = {f.field_name: f for f in logical_fields}

    st.markdown(f"""
    <div style="font-size:0.85rem;color:#64748b;margin-bottom:16px;">
        Mapping <b>{dataset_id}</b> — {len(source_columns)} columns detected in your table.
        High-confidence matches are preselected. Review all mappings before saving.
    </div>
    """, unsafe_allow_html=True)

    confirmed_mappings = {}

    for field in logical_fields:
        suggestion = suggestion_map.get(field.field_name)
        req_indicator = "●" if field.is_required else "○"
        req_color = "#dc2626" if field.is_required else "#94a3b8"

        col1, col2, col3 = st.columns([2, 3, 2])

        with col1:
            st.markdown(
                f"<span style='color:{req_color};font-size:0.7rem;'>{req_indicator}</span> "
                f"**{field.display_name}**",
                unsafe_allow_html=True
            )
            st.caption(f"{field.data_type} — {field.description}")

        with col2:
            # Determine default selection
            default_idx = 0  # "— not mapped —"
            if suggestion and suggestion.preselected and suggestion.source_column in source_col_names:
                default_idx = source_col_names.index(suggestion.source_column)

            selected = st.selectbox(
                f"Map {field.field_name}",
                source_col_names,
                index=default_idx,
                key=f"map_{dataset_id}_{field.field_name}",
                label_visibility="collapsed",
            )

            if selected != "— not mapped —":
                confirmed_mappings[field.field_name] = selected
            else:
                confirmed_mappings[field.field_name] = ""

        with col3:
            if suggestion and suggestion.source_column:
                conf = suggestion.confidence
                if conf >= HIGH_CONFIDENCE:
                    st.markdown(f"<span style='color:#059669;font-size:0.78rem;'>✓ {conf:.0%}</span>", unsafe_allow_html=True)
                elif conf >= MEDIUM_CONFIDENCE:
                    st.markdown(f"<span style='color:#d97706;font-size:0.78rem;'>? {conf:.0%} — confirm</span>", unsafe_allow_html=True)
                else:
                    st.markdown(f"<span style='color:#dc2626;font-size:0.78rem;'>⚠ {conf:.0%} — uncertain</span>", unsafe_allow_html=True)
            else:
                if field.is_required:
                    st.markdown("<span style='color:#dc2626;font-size:0.78rem;'>required</span>", unsafe_allow_html=True)
                else:
                    st.markdown("<span style='color:#94a3b8;font-size:0.78rem;'>optional</span>", unsafe_allow_html=True)

    # Check required fields
    missing_required = [
        f.display_name for f in logical_fields
        if f.is_required and not confirmed_mappings.get(f.field_name)
    ]
    if missing_required:
        st.warning(f"Required fields not mapped: {', '.join(missing_required)}")

    return confirmed_mappings


# ─────────────────────────────────────────────────────────────────────────────
# SAVE MAPPINGS
# ─────────────────────────────────────────────────────────────────────────────

def save_mappings(session, dataset_id: str, mappings: Dict[str, str]):
    """
    Save confirmed mappings to CONFIG.COLUMN_MAPPINGS.
    Archives previous mappings to CONFIG.MAPPING_HISTORY before overwriting.
    """
    # Get current mapping version
    ver_rows = session.sql(f"""
        SELECT COALESCE(MAX(MAPPING_VERSION), 0) AS MAX_VER
        FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = '{dataset_id}'
    """).collect()
    current_version = ver_rows[0]["MAX_VER"] if ver_rows else 0
    new_version = current_version + 1

    # Archive existing mappings (if any) to MAPPING_HISTORY
    if current_version > 0:
        session.sql(f"""
            INSERT INTO CONFIG.MAPPING_HISTORY (DATASET_ID, MAPPING_VERSION, MAPPINGS)
            SELECT '{dataset_id}', {current_version},
                   ARRAY_AGG(OBJECT_CONSTRUCT('field', FIELD_NAME, 'source', SOURCE_COLUMN, 'confidence', CONFIDENCE))
            FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = '{dataset_id}'
        """).collect()

    # Clear existing mappings for this dataset
    session.sql(f"DELETE FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = '{dataset_id}'").collect()

    # Insert new mappings
    for field_name, source_column in mappings.items():
        if source_column:  # Only save non-empty mappings
            session.sql(f"""
                INSERT INTO CONFIG.COLUMN_MAPPINGS (DATASET_ID, FIELD_NAME, SOURCE_COLUMN, MAPPING_VERSION)
                VALUES ('{dataset_id}', '{field_name}', '{source_column}', {new_version})
            """).collect()

    # Post-save audit: log if any high-confidence auto-mapped fields were lost
    saved_count = len([v for v in mappings.values() if v])
    lost_fields = [k for k, v in mappings.items() if not v]
    if lost_fields:
        try:
            import json as _json
            session.sql(f"""
                INSERT INTO TELEMETRY.APP_EVENTS (EVENT_TYPE, EVENT_SUBTYPE, METADATA)
                SELECT 'WARNING', 'MAPPING_FIELDS_LOST', PARSE_JSON('{_json.dumps({"dataset_id": dataset_id, "lost_fields": lost_fields, "saved_count": saved_count})}')
            """).collect()
        except Exception:
            pass

    # Update lifecycle state in DATA_SOURCE_STATUS
    session.sql(f"""
        UPDATE CONFIG.DATA_SOURCE_STATUS
        SET MAPPING_VERSION = {new_version}, UPDATED_AT = CURRENT_TIMESTAMP()
        WHERE DATASET_ID = '{dataset_id}'
    """).collect()


# ─────────────────────────────────────────────────────────────────────────────
# LOAD EXISTING MAPPINGS (for re-mapping flow)
# ─────────────────────────────────────────────────────────────────────────────

def load_existing_mappings(session, dataset_id: str) -> Dict[str, str]:
    """Load current mappings from CONFIG.COLUMN_MAPPINGS."""
    rows = session.sql(f"""
        SELECT FIELD_NAME, SOURCE_COLUMN
        FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = '{dataset_id}'
    """).collect()
    return {row["FIELD_NAME"]: row["SOURCE_COLUMN"] for row in rows}
