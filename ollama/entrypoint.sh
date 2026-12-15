#!/bin/sh
# ollama/entrypoint.sh – Auto-starts Ollama and pulls Gemma 4 (gemma3:4b ~4GB)
set -eu

rm -f /tmp/ollama-model-ready

# Start the server in background
ollama serve &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true' INT TERM

# Wait for the Ollama REST API to become available
echo "[ollama] Waiting for Ollama server to be ready..."
until ollama list >/dev/null 2>&1; do
  sleep 2
done
echo "[ollama] Server ready."

# Pull primary model (Gemma 4 / gemma3:4b ~4GB)
MODEL="${OLLAMA_MODEL:-gemma3:4b}"
echo "[ollama] Pulling model: $MODEL"
ollama pull "$MODEL"
echo "[ollama] Model $MODEL ready."

# Optionally pull a secondary model (e.g. an embedding model)
if [ -n "${OLLAMA_EXTRA_MODEL:-}" ] && [ "$OLLAMA_EXTRA_MODEL" != "$MODEL" ]; then
  echo "[ollama] Pulling extra model: $OLLAMA_EXTRA_MODEL"
  ollama pull "$OLLAMA_EXTRA_MODEL"
fi

# Signal healthcheck that the model is ready
touch /tmp/ollama-model-ready
echo "[ollama] All models ready. Container is healthy."

# Keep container alive by waiting on the server PID
wait "$server_pid"
