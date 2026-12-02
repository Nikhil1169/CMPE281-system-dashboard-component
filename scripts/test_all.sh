#!/usr/bin/env bash
# make test: the component unit demo. Runs every suite, then prints one summary table.
#   1. pytest   decision tables, backend functions, API contract (every endpoint), WebSocket live channel
#   2. Vitest   frontend components
#   3. Playwright end-to-end main scenario (starts its own backend :8001 and frontend :5174)
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/test-results"
mkdir -p "$OUT"
B=$'\033[1m'; G=$'\033[32m'; R=$'\033[31m'; N=$'\033[0m'

run() { # name, dir, command...
  local name="$1" dir="$2"; shift 2
  echo; echo "${B}=== $name ===${N}"
  ( cd "$dir" && "$@" ) 2>&1 | tee "$OUT/$name.log"
  return "${PIPESTATUS[0]}"
}

run backend "$ROOT/safenest-f1/backend" uv run pytest -v --no-header -p no:cacheprovider --cov=app --cov=stubs --cov-report=term --cov-report=html:"$OUT/backend-coverage"
BE=$?
run frontend "$ROOT/safenest-f1/frontend" npx vitest run --coverage --coverage.reportsDirectory="$OUT/frontend-coverage"
FE=$?
run e2e "$ROOT/safenest-f1/frontend" npx playwright test
E2E=$?

be_line=$(grep -E "passed" "$OUT/backend.log" | tail -1 | tr -d "=" | sed "s/^ *//")
be_cov=$(grep -E "^TOTAL" "$OUT/backend.log" | awk '{print $NF}')
fe_line=$(grep -E "Tests +[0-9]+" "$OUT/frontend.log" | tail -1 | sed 's/^ *//')
fe_cov=$(grep -E "^Statements" "$OUT/frontend.log" | awk '{print $3}')
e2e_line=$(grep -E "[0-9]+ (passed|failed)" "$OUT/e2e.log" | tail -1 | sed 's/^ *//')
live_ms=$(grep -oE "live update visible after [0-9]+ ms" "$OUT/e2e.log" | head -1)

count() { grep -cE "$1" "$OUT/backend.log" || true; }
echo
echo "${B}================ SafeNest dashboard (F1): test summary ================${N}"
printf "%-46s %s\n" "Decision tables (Tables 21-25) + access matrix" "$(count 'test_decision_tables.py::.* PASSED') passed"
printf "%-46s %s\n" "Backend functions (Table 17)" "$(count 'test_functions.py::.* PASSED') passed"
printf "%-46s %s\n" "API contract, every endpoint (Tables 7-9)" "$(count 'test_api_contract.py::.* PASSED') passed"
printf "%-46s %s\n" "WebSocket live channel (Table 10)" "$(count 'test_websocket.py::.* PASSED') passed"
printf "%-46s %s\n" "Backend total" "$be_line   coverage ${be_cov:-n/a}"
printf "%-46s %s\n" "Frontend components (Vitest)" "$fe_line   coverage ${fe_cov:-n/a}"
printf "%-46s %s\n" "End-to-end main scenario (Playwright)" "$e2e_line   ${live_ms}"
echo "Coverage reports: test-results/backend-coverage/index.html, test-results/frontend-coverage/index.html"
if [ $BE -eq 0 ] && [ $FE -eq 0 ] && [ $E2E -eq 0 ]; then
  echo "${G}${B}ALL TESTS PASSED${N}"; exit 0
else
  echo "${R}${B}SOME TESTS FAILED${N} (backend=$BE frontend=$FE e2e=$E2E)"; exit 1
fi
