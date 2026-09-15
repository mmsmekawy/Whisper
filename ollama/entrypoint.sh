#!/bin/sh

ollama serve &

OLLAMA_PID=$!

echo "Waiting for Ollama..."

until ollama list >/dev/null 2>&1; do
    sleep 1
done

echo "Ollama is ready."

if ! ollama list | grep -q "qwen2.5:7b"; then
    echo "Qwen 2.5 7B not found. Pulling..."
    ollama pull qwen2.5:7b
else
    echo "Qwen 2.5 7B already exists."
fi

echo "Qwen is ready."

wait $OLLAMA_PID