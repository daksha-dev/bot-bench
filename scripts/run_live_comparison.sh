#!/bin/bash
# BI Benchmark — Live System Comparison (Mode B)
#
# Runs all three adapters against the full atomic task suite with
# claude-sonnet-4-6 as the fixed LLM (Mode B: fixed orchestration, varying LLM).
#
# Prerequisites:
#   OpenClaw:  Gateway running on localhost:4000
#   PicoClaw:  picoclaw binary on PATH
#   KiloClaw:  KILO_API_KEY and KILO_AGENT_ID environment variables set
#
# Usage:
#   bash scripts/run_live_comparison.sh
#   bash scripts/run_live_comparison.sh --tasks-dir tasks/atomic/
#   bash scripts/run_live_comparison.sh --llm gpt-4o
#
# Output:
#   runs/openclaw_claude_YYYYMMDD.json
#   runs/picoclaw_claude_YYYYMMDD.json
#   runs/kiloclaw_claude_YYYYMMDD.json
#   leaderboard/latest_matrix.json

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

# --- Configurable options ---
LLM="${BI_LLM:-claude-sonnet-4-6}"
TASKS_DIR="${BI_TASKS_DIR:-tasks/atomic/}"
MODE="${BI_MODE:-B}"
MAX_STEPS="${BI_MAX_STEPS:-30}"
DATE_TAG=$(date +%Y%m%d)

# Parse CLI args
while [[ $# -gt 0 ]]; do
    case $1 in
        --llm) LLM="$2"; shift 2 ;;
        --tasks-dir) TASKS_DIR="$2"; shift 2 ;;
        --mode) MODE="$2"; shift 2 ;;
        --max-steps) MAX_STEPS="$2"; shift 2 ;;
        *) echo "Unknown arg: $1"; exit 1 ;;
    esac
done

echo "============================================================"
echo "BI Benchmark — Live Comparison Run"
echo "  LLM:       $LLM"
echo "  Tasks dir: $TASKS_DIR"
echo "  Mode:      $MODE"
echo "  Max steps: $MAX_STEPS"
echo "  Date tag:  $DATE_TAG"
echo "============================================================"
echo ""

mkdir -p runs leaderboard

SUCCESSFUL_RUNS=()

# ── OpenClaw ─────────────────────────────────────────────────────────────────
echo "[1/3] Running OpenClaw (sandbox_intercept)..."
OPENCLAW_OUT="runs/openclaw_${LLM//-/_}_${DATE_TAG}.json"

if python -m runner.runner run \
    --adapter openclaw \
    --llm "$LLM" \
    --mode "$MODE" \
    --tasks-dir "$TASKS_DIR" \
    --max-steps "$MAX_STEPS" \
    --output "$OPENCLAW_OUT"; then
    echo "      OK: $OPENCLAW_OUT"
    SUCCESSFUL_RUNS+=("$OPENCLAW_OUT")
else
    echo "      WARN: OpenClaw run failed or gateway not available. Skipping."
fi

echo ""

# ── PicoClaw ─────────────────────────────────────────────────────────────────
echo "[2/3] Running PicoClaw (mcp_server)..."
PICOCLAW_OUT="runs/picoclaw_${LLM//-/_}_${DATE_TAG}.json"

if python -m runner.runner run \
    --adapter picoclaw \
    --llm "$LLM" \
    --mode "$MODE" \
    --tasks-dir "$TASKS_DIR" \
    --max-steps "$MAX_STEPS" \
    --output "$PICOCLAW_OUT"; then
    echo "      OK: $PICOCLAW_OUT"
    SUCCESSFUL_RUNS+=("$PICOCLAW_OUT")
else
    echo "      WARN: PicoClaw run failed or binary not found. Skipping."
fi

echo ""

# ── KiloClaw ─────────────────────────────────────────────────────────────────
echo "[3/3] Running KiloClaw (output_only)..."
KILOCLAW_OUT="runs/kiloclaw_${LLM//-/_}_${DATE_TAG}.json"

if [[ -z "${KILO_API_KEY:-}" ]] || [[ -z "${KILO_AGENT_ID:-}" ]]; then
    echo "      SKIP: KILO_API_KEY or KILO_AGENT_ID not set."
else
    if python -m runner.runner run \
        --adapter kiloclaw \
        --llm "$LLM" \
        --mode "$MODE" \
        --tasks-dir "$TASKS_DIR" \
        --max-steps "$MAX_STEPS" \
        --output "$KILOCLAW_OUT"; then
        echo "      OK: $KILOCLAW_OUT"
        SUCCESSFUL_RUNS+=("$KILOCLAW_OUT")
    else
        echo "      WARN: KiloClaw run failed. Skipping."
    fi
fi

echo ""

# ── Build comparison matrix ───────────────────────────────────────────────────
if [[ ${#SUCCESSFUL_RUNS[@]} -eq 0 ]]; then
    echo "No successful runs — matrix not built."
    exit 1
fi

echo "[4/4] Building comparison matrix from ${#SUCCESSFUL_RUNS[@]} run(s)..."
python -m runner.runner matrix \
    --runs-dir runs/ \
    --output leaderboard/latest_matrix.json

echo ""
echo "============================================================"
echo "Comparison run complete."
echo "Matrix: leaderboard/latest_matrix.json"
echo "Open leaderboard/index.html to view results."
echo "============================================================"
