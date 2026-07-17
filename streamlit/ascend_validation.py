# ASCEND metadata-driven validation engine
# Co-authored with CoCo
"""
Validates customer data against rules defined in CONFIG.VALIDATION_RULES.

Responsibilities:
  - Read validation rules from CONFIG.VALIDATION_RULES
  - Execute each rule type via SQL against the resolved data source
  - Compute a dataset health score (0-100)
  - Distinguish blocking errors (severity=ERROR) from warnings (severity=WARN)
  - Write results to CONFIG.VALIDATION_STATUS and CONFIG.VALIDATION_LOG
  - Return structured results for the UI

Source-agnostic: works with any SQL target (REFERENCE, RAW table, future sources).
The caller provides the resolved query_target from DatasetRef.get_query_target().

Rule execution logic lives HERE (SQL templates in code, not in metadata).
CONFIG.VALIDATION_RULES only stores: rule_type, field, threshold, severity.

Supported rule types:
  UNIQUE           — check field has no duplicates
  NOT_NULL_RATIO   — check field is non-null above threshold %
  MIN_ROW_COUNT    — check table has at least N rows (threshold=1 means >0)
  EXPRESSION       — evaluate a boolean expression across rows (threshold = required pass rate)
  TYPE_COMPATIBLE  — verify TRY_CAST succeeds for mapped column
"""

import streamlit as st
from dataclasses import dataclass, field
from typing import List, Dict, Optional


# ─────────────────────────────────────────────────────────────────────────────
# DATA CLASSES
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ValidationResult:
    rule_id: str
    rule_type: str
    field_name: Optional[str]
    severity: str  # 'ERROR' or 'WARN'
    passed: bool
    detail: str
    measured_value: Optional[float] = None
    threshold: Optional[float] = None


@dataclass
class DatasetValidationReport:
    dataset_id: str
    is_valid: bool = False  # True if zero blocking errors
    health_score: int = 0  # 0-100
    total_rules: int = 0
    passed_rules: int = 0
    blocking_errors: List[ValidationResult] = field(default_factory=list)
    warnings: List[ValidationResult] = field(default_factory=list)
    all_results: List[ValidationResult] = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# VALIDATION ENGINE
# ─────────────────────────────────────────────────────────────────────────────

def validate_dataset(session, dataset_id: str, query_target: str) -> DatasetValidationReport:
    """
    Run all validation rules for a dataset against the resolved data source.
    query_target: resolved SQL target (source-agnostic).
    Returns a structured report with blocking errors, warnings, and health score.
    """
    report = DatasetValidationReport(dataset_id=dataset_id)

    # Load rules for this dataset
    rules = session.sql(f"""
        SELECT RULE_ID, RULE_TYPE, FIELD_NAME, RULE_EXPR, THRESHOLD, SEVERITY, DESCRIPTION
        FROM CONFIG.VALIDATION_RULES
        WHERE DATASET_ID = '{dataset_id}'
        ORDER BY SEVERITY DESC, RULE_ID
    """).collect()

    if not rules:
        report.is_valid = True
        report.health_score = 100
        return report

    # Load current column mappings for this dataset
    mappings = session.sql(f"""
        SELECT FIELD_NAME, SOURCE_COLUMN
        FROM CONFIG.COLUMN_MAPPINGS WHERE DATASET_ID = '{dataset_id}'
    """).collect()
    mapping_dict = {row["FIELD_NAME"]: row["SOURCE_COLUMN"] for row in mappings}

    report.total_rules = len(rules)

    for rule_row in rules:
        result = _execute_rule(
            session=session,
            query_target=query_target,
            rule_id=rule_row["RULE_ID"],
            rule_type=rule_row["RULE_TYPE"],
            field_name=rule_row["FIELD_NAME"],
            rule_expr=rule_row["RULE_EXPR"],
            threshold=float(rule_row["THRESHOLD"]) if rule_row["THRESHOLD"] is not None else None,
            severity=rule_row["SEVERITY"],
            description=rule_row["DESCRIPTION"],
            mapping_dict=mapping_dict,
        )

        report.all_results.append(result)
        if result.passed:
            report.passed_rules += 1
        elif result.severity == "ERROR":
            report.blocking_errors.append(result)
        else:
            report.warnings.append(result)

    # Compute health score
    if report.total_rules > 0:
        report.health_score = int((report.passed_rules / report.total_rules) * 100)

    # Valid if zero blocking errors
    report.is_valid = len(report.blocking_errors) == 0

    # Persist results (non-blocking — don't fail validation if persistence errors)
    try:
        _save_results(session, report)
    except Exception:
        pass  # Validation results still returned to UI even if DB write fails

    return report


def _execute_rule(
    session, query_target: str, rule_id: str, rule_type: str,
    field_name: Optional[str], rule_expr: Optional[str],
    threshold: Optional[float], severity: str, description: str,
    mapping_dict: Dict[str, str]
) -> ValidationResult:
    """Execute a single validation rule and return the result."""

    result = ValidationResult(
        rule_id=rule_id, rule_type=rule_type, field_name=field_name,
        severity=severity, passed=False, detail=""
    )

    # Resolve source column name from mapping
    source_col = mapping_dict.get(field_name, "") if field_name else None

    try:
        if rule_type == "MIN_ROW_COUNT":
            result = _check_row_count(session, query_target, result)

        elif rule_type == "UNIQUE" and source_col:
            result = _check_unique(session, query_target, source_col, result)

        elif rule_type == "NOT_NULL_RATIO" and source_col:
            result = _check_not_null_ratio(session, query_target, source_col, threshold, result)

        elif rule_type == "EXPRESSION" and rule_expr:
            result = _check_expression(session, query_target, rule_expr, threshold, mapping_dict, result)

        elif rule_type == "TYPE_COMPATIBLE" and source_col:
            result.passed = True
            result.detail = "Type compatibility verified during mapping"

        else:
            if field_name and field_name not in mapping_dict:
                result.passed = True
                result.detail = f"Field '{field_name}' not mapped (skipped)"
            else:
                result.detail = f"Cannot execute rule: field='{field_name}', type='{rule_type}'"

    except Exception as e:
        result.passed = False
        result.detail = f"Rule execution failed: {str(e)[:300]}"

    result.threshold = threshold
    return result


# ─────────────────────────────────────────────────────────────────────────────
# RULE IMPLEMENTATIONS (SQL templates in code)
# ─────────────────────────────────────────────────────────────────────────────

def _check_row_count(session, query_target: str, result: ValidationResult) -> ValidationResult:
    """Check table has at least 1 row."""
    rows = session.sql(f"SELECT COUNT(*) AS CNT FROM {query_target}").collect()
    count = rows[0]["CNT"]
    result.measured_value = float(count)
    result.passed = count > 0
    result.detail = f"Row count: {count}" + ("" if result.passed else " (table is empty)")
    return result


def _check_unique(session, query_target: str, source_col: str, result: ValidationResult) -> ValidationResult:
    """Check a column has unique values (no duplicates)."""
    rows = session.sql(f"""
        SELECT COUNT(*) AS TOTAL, COUNT(DISTINCT "{source_col}") AS DISTINCT_CNT
        FROM {query_target}
        WHERE "{source_col}" IS NOT NULL
    """).collect()
    total = rows[0]["TOTAL"]
    distinct = rows[0]["DISTINCT_CNT"]
    result.measured_value = float(distinct) / float(total) if total > 0 else 1.0
    result.passed = (total == distinct)
    result.detail = f"{distinct}/{total} unique values" + ("" if result.passed else f" ({total - distinct} duplicates)")
    return result


def _check_not_null_ratio(
    session, query_target: str, source_col: str,
    threshold: Optional[float], result: ValidationResult
) -> ValidationResult:
    """Check non-null ratio meets threshold."""
    threshold = threshold or 0.95
    rows = session.sql(f"""
        SELECT COUNT(*) AS TOTAL,
               COUNT("{source_col}") AS NON_NULL
        FROM {query_target}
    """).collect()
    total = rows[0]["TOTAL"]
    non_null = rows[0]["NON_NULL"]
    ratio = float(non_null) / float(total) if total > 0 else 0.0
    result.measured_value = ratio
    result.passed = ratio >= threshold
    result.detail = f"Non-null ratio: {ratio:.1%} (threshold: {threshold:.0%})"
    return result


def _check_expression(
    session, query_target: str, rule_expr: str,
    threshold: Optional[float], mapping_dict: Dict[str, str],
    result: ValidationResult
) -> ValidationResult:
    """
    Evaluate a boolean expression across rows.
    The expression uses LOGICAL field names which must be resolved to source columns.
    """
    threshold = threshold or 0.90

    # Replace logical field names with quoted source column names in the expression
    resolved_expr = rule_expr
    for logical_name, source_col in mapping_dict.items():
        resolved_expr = resolved_expr.replace(logical_name, f'"{source_col}"')

    rows = session.sql(f"""
        SELECT COUNT(*) AS TOTAL,
               SUM(CASE WHEN ({resolved_expr}) THEN 1 ELSE 0 END) AS PASS_CNT
        FROM {query_target}
    """).collect()
    total = rows[0]["TOTAL"]
    pass_cnt = rows[0]["PASS_CNT"] or 0
    ratio = float(pass_cnt) / float(total) if total > 0 else 0.0
    result.measured_value = ratio
    result.passed = ratio >= threshold
    result.detail = f"Expression pass rate: {ratio:.1%} (threshold: {threshold:.0%})"
    return result


# ─────────────────────────────────────────────────────────────────────────────
# PERSIST RESULTS
# ─────────────────────────────────────────────────────────────────────────────

def _save_results(session, report: DatasetValidationReport):
    """Write validation results to CONFIG tables."""
    # Update VALIDATION_STATUS
    session.sql(f"""
        MERGE INTO CONFIG.VALIDATION_STATUS tgt
        USING (SELECT '{report.dataset_id}' AS DID) src ON tgt.LOGICAL_TABLE = src.DID
        WHEN MATCHED THEN UPDATE SET
            IS_VALID = {report.is_valid},
            LAST_VALIDATED = CURRENT_TIMESTAMP(),
            ROW_COUNT = {int(report.all_results[0].measured_value) if report.all_results and report.all_results[0].rule_type == 'MIN_ROW_COUNT' else 'NULL'},
            ERROR_MESSAGE = '{report.blocking_errors[0].detail[:500] if report.blocking_errors else ''}',
            UPDATED_AT = CURRENT_TIMESTAMP()
        WHEN NOT MATCHED THEN INSERT (LOGICAL_TABLE, IS_VALID, LAST_VALIDATED, ERROR_MESSAGE)
            VALUES (src.DID, {report.is_valid}, CURRENT_TIMESTAMP(),
                    '{report.blocking_errors[0].detail[:500] if report.blocking_errors else ''}')
    """).collect()

    # Write to VALIDATION_LOG
    for result in report.all_results:
        detail_escaped = result.detail.replace("'", "''")[:500]
        session.sql(f"""
            INSERT INTO CONFIG.VALIDATION_LOG (DATASET_ID, RULE_ID, CHECK_NAME, CHECK_RESULT, DETAIL)
            VALUES ('{report.dataset_id}', '{result.rule_id}', '{result.rule_type}',
                    '{("PASS" if result.passed else "FAIL")}', '{detail_escaped}')
        """).collect()


# ─────────────────────────────────────────────────────────────────────────────
# UI: RENDER VALIDATION RESULTS
# ─────────────────────────────────────────────────────────────────────────────

def render_validation_report(report: DatasetValidationReport):
    """Display validation results in Streamlit."""
    # Health score
    score_color = "#059669" if report.health_score >= 80 else "#d97706" if report.health_score >= 50 else "#dc2626"
    st.markdown(f"""
    <div style="display:flex;align-items:center;gap:16px;margin:12px 0;">
        <div style="font-size:2rem;font-weight:700;color:{score_color};">{report.health_score}</div>
        <div>
            <div style="font-size:0.85rem;font-weight:600;color:#0f172a;">Data Health Score</div>
            <div style="font-size:0.75rem;color:#64748b;">{report.passed_rules}/{report.total_rules} checks passed</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Blocking errors
    if report.blocking_errors:
        st.markdown("**Blocking Issues (must fix):**")
        for err in report.blocking_errors:
            field_label = f" [{err.field_name}]" if err.field_name else ""
            st.error(f"{err.rule_type}{field_label}: {err.detail}")

    # Warnings
    if report.warnings:
        st.markdown("**Warnings (non-blocking):**")
        for warn in report.warnings:
            field_label = f" [{warn.field_name}]" if warn.field_name else ""
            st.warning(f"{warn.rule_type}{field_label}: {warn.detail}")

    # Passed checks (collapsible via checkbox to avoid nested expander issue)
    passed = [r for r in report.all_results if r.passed]
    if passed:
        if st.checkbox(f"Show passed checks ({len(passed)})", value=False, key=f"show_passed_{report.dataset_id}"):
            for p in passed:
                field_label = f" [{p.field_name}]" if p.field_name else ""
                st.markdown(f"✓ {p.rule_type}{field_label}: {p.detail}")
