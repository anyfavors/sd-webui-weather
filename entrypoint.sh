#!/bin/bash
set -e

# Symlink models directory to volume mount
if [ -d "/models" ]; then
    rm -rf /app/sd-webui/models
    ln -s /models /app/sd-webui/models
    echo "Models directory linked to /models"
fi

# Copy config if provided
if [ -f "/config/config.json" ]; then
    cp /config/config.json /app/sd-webui/config.json
    echo "Config loaded from /config/config.json"
fi

echo "Starting Stable Diffusion WebUI..."
echo "COMMANDLINE_ARGS: $COMMANDLINE_ARGS"

# Launch SD WebUI
exec python launch.py \
    --listen \
    --port 7860 \
    --api \
    --medvram \
    --opt-split-attention \
    --no-half-vae \
    --xformers \
    --enable-insecure-extension-access \
    $COMMANDLINE_ARGS
