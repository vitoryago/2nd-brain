#!/usr/bin/env bash
# Live sandbox check: launches a floating test-only window and drives it with
# real model calls, then with instant shortcuts, typing, Return and scrolling.
# It spends one real model task and briefly moves the pointer inside the lab.
# Requirements: macOS permissions, OPENROUTER_API_KEY, display at least 900x700.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [ -z "${OPENROUTER_API_KEY:-}" ]; then
  echo "Defina OPENROUTER_API_KEY para rodar o teste com o modelo real." >&2
  exit 2
fi

make setup >/dev/null
swiftc -O tests/SkydiveTestLab.swift -o bin/skydive-test-lab -framework AppKit
LOG="$(mktemp -t skydive-lab-log)"
OUT="$(mktemp -t skydive-lab-out)"
export SKYDIVE_TEST_LOG="$LOG"
export SKYDIVE_TEST_STAY_FRONT=1
./bin/skydive-test-lab >"$OUT" 2>&1 &
LAB_PID=$!
cleanup() {
  kill "$LAB_PID" 2>/dev/null || true
  wait "$LAB_PID" 2>/dev/null || true
  rm -f "$OUT" "$LOG"
}
trap cleanup EXIT

for _ in $(seq 1 40); do
  if grep -q "ready" "$LOG" 2>/dev/null; then break; fi
  sleep 0.2
done
if ! grep -q "ready" "$LOG" 2>/dev/null; then
  echo "A janela de teste não abriu." >&2
  cat "$OUT" >&2 || true
  exit 1
fi

echo "1/3 · Tarefa com o modelo ao vivo (gasta uma chamada real)..."
.venv/bin/skydive run "Clique no botão laranja 'Clique aqui' e depois digite 'Skydive funcionou' no campo de texto." --live --max-steps 7 >/dev/null
grep -q "click 1" "$LOG" || { echo "Falhou: o clique não chegou à janela." >&2; cat "$LOG" >&2; exit 1; }
grep -q "text=Skydive funcionou" "$LOG" || { echo "Falhou: o texto não chegou à janela." >&2; cat "$LOG" >&2; exit 1; }
echo "   ok: clique e digitação chegaram."

echo "2/3 · Atalhos: selecionar tudo, digitar com acento e Enter..."
.venv/bin/skydive run "pressione cmd+a" --live --json >/dev/null
.venv/bin/skydive run "digite: ação, coração! café" --live --json >/dev/null
.venv/bin/skydive run "pressione enter" --live --json >/dev/null
grep -q "text=ação, coração! café" "$LOG" || { echo "Falhou: o texto com acento não chegou." >&2; cat "$LOG" >&2; exit 1; }
grep -q "submit=ação, coração! café" "$LOG" || { echo "Falhou: o Enter não chegou." >&2; cat "$LOG" >&2; exit 1; }
echo "   ok: atalhos, acentos e Enter chegaram."

echo "3/3 · Rolagem na área de teste..."
SIZE="$(.venv/bin/skydive doctor --json)"
SCREEN_W="$(printf '%s' "$SIZE" | .venv/bin/python -c 'import sys,json; print(int(json.load(sys.stdin)["screen"]["width"]))')"
SCREEN_H="$(printf '%s' "$SIZE" | .venv/bin/python -c 'import sys,json; print(int(json.load(sys.stdin)["screen"]["height"]))')"
X=$(( SCREEN_W / 2 ))
Y=$(( SCREEN_H / 2 + 137 ))
printf '{"actions":[{"type":"move","x":%d,"y":%d}]}' "$X" "$Y" | ./bin/skydive-native run >/dev/null
sleep 0.25
.venv/bin/skydive run "role para baixo 2" --live --json >/dev/null
sleep 0.6
grep -q "scroll y=" "$LOG" || { echo "Falhou: a rolagem não chegou à área de rolagem." >&2; cat "$LOG" >&2; exit 1; }
echo "   ok: rolagem chegou."

echo
echo "Tudo passou. Registro da janela de teste:"
cat "$LOG"
