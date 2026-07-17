# Source-agnostic data abstraction for ASCEND consumer onboarding — registry-driven
# Co-authored with CoCo
"""
Provides a unified DataSource interface so all downstream components
(mapping, validation, preview, activation, ingestion) never branch on
whether data comes from Snowflake tables or staged files.

KEY DESIGN PRINCIPLE:
  No dataset names are hardcoded in Python. All dataset definitions
  come from CONFIG.DATASET_REGISTRY at runtime. Adding new datasets
  requires only metadata changes — no Python modifications.

Extensibility:
  Adding a new source type (Iceberg, Delta, External Tables, connectors)
  means adding a new SOURCE_TYPE constant and implementing get_query_target()
  for that type. No changes needed in mapping, validation, preview, or activation.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ─── Source Types ───────────────────────────────────────────────────────────
SOURCE_TYPE_TABLES = "tables"
SOURCE_TYPE_STAGE = "stage"
SOURCE_TYPE_UPLOAD = "upload"
# Future:
# SOURCE_TYPE_ICEBERG = "iceberg"
# SOURCE_TYPE_DELTA = "delta"
# SOURCE_TYPE_EXTERNAL = "external_table"

SUPPORTED_SOURCE_TYPES = [
    {
        "id": SOURCE_TYPE_TABLES,
        "label": "Existing Snowflake Tables",
        "description": "Point ASCEND at tables already in your Snowflake account.",
        "badge": "Recommended",
        "available": True,
    },
    {
        "id": SOURCE_TYPE_STAGE,
        "label": "Files in Snowflake Stage",
        "description": "Use CSV or Parquet files already stored in a Snowflake Stage.",
        "badge": "",
        "available": True,
    },
    {
        "id": SOURCE_TYPE_UPLOAD,
        "label": "Upload Files",
        "description": "Upload CSV or Parquet files directly from your browser.",
        "badge": "Coming Soon",
        "available": False,
    },
]

# ─── Supported File Formats ─────────────────────────────────────────────────
SUPPORTED_FORMATS = ["csv", "parquet"]
FUTURE_FORMATS = ["json", "iceberg", "delta"]

# ─── Dataset Plausibility Indicators ────────────────────────────────────────
# Used for lightweight pre-mapping validation (non-blocking hints)
DATASET_INDICATORS = {
    "SUPPLIERS": {
        "strong": ["supplier", "vendor", "country", "name"],
        "weak": ["category", "tier", "risk", "lead_time", "quality"],
    },
    "SHIPMENTS": {
        "strong": ["order", "shipment", "po", "delivery", "status", "date"],
        "weak": ["carrier", "tracking", "freight", "eta", "arrival"],
    },
    "INVENTORY": {
        "strong": ["stock", "quantity", "inventory", "material", "qty", "sku"],
        "weak": ["warehouse", "location", "plant", "safety", "reorder"],
    },
}


# ─── Registry Loading ───────────────────────────────────────────────────────

def load_bindable_datasets(session) -> List[dict]:
    """
    Load customer-bindable datasets from CONFIG.DATASET_REGISTRY.
    This is the ONLY source of truth for what datasets ASCEND supports.
    No hardcoded dataset lists exist in Python.
    """
    try:
        rows = session.sql("""
            SELECT DATASET_ID, DISPLAY_NAME, DESCRIPTION, REFERENCE_NAME,
                   IS_REQUIRED, SORT_ORDER, CATEGORY, RAW_TABLE, SOURCE_TYPE
            FROM CONFIG.DATASET_REGISTRY
            WHERE IS_CUSTOMER_BINDABLE = TRUE
              AND ENABLED = TRUE
            ORDER BY SORT_ORDER
        """).collect()
        return [
            {
                "id": row["DATASET_ID"],
                "label": row["DISPLAY_NAME"],
                "description": row["DESCRIPTION"] or "",
                "reference_name": row["REFERENCE_NAME"] or "",
                "required": row["IS_REQUIRED"],
                "category": row["CATEGORY"] if "CATEGORY" in row.as_dict() else "core",
                "raw_table": row["RAW_TABLE"] if "RAW_TABLE" in row.as_dict() else None,
                "source_type": row["SOURCE_TYPE"] if "SOURCE_TYPE" in row.as_dict() else "DEMO",
            }
            for row in rows
        ]
    except Exception:
        # Fallback for environments where registry isn't seeded yet
        return []


def load_dataset_fields(session, dataset_id: str) -> List[dict]:
    """Load field definitions for a dataset from FIELD_REGISTRY."""
    try:
        rows = session.sql(f"""
            SELECT FIELD_NAME, DISPLAY_NAME, DATA_TYPE, IS_REQUIRED,
                   IS_COMPUTED, SYNONYMS, DESCRIPTION
            FROM CONFIG.FIELD_REGISTRY
            WHERE DATASET_ID = '{dataset_id}'
            ORDER BY SORT_ORDER
        """).collect()
        return [row.as_dict() for row in rows]
    except Exception:
        return []


# ─── Data Source Abstractions ───────────────────────────────────────────────

@dataclass
class DatasetRef:
    """A single logical dataset bound to a concrete data source."""
    dataset_id: str
    label: str
    required: bool
    # Table-based binding
    reference_name: str = ""
    # Stage-based binding
    stage_file_path: str = ""
    file_format: str = ""
    # After materialization
    raw_table: str = ""

    def get_query_target(self) -> str:
        """
        Returns the SQL-safe target for SELECT queries.
        Downstream components use this — they never know the source type.
        """
        # After materialization, always use the RAW table
        if self.raw_table:
            return self.raw_table
        # Direct table reference
        if self.reference_name:
            return f"REFERENCE('{self.reference_name}')"
        # Stage file (pre-materialization preview only)
        if self.stage_file_path:
            fmt = self.file_format.upper() if self.file_format else "CSV"
            return (
                f"(SELECT * FROM @REFERENCE('source_stage')/"
                f"{self.stage_file_path} "
                f"(FILE_FORMAT => 'DATA.ASCEND_{fmt}_FORMAT'))"
            )
        return ""

    def is_bound(self) -> bool:
        return bool(self.reference_name or self.stage_file_path or self.raw_table)


@dataclass
class DataSource:
    """
    Unified data source built during onboarding.
    Stored in session_state after the user completes source selection.
    """
    source_type: str = ""
    datasets: Dict[str, DatasetRef] = field(default_factory=dict)

    @property
    def is_configured(self) -> bool:
        return all(
            ds.is_bound() for ds in self.datasets.values() if ds.required
        )

    @property
    def bound_datasets(self) -> List[DatasetRef]:
        return [ds for ds in self.datasets.values() if ds.is_bound()]

    @property
    def required_datasets(self) -> List[DatasetRef]:
        return [ds for ds in self.datasets.values() if ds.required]

    @property
    def missing_datasets(self) -> List[DatasetRef]:
        return [ds for ds in self.datasets.values() if ds.required and not ds.is_bound()]


def build_tables_data_source(registry_datasets: List[dict]) -> DataSource:
    """Build a DataSource for the Tables path from registry metadata."""
    ds = DataSource(source_type=SOURCE_TYPE_TABLES)
    for entry in registry_datasets:
        ds.datasets[entry["id"]] = DatasetRef(
            dataset_id=entry["id"],
            label=entry["label"],
            required=entry["required"],
            reference_name=entry["reference_name"],
        )
    return ds


def build_stage_data_source(registry_datasets: List[dict], file_assignments: Dict[str, str]) -> DataSource:
    """
    Build a DataSource for the Stage path from registry + user file assignments.
    After materialization, raw_table will be set on each DatasetRef.
    """
    ds = DataSource(source_type=SOURCE_TYPE_STAGE)
    for entry in registry_datasets:
        did = entry["id"]
        file_path = file_assignments.get(did, "")
        fmt = ""
        if file_path:
            ext = get_file_extension(file_path)
            fmt = ext if ext in SUPPORTED_FORMATS else ""
        ds.datasets[did] = DatasetRef(
            dataset_id=did,
            label=entry["label"],
            required=entry["required"],
            stage_file_path=file_path,
            file_format=fmt,
        )
    return ds


# ─── Session State Recovery ────────────────────────────────────────────────

def rebuild_data_source_from_config(session) -> Optional[DataSource]:
    """
    Reconstruct a DataSource object from persistent CONFIG tables.
    Used when st.session_state["data_source"] is lost (page refresh, new session).
    Returns None if no datasets are configured in the backend.
    """
    try:
        rows = session.sql("""
            SELECT dr.DATASET_ID, dr.DISPLAY_NAME, dr.IS_REQUIRED, dr.REFERENCE_NAME,
                   dss.RAW_TABLE, dss.CURRENT_MODE, dss.LIFECYCLE_STATE, dss.FILE_FORMAT
            FROM CONFIG.DATASET_REGISTRY dr
            LEFT JOIN CONFIG.DATA_SOURCE_STATUS dss ON dr.DATASET_ID = dss.DATASET_ID
            WHERE dr.IS_CUSTOMER_BINDABLE = TRUE AND dr.ENABLED = TRUE
            ORDER BY dr.SORT_ORDER
        """).collect()
    except Exception:
        return None

    if not rows:
        return None

    # Check if any dataset is in CONSUMER mode (i.e., customer has configured data)
    has_consumer = any(
        row["CURRENT_MODE"] == "CONSUMER" for row in rows
        if row["CURRENT_MODE"] is not None
    )
    if not has_consumer:
        return None

    ds = DataSource(source_type=SOURCE_TYPE_TABLES)
    for row in rows:
        ds.datasets[row["DATASET_ID"]] = DatasetRef(
            dataset_id=row["DATASET_ID"],
            label=row["DISPLAY_NAME"],
            required=row["IS_REQUIRED"],
            reference_name=row["REFERENCE_NAME"] or "",
            raw_table=row["RAW_TABLE"] or "",
        )
    return ds


# ─── Plausibility Detection ─────────────────────────────────────────────────

def assess_dataset_fit(column_names: List[str], dataset_id: str) -> tuple:
    """
    Lightweight heuristic to check if columns look like the expected dataset.
    Returns (confidence: str, message: str).
    confidence: "high", "medium", "low", "unknown"
    Never blocks — only provides hints.
    """
    indicators = DATASET_INDICATORS.get(dataset_id.upper(), {})
    if not indicators:
        return ("unknown", "No heuristics available for this dataset type.")

    cols_lower = [c.lower() for c in column_names]
    cols_joined = " ".join(cols_lower)

    strong_hits = sum(1 for ind in indicators.get("strong", []) if ind in cols_joined)
    weak_hits = sum(1 for ind in indicators.get("weak", []) if ind in cols_joined)

    total_strong = len(indicators.get("strong", []))

    if strong_hits >= 2:
        return ("high", f"Columns match expected patterns ({strong_hits} strong indicators found).")
    elif strong_hits == 1 or weak_hits >= 2:
        return ("medium", f"Some matching columns found. Verify this is the correct dataset.")
    elif weak_hits >= 1:
        return ("low", "Few matching columns detected. This may not be the correct dataset.")
    else:
        return ("low", "No recognizable columns found. Are you sure this is the right file?")


# ─── Query Target Resolution ──────────────────────────────────────────────

def resolve_query_target(session, dataset_id: str) -> str:
    """
    Resolve the effective SQL query target for a dataset.
    Single source of truth: CONFIG.DATA_SOURCE_STATUS.RAW_TABLE.

    For Tables path:  returns the customer FQN (e.g. ASCEND_DB.BRONZE.SUPPLIERS)
    For Stage/Upload:  returns the materialized table (e.g. DATA.RAW_SUPPLIERS)

    Falls back to session state DatasetRef.get_query_target() if DB has no entry.
    Returns empty string if unresolvable (caller should guard).
    """
    # Primary: read from DB (survives session state serialization issues)
    try:
        rows = session.sql(f"""
            SELECT RAW_TABLE FROM CONFIG.DATA_SOURCE_STATUS
            WHERE DATASET_ID = '{dataset_id}' AND CURRENT_MODE = 'CONSUMER'
        """).collect()
        if rows and rows[0]["RAW_TABLE"]:
            return rows[0]["RAW_TABLE"]
    except Exception:
        pass

    # Fallback: session state DatasetRef
    import streamlit as st
    data_source = st.session_state.get("data_source")
    if data_source:
        ds_ref = data_source.datasets.get(dataset_id)
        if ds_ref:
            target = ds_ref.get_query_target()
            if target:
                return target

    return ""


# ─── Utilities ──────────────────────────────────────────────────────────────

def get_file_extension(filename: str) -> str:
    """Extract lowercase file extension."""
    if "." in filename:
        return filename.rsplit(".", 1)[-1].lower()
    return ""


def is_supported_format(filename: str) -> bool:
    """Check if file extension is a currently supported format."""
    return get_file_extension(filename) in SUPPORTED_FORMATS


# ═══════════════════════════════════════════════════════════════════════════════
# UNIFIED ONBOARDING FRAMEWORK
# ═══════════════════════════════════════════════════════════════════════════════

from typing import Tuple
import uuid as _uuid


# ─── Discovered Asset ──────────────────────────────────────────────────────────

@dataclass
class DiscoveredAsset:
    """
    Source-independent representation of a customer data asset.
    Produced by discovery adapters. Consumed by the inference engine.
    """
    name: str
    source_type: str            # TABLE, STAGE, UPLOAD
    source_ref: str             # FQN for tables, relative path for files
    columns: List[str]          # Column names from schema inference
    column_types: Dict[str, str] = field(default_factory=dict)
    row_count: Optional[int] = None
    file_format: str = ""       # CSV, PARQUET (empty for tables)
    size_bytes: int = 0
    modified_at: str = ""
    metadata: Dict = field(default_factory=dict)


# ─── Dataset Suggestion ────────────────────────────────────────────────────────

@dataclass
class DatasetSuggestion:
    """Ranked inference result: which dataset does this asset represent?"""
    asset: DiscoveredAsset
    dataset_id: str
    confidence: float           # 0.0–1.0
    matched_fields: List[str]
    missing_required: List[str]
    total_required: int
    matched_optional: List[str]
    alternatives: List[Tuple[str, float]]
    explanation: str


# ─── Onboarding Session ────────────────────────────────────────────────────────

@dataclass
class OnboardingSession:
    """
    Single state object for the unified onboarding flow.
    Replaces scattered st.session_state keys.
    """
    step: str = "source"            # source, discover, review, materialize, auto_map, activation
    source_type: str = ""           # TABLE, STAGE, UPLOAD
    batch_id: str = field(default_factory=lambda: str(_uuid.uuid4()))
    # Discovery context
    stage_path: str = ""
    database: str = ""
    schema: str = ""
    # Discovered assets
    discovered_assets: List[DiscoveredAsset] = field(default_factory=list)
    # Inference results
    suggestions: List[DatasetSuggestion] = field(default_factory=list)
    # Confirmed assignments: {dataset_id: [DiscoveredAsset, ...]}
    confirmed: Dict[str, list] = field(default_factory=dict)
    # Removed asset indices (for Smart Review — assets user explicitly skipped)
    removed_indices: List[int] = field(default_factory=list)
    # Materialization results: {dataset_id: {status, raw_table, row_count}}
    materialized: Dict[str, dict] = field(default_factory=dict)
    # Mapping results: {dataset_id: {total, mapped, unmapped_fields}}
    mapping_results: Dict[str, dict] = field(default_factory=dict)


# ─── Confidence Thresholds ─────────────────────────────────────────────────────

CONFIDENCE_AUTO_ASSIGN = 0.80
CONFIDENCE_SUGGEST = 0.50
CONFIDENCE_MANUAL = 0.30


# ─── Dataset Inference Engine ──────────────────────────────────────────────────

def _normalize_col(name: str) -> str:
    """Normalize a column name for comparison."""
    return name.lower().replace("-", "_").replace(" ", "_").replace(".", "_").strip()


def _load_field_registry_all(session) -> Dict[str, List[dict]]:
    """
    Load all fields from FIELD_REGISTRY grouped by dataset_id.
    Returns {dataset_id: [{field_name, synonyms, is_required, is_business_key}, ...]}
    """
    try:
        rows = session.sql("""
            SELECT DATASET_ID, FIELD_NAME, SYNONYMS, IS_REQUIRED, IS_COMPUTED,
                   COALESCE(IS_BUSINESS_KEY, FALSE) AS IS_BUSINESS_KEY
            FROM CONFIG.FIELD_REGISTRY
            WHERE IS_COMPUTED = FALSE
            ORDER BY DATASET_ID, SORT_ORDER
        """).collect()
    except Exception:
        return {}

    registry: Dict[str, List[dict]] = {}
    for row in rows:
        did = row["DATASET_ID"]
        synonyms_str = row["SYNONYMS"] or ""
        synonyms = [s.strip().lower() for s in synonyms_str.split(",") if s.strip()]
        entry = {
            "field_name": row["FIELD_NAME"],
            "synonyms": synonyms,
            "is_required": row["IS_REQUIRED"],
            "is_business_key": row["IS_BUSINESS_KEY"],
        }
        registry.setdefault(did, []).append(entry)
    return registry


def _match_column_to_field(col_norm: str, field_entry: dict) -> Tuple[bool, str]:
    """Check if a normalized column matches a field entry. Returns (matched, reason)."""
    field_norm = _normalize_col(field_entry["field_name"])

    # Exact match
    if col_norm == field_norm:
        return True, "exact"

    # Synonym exact match
    for syn in field_entry["synonyms"]:
        if col_norm == _normalize_col(syn):
            return True, f"synonym:{syn}"

    # Normalized substring match for business keys (e.g., "vendor_id" matches "SUPPLIER_ID")
    if field_entry["is_business_key"]:
        # Check if the key suffix matches (e.g., both end in _id)
        if field_norm.endswith("_id") and col_norm.endswith("_id"):
            base_field = field_norm.replace("_id", "")
            base_col = col_norm.replace("_id", "")
            # Check synonyms for the base part
            for syn in field_entry["synonyms"]:
                syn_base = _normalize_col(syn).replace("_id", "")
                if base_col == syn_base:
                    return True, f"key_synonym:{syn}"

    return False, ""


def infer_dataset_assignments(
    session, assets: List[DiscoveredAsset]
) -> List[DatasetSuggestion]:
    """
    Score every discovered asset against ALL datasets in FIELD_REGISTRY.
    Uses business-key-driven weighted scoring:
      Tier 1 (weight=5): Business key matches
      Tier 2 (weight=3): Required field matches
      Tier 3 (weight=1): Optional field matches
      Tier 4 (weight=0.1): Filename keywords (tie-breaker only)
    Returns one DatasetSuggestion per asset, sorted by confidence desc.
    """
    registry = _load_field_registry_all(session)
    if not registry:
        return []

    suggestions = []
    assigned_datasets: Dict[str, DiscoveredAsset] = {}

    for asset in assets:
        cols_norm = [_normalize_col(c) for c in asset.columns]
        name_norm = _normalize_col(asset.name)

        scores: Dict[str, dict] = {}

        for dataset_id, fields in registry.items():
            matched_fields = []
            matched_optional = []
            missing_required = []
            weighted_score = 0.0
            max_score = 0.0

            for f in fields:
                # Determine weight
                if f["is_business_key"]:
                    weight = 5.0
                elif f["is_required"]:
                    weight = 3.0
                else:
                    weight = 1.0

                max_score += weight

                # Try to match any column to this field
                matched = False
                for col_norm in cols_norm:
                    hit, reason = _match_column_to_field(col_norm, f)
                    if hit:
                        matched = True
                        break

                if matched:
                    weighted_score += weight
                    if f["is_required"] or f["is_business_key"]:
                        matched_fields.append(f["field_name"])
                    else:
                        matched_optional.append(f["field_name"])
                elif f["is_required"] or f["is_business_key"]:
                    missing_required.append(f["field_name"])

            # Filename keyword bonus (max +0.05, tie-breaker only)
            filename_bonus = 0.0
            indicators = DATASET_INDICATORS.get(dataset_id.upper(), {})
            for kw in indicators.get("strong", []):
                if kw in name_norm:
                    filename_bonus = min(filename_bonus + 0.02, 0.05)
                    break

            confidence = (weighted_score / max_score + filename_bonus) if max_score > 0 else 0.0
            confidence = min(confidence, 1.0)

            required_fields = [f for f in fields if f["is_required"] or f["is_business_key"]]

            scores[dataset_id] = {
                "confidence": round(confidence, 3),
                "matched_fields": matched_fields,
                "missing_required": missing_required,
                "total_required": len(required_fields),
                "matched_optional": matched_optional,
            }

        # Rank and pick best
        ranked = sorted(scores.items(), key=lambda x: x[1]["confidence"], reverse=True)
        if not ranked:
            continue

        best_id, best_info = ranked[0]
        alternatives = [(did, info["confidence"]) for did, info in ranked[1:4] if info["confidence"] > 0.1]

        # Build explanation
        if best_info["confidence"] >= CONFIDENCE_AUTO_ASSIGN:
            explanation = f"High confidence: {len(best_info['matched_fields'])} key/required fields matched"
        elif best_info["confidence"] >= CONFIDENCE_SUGGEST:
            explanation = f"Moderate confidence: {len(best_info['matched_fields'])} fields matched, {len(best_info['missing_required'])} required fields missing"
        else:
            explanation = f"Low confidence: only {len(best_info['matched_fields'])} fields recognized"

        suggestions.append(DatasetSuggestion(
            asset=asset,
            dataset_id=best_id,
            confidence=best_info["confidence"],
            matched_fields=best_info["matched_fields"],
            missing_required=best_info["missing_required"],
            total_required=best_info["total_required"],
            matched_optional=best_info["matched_optional"],
            alternatives=alternatives,
            explanation=explanation,
        ))

    # Sort by confidence descending
    suggestions.sort(key=lambda s: s.confidence, reverse=True)
    return suggestions


# ─── Discovery Adapters ────────────────────────────────────────────────────────

def _discover_from_tables(session, database: str, schema: str, tables: List[str]) -> List[DiscoveredAsset]:
    """
    Discover assets from granted Snowflake tables.
    Infers schema via SELECT * LIMIT 0.
    """
    assets = []
    for table_name in tables:
        fqn = f'"{database}"."{schema}"."{table_name}"'
        try:
            schema_df = session.sql(f"SELECT * FROM {fqn} LIMIT 0")
            columns = [f.name for f in schema_df.schema.fields]
            col_types = {f.name: str(f.datatype) for f in schema_df.schema.fields}
        except Exception:
            columns = []
            col_types = {}

        # Try to get row count (fast via metadata)
        row_count = None
        try:
            cnt = session.sql(f"SELECT COUNT(*) AS CNT FROM {fqn}").collect()
            row_count = cnt[0]["CNT"] if cnt else None
        except Exception:
            pass

        assets.append(DiscoveredAsset(
            name=table_name,
            source_type="TABLE",
            source_ref=f"{database}.{schema}.{table_name}",
            columns=columns,
            column_types=col_types,
            row_count=row_count,
        ))
    return assets


def _discover_from_stage(session, stage_path: str, files: List[dict]) -> List[DiscoveredAsset]:
    """
    Discover assets from stage files.
    Uses INFER_SCHEMA for column detection.
    files: list of dicts with 'name', 'relative_path', 'size' keys.
    """
    assets = []
    for file_info in files:
        file_name = file_info["name"]
        relative_path = file_info.get("relative_path", file_name)
        ext = get_file_extension(file_name)

        if ext not in SUPPORTED_FORMATS:
            continue

        # Use provider-side file formats (granted to app)
        if ext == "parquet":
            fmt_spec = "'ASCEND_APP_DB.FORMATS.ASCEND_PARQUET_FORMAT'"
        else:
            fmt_spec = "'ASCEND_APP_DB.FORMATS.ASCEND_CSV_FORMAT'"

        stage_file = f"@{stage_path}/{relative_path}"

        # Infer schema
        columns = []
        col_types = {}
        infer_error = ""
        try:
            rows = session.sql(f"""
                SELECT COLUMN_NAME, TYPE
                FROM TABLE(INFER_SCHEMA(
                    LOCATION => '{stage_file}',
                    FILE_FORMAT => {fmt_spec}
                ))
            """).collect()
            for r in rows:
                col_name = r["COLUMN_NAME"]
                col_type = r["TYPE"]
                columns.append(col_name)
                col_types[col_name] = col_type
        except Exception as e:
            # Capture the error for better user messaging
            infer_error = str(e)
            # Fallback: try SELECT LIMIT 0
            try:
                schema_df = session.sql(f"SELECT * FROM {stage_file} (FILE_FORMAT => {fmt_spec}) LIMIT 0")
                columns = [f.name for f in schema_df.schema.fields]
                col_types = {f.name: str(f.datatype) for f in schema_df.schema.fields}
            except Exception:
                pass

        # Build metadata including any schema inference warnings
        asset_metadata = {"stage_path": stage_path}
        if not columns and ext == "csv":
            asset_metadata["warning"] = "CSV schema inference failed. The file may have a malformed header or inconsistent column counts."
            if "header" in infer_error.lower():
                asset_metadata["warning"] = f"CSV header issue: {infer_error[:200]}"

        assets.append(DiscoveredAsset(
            name=file_name,
            source_type="STAGE",
            source_ref=relative_path,
            columns=columns,
            column_types=col_types,
            file_format=ext.upper(),
            size_bytes=file_info.get("size", 0),
            metadata=asset_metadata,
        ))
    return assets


def _discover_from_upload(session, uploaded_files: list) -> List[DiscoveredAsset]:
    """
    Discover assets from uploaded files (future).
    uploaded_files: list of Streamlit UploadedFile objects.
    """
    import pandas as pd
    assets = []
    for f in uploaded_files:
        ext = get_file_extension(f.name)
        if ext not in SUPPORTED_FORMATS:
            continue
        try:
            if ext == "csv":
                df = pd.read_csv(f, nrows=5)
            elif ext == "parquet":
                df = pd.read_parquet(f)
            else:
                continue
            f.seek(0)
            columns = list(df.columns)
            col_types = {col: str(df[col].dtype) for col in df.columns}
        except Exception:
            columns = []
            col_types = {}

        assets.append(DiscoveredAsset(
            name=f.name,
            source_type="UPLOAD",
            source_ref=f.name,
            columns=columns,
            column_types=col_types,
            file_format=ext.upper(),
            size_bytes=f.size,
        ))
    return assets


def discover_assets(session, source_type: str, **kwargs) -> List[DiscoveredAsset]:
    """
    Generic discovery dispatcher.
    Routes to source-specific adapters. Returns unified List[DiscoveredAsset].

    Args:
        source_type: 'TABLE', 'STAGE', 'UPLOAD'
        **kwargs:
            TABLE: database, schema, tables (list of table names)
            STAGE: stage_path, files (list of file info dicts)
            UPLOAD: uploaded_files (list of UploadedFile objects)
    """
    st = source_type.upper()
    if st == "TABLE":
        return _discover_from_tables(
            session,
            database=kwargs["database"],
            schema=kwargs["schema"],
            tables=kwargs["tables"],
        )
    elif st == "STAGE":
        return _discover_from_stage(
            session,
            stage_path=kwargs["stage_path"],
            files=kwargs["files"],
        )
    elif st == "UPLOAD":
        return _discover_from_upload(
            session,
            uploaded_files=kwargs.get("uploaded_files", []),
        )
    else:
        return []


# ─── Materialization Helper ────────────────────────────────────────────────────

def materialize_dataset(session, dataset_id: str, source_type: str,
                        sources: List[dict], batch_id: str) -> dict:
    """
    Call CONFIG.MATERIALIZE_DATASET SQL procedure.
    sources: [{location, format}, ...] — supports multi-file merge.
    Returns the procedure result as a dict.
    """
    import json
    sources_json = json.dumps(sources)
    try:
        rows = session.sql(f"""
            CALL CONFIG.MATERIALIZE_DATASET(
                '{dataset_id}',
                '{source_type}',
                PARSE_JSON('{sources_json}'),
                '{batch_id}'
            )
        """).collect()
        if rows:
            result = rows[0][0]
            if isinstance(result, str):
                return json.loads(result)
            elif hasattr(result, 'as_dict'):
                return result.as_dict()
            return {"status": "SUCCESS", "raw": str(result)}
        return {"status": "ERROR", "error": "No result returned"}
    except Exception as e:
        return {"status": "ERROR", "error": str(e)[:500]}
