#!/usr/bin/env bash
# scripts/demo.sh — Demo environment setup for recording
#
# Usage:
#   bash scripts/demo.sh          # Start all services (Docker)
#   bash scripts/demo.sh --local  # Start without Docker (requires venv active)
#   bash scripts/demo.sh --stop   # Stop Docker services
#
# Requirements:
#   - Docker Desktop (default) or Python venv active (--local)
#   - .env file with ANTHROPIC_API_KEY set

set -euo pipefail

MODE="docker"
STOP=false

for arg in "$@"; do
  case $arg in
    --local) MODE="local" ;;
    --stop)  STOP=true ;;
  esac
done

API_URL="http://localhost:8000"
WEB_URL="http://localhost:3000"

# ── Stop mode ─────────────────────────────────────────────────────────────────
if $STOP; then
  echo "⏹  Stopping Docker services..."
  docker compose down
  echo "✓  Done."
  exit 0
fi

# ── Preflight checks ──────────────────────────────────────────────────────────
if [ ! -f ".env" ]; then
  echo "✗  .env not found. Copy .env.example → .env and set ANTHROPIC_API_KEY."
  exit 1
fi

if ! grep -q "ANTHROPIC_API_KEY=sk-" .env 2>/dev/null; then
  echo "✗  ANTHROPIC_API_KEY not set in .env"
  exit 1
fi

# ── Docker mode ───────────────────────────────────────────────────────────────
if [ "$MODE" = "docker" ]; then
  echo "🐳  Building and starting Docker services (api + qdrant + web)..."
  docker compose up -d --build

  echo -n "⏳  Waiting for API health check"
  for i in $(seq 1 30); do
    if curl -sf "$API_URL/health" > /dev/null 2>&1; then
      echo " ✓"
      break
    fi
    echo -n "."
    sleep 2
  done

  echo ""
  echo "✓  Services ready:"
  echo "   API  → $API_URL/docs"
  echo "   Web  → $WEB_URL"
  echo ""
  echo "💡  Demo inputs (copy-paste into the web UI):"
  echo ""
  echo "  [광고 검토 탭]"
  echo "  입력: 100% 치료 보장! 반드시 낫습니다. 안 나으면 전액 환불."
  echo "  카테고리: 의료"
  echo ""
  echo "  입력: 안과 검진 프로그램: 시력·안압 검사. 전문의가 결과 설명."
  echo "  카테고리: 의료 (통과 케이스)"
  echo ""
  echo "  [광고 생성 탭]"
  echo "  제품: 스마일라식"
  echo "  혜택: 빠른 회복, 흉터 없음, 정밀 기술"
  echo "  톤: 신뢰감있는"
  echo ""

# ── Local mode ────────────────────────────────────────────────────────────────
else
  echo "🐍  Starting FastAPI locally..."
  uvicorn apps.api.main:app --host 0.0.0.0 --port 8000 --reload &
  API_PID=$!

  echo "🌐  Starting Next.js locally..."
  cd apps/web && npm run dev &
  WEB_PID=$!
  cd - > /dev/null

  echo ""
  echo "✓  Services started (Ctrl+C to stop):"
  echo "   API  → $API_URL/docs  [pid $API_PID]"
  echo "   Web  → $WEB_URL       [pid $WEB_PID]"

  trap "kill $API_PID $WEB_PID 2>/dev/null; echo '⏹  Stopped.'" INT TERM
  wait
fi
