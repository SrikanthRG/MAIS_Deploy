#!/bin/sh
# ollama/entrypoint.sh (TUKE KPI Student PaaS / Coolify reference copy)
# Starts Ollama and optionally pulls a compact model when OLLAMA_PULL_ON_START=true.
set -eu

rm -f /tmp/ollama-model-ready

ollama serve &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true' INT TERM

echo "[ollama] Waiting for Ollama server to be ready..."
until ollama list >/dev/null 2>&1; do
  sleep 2
done
echo "[ollama] Server ready."

if [ "${OLLAMA_PULL_ON_START:-true}" = "true" ]; then
  MODEL="${OLLAMA_MODEL:-gemma3:1b}"
  echo "[ollama] Pulling model: $MODEL"
  ollama pull "$MODEL"
  echo "[ollama] Model $MODEL ready."

  if [ -n "${OLLAMA_EXTRA_MODEL:-}" ] && [ "$OLLAMA_EXTRA_MODEL" != "$MODEL" ]; then
    echo "[ollama] Pulling extra model: $OLLAMA_EXTRA_MODEL"
    ollama pull "$OLLAMA_EXTRA_MODEL"
  fi
else
  echo "[ollama] OLLAMA_PULL_ON_START=${OLLAMA_PULL_ON_START:-false} – skipping model pull (backend uses deterministic fallback)."
fi

touch /tmp/ollama-model-ready
echo "[ollama] Ready. Container is healthy."

wait "$server_pid"
