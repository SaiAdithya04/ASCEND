#!/bin/bash
# ASCEND Native App — Validated Patch Deployment
# Uploads files, validates staged Python files, then creates patch.
# Aborts if any validation fails (truncation, syntax errors).
set -e

STAGE="@ASCEND_APP_DB.STAGES.APP_SRC_STAGE"
PKG="ASCEND_NATIVE_APP__PKG"
APP="ASCEND_TEST_APP"
VERSION="V1_0"
LOCAL_ROOT="/workspace/ASCEND_NATIVE_APP"
VERIFY_DIR="/tmp/deploy_verify_$$"
CONNECTION="default"

echo "═══════════════════════════════════════════════════"
echo " ASCEND Native App — Validated Deployment"
echo "═══════════════════════════════════════════════════"

# Step 1: Upload all files to stage
echo ""
echo "▶ Step 1: Uploading files to stage..."
snow stage copy "$LOCAL_ROOT/App/setup.sql" "$STAGE/" --overwrite --connection $CONNECTION 2>&1 | grep -E "UPLOADED|ERROR"
snow stage copy "$LOCAL_ROOT/App/manifest.yml" "$STAGE/" --overwrite --connection $CONNECTION 2>&1 | grep -E "UPLOADED|ERROR"
snow stage copy "$LOCAL_ROOT/App/README.md" "$STAGE/" --overwrite --connection $CONNECTION 2>&1 | grep -E "UPLOADED|ERROR"

for py_file in "$LOCAL_ROOT/streamlit/"*.py; do
    snow stage copy "$py_file" "$STAGE/streamlit/" --overwrite --connection $CONNECTION 2>&1 | grep -E "UPLOADED|ERROR"
done

echo "  ✓ All files uploaded"

# Step 2: Validate every Python file
echo ""
echo "▶ Step 2: Validating staged Python files..."
mkdir -p "$VERIFY_DIR"
ERRORS=0

for py_file in "$LOCAL_ROOT/streamlit/"*.py; do
    filename=$(basename "$py_file")
    local_lines=$(wc -l < "$py_file")
    local_size=$(wc -c < "$py_file")

    # Download from stage
    snow stage copy "$STAGE/streamlit/$filename" "$VERIFY_DIR/" --connection $CONNECTION 2>&1 > /dev/null

    if [ ! -f "$VERIFY_DIR/$filename" ]; then
        echo "  ✗ $filename — FAILED: could not download from stage"
        ERRORS=$((ERRORS + 1))
        continue
    fi

    staged_lines=$(wc -l < "$VERIFY_DIR/$filename")
    staged_size=$(wc -c < "$VERIFY_DIR/$filename")

    # Compare line counts
    if [ "$local_lines" -ne "$staged_lines" ]; then
        echo "  ✗ $filename — LINE COUNT MISMATCH: local=$local_lines staged=$staged_lines"
        ERRORS=$((ERRORS + 1))
        continue
    fi

    # Compare file sizes (allow small variance for line endings)
    size_diff=$((staged_size - local_size))
    if [ "${size_diff#-}" -gt 100 ]; then
        echo "  ✗ $filename — SIZE MISMATCH: local=$local_size staged=$staged_size (diff=$size_diff)"
        ERRORS=$((ERRORS + 1))
        continue
    fi

    # Syntax validation
    if ! python3 -m py_compile "$VERIFY_DIR/$filename" 2>&1; then
        echo "  ✗ $filename — SYNTAX ERROR (see above)"
        ERRORS=$((ERRORS + 1))
        continue
    fi

    echo "  ✓ $filename — OK (lines=$staged_lines, size=$staged_size, syntax=valid)"
done

# Cleanup
rm -rf "$VERIFY_DIR"

# Step 3: Gate deployment
echo ""
if [ "$ERRORS" -gt 0 ]; then
    echo "═══════════════════════════════════════════════════"
    echo " ✗ DEPLOYMENT ABORTED: $ERRORS validation error(s)"
    echo "═══════════════════════════════════════════════════"
    exit 1
fi

echo "▶ Step 3: All validations passed. Creating patch..."
snow sql -q "ALTER APPLICATION PACKAGE $PKG ADD PATCH FOR VERSION $VERSION USING '$STAGE'" --connection $CONNECTION 2>&1

echo ""
echo "▶ Step 4: Upgrading application..."
snow sql -q "ALTER APPLICATION $APP UPGRADE USING VERSION $VERSION" --connection $CONNECTION 2>&1

echo ""
echo "═══════════════════════════════════════════════════"
echo " ✓ Deployment complete"
echo "═══════════════════════════════════════════════════"
