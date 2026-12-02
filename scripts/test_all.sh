#!/usr/bin/env bash
# make test: the component unit demo. Runs every suite, then prints one summary table.
#   1. pytest   decision tables, backend functions, API contract (every endpoint), WebSocket live channel
#   2. Vitest   frontend components and pages
#   3. Playwright end-to-end main scenario (starts its own backend :8001 and frontend :5174)
#   3b. F2 device manager pytest suite (fakes for F4, Redis and MQTT; no stack needed)
#   4. F3 alert monitor pytest suite (mock classifier, temp SQLite; no Ollama needed)
#   5. F4 data service pytest suite (needs the Docker stack: it runs inside the f4 image against Postgres/Mongo/Redis;
#      skipped, and reported as skipped, when the stack is not up)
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
run f3 "$ROOT/safenest-f3" env MODEL_ADAPTER=mock uv run --quiet --no-project --python 3.12 \
  --with-requirements backend/requirements.txt python -m pytest tests -v -p no:cacheprovider -m "not ollama" \
  --cov=backend/app --cov=ai --cov-report=term
F3=$?
run f2 "$ROOT/safenest-f2" uv run --quiet --no-project --python 3.12 --with-requirements requirements-dev.txt \
  --with pytest-cov python -m pytest -v -p no:cacheprovider --cov=app --cov-report=term
F2=$?
if docker compose -f "$ROOT/docker-compose.yml" ps --status running --services 2>/dev/null | grep -qx f4; then
  run f4 "$ROOT" docker compose run --rm --no-deps -T -v "$ROOT/safenest-f4/service:/app" f4 \
    sh -c "pip install -q --root-user-action=ignore -r requirements-dev.txt && pytest -v -p no:cacheprovider"
  F4=$?
else
  echo "F4 suite skipped: the Docker stack is not running (make demo)" | tee "$OUT/f4.log"; F4=skip
fi

be_line=$(grep -E "passed" "$OUT/backend.log" | tail -1 | tr -d "=" | sed "s/^ *//")
be_cov=$(grep -E "^TOTAL" "$OUT/backend.log" | awk '{print $NF}')
fe_line=$(grep -E "Tests +[0-9]+" "$OUT/frontend.log" | tail -1 | sed 's/^ *//')
fe_cov=$(grep -E "^Statements" "$OUT/frontend.log" | awk '{print $3}')
e2e_line=$(grep -E "[0-9]+ (passed|failed)" "$OUT/e2e.log" | tail -1 | sed 's/^ *//')
live_ms=$(grep -oE "live update visible after [0-9]+ ms" "$OUT/e2e.log" | head -1)

count() { grep -cE "$1" "$OUT/backend.log" || true; }
echo
f2_line=$(grep -E "(passed|failed)" "$OUT/f2.log" | tail -1 | tr -d "=" | sed "s/^ *//")
f2_cov=$(grep -E "^TOTAL" "$OUT/f2.log" | awk '{print $NF}')
f3_line=$(grep -E "(passed|failed)" "$OUT/f3.log" | tail -1 | tr -d "=" | sed "s/^ *//")
f3_cov=$(grep -E "^TOTAL" "$OUT/f3.log" | awk '{print $NF}')
f4_line=$(grep -E "(passed|failed|skipped)" "$OUT/f4.log" | tail -1 | tr -d "=" | sed "s/^ *//")
echo "${B}================ SafeNest platform: test summary ================${N}"
echo "${B}F1 System Dashboard${N}"
printf "%-46s %s\n" "Decision tables (Tables 21-25) + access matrix" "$(count 'test_decision_tables.py::.* PASSED') passed"
printf "%-46s %s\n" "Backend functions (Table 17)" "$(count 'test_functions.py::.* PASSED') passed"
printf "%-46s %s\n" "API contract, every endpoint (Tables 7-9)" "$(count 'test_api_contract.py::.* PASSED') passed"
printf "%-46s %s\n" "WebSocket live channel (Table 10)" "$(count 'test_websocket.py::.* PASSED') passed"
printf "%-46s %s\n" "F3 integration (Tables 23 x 45, L1-L10)" "$(count 'test_f3_integration.py::.* PASSED') passed"
printf "%-46s %s\n" "F4 integration (Table 53, adapters)" "$(count 'test_f4_integration.py::.* PASSED') passed"
printf "%-46s %s\n" "F3/F4 screens (roles, escalate, links)" "$(count 'test_neighbor_screens.py::.* PASSED') passed"
printf "%-46s %s\n" "Backend total" "$be_line   coverage ${be_cov:-n/a}"
printf "%-46s %s\n" "Frontend components + pages (Vitest)" "$fe_line   coverage ${fe_cov:-n/a}"
printf "%-46s %s\n" "End-to-end main scenario (Playwright)" "$e2e_line   ${live_ms}"
echo "${B}F2 Device Manager${N}"
printf "%-46s %s\n" "Rules + API (pytest)" "$f2_line   coverage ${f2_cov:-n/a}"
echo "${B}F3 Alert Monitor${N}"
printf "%-46s %s\n" "Unit + integration (pytest)" "$f3_line   coverage ${f3_cov:-n/a}"
echo "${B}F4 Data Management${N}"
printf "%-46s %s\n" "Service tests against live DBs (pytest)" "$f4_line"
echo "Coverage reports: test-results/backend-coverage/index.html, test-results/frontend-coverage/index.html"
if [ $BE -eq 0 ] && [ $FE -eq 0 ] && [ $E2E -eq 0 ] && [ $F2 -eq 0 ] && [ $F3 -eq 0 ] && { [ "$F4" = 0 ] || [ "$F4" = skip ]; }; then
  if [ "$F4" = skip ]; then echo "${G}${B}ALL RUN TESTS PASSED${N} (F4 skipped: stack not running)"; else echo "${G}${B}ALL TESTS PASSED${N}"; fi
  exit 0
else
  echo "${R}${B}SOME TESTS FAILED${N} (backend=$BE frontend=$FE e2e=$E2E f2=$F2 f3=$F3 f4=$F4)"; exit 1
fi
