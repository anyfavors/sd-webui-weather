FROM python:3.10-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    git \
    wget \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Clone Stable Diffusion WebUI
WORKDIR /app
RUN git clone https://github.com/AUTOMATIC1111/stable-diffusion-webui.git sd-webui

WORKDIR /app/sd-webui

# Create models directory (will be overridden by volume mount)
RUN mkdir -p models

# Trigger initial setup to pre-install dependencies
# This will fail but will install most dependencies
RUN python launch.py --skip-torch-cuda-test --exit || true

# Models will be mounted at /models at runtime
VOLUME /models

EXPOSE 7860

# Default environment variables
ENV NVIDIA_VISIBLE_DEVICES=all
ENV NVIDIA_DRIVER_CAPABILITIES=compute,utility
ENV COMMANDLINE_ARGS="--skip-torch-cuda-test"

# Startup script to symlink models and launch
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
