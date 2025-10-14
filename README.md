# Stable Diffusion WebUI for Weather Art

Pre-built Docker image for [AUTOMATIC1111's Stable Diffusion WebUI](https://github.com/AUTOMATIC1111/stable-diffusion-webui) optimized for Kubernetes deployment with GPU support.

## Features

- Python 3.10 base
- Pre-installed system dependencies (OpenGL, glib)
- SD WebUI pre-cloned and dependencies cached
- GPU-ready with NVIDIA runtime support
- Optimized for low VRAM (3GB+) with `--medvram` and `--opt-split-attention`
- API enabled for programmatic image generation
- Models mounted via external volume

## Usage

### Docker Run

```bash
docker run -d \
  --gpus all \
  -p 7860:7860 \
  -v /path/to/models:/models \
  ghcr.io/anyfavors/sd-webui-weather:latest
```

### Kubernetes

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: sd-webui
spec:
  replicas: 1
  selector:
    matchLabels:
      app: sd-webui
  template:
    metadata:
      labels:
        app: sd-webui
    spec:
      runtimeClassName: nvidia
      containers:
      - name: sd-webui
        image: ghcr.io/anyfavors/sd-webui-weather:latest
        ports:
        - containerPort: 7860
        env:
        - name: NVIDIA_VISIBLE_DEVICES
          value: all
        - name: NVIDIA_DRIVER_CAPABILITIES
          value: compute,utility
        resources:
          requests:
            nvidia.com/gpu: "1"
          limits:
            nvidia.com/gpu: "1"
        securityContext:
          privileged: true
        volumeMounts:
        - name: models
          mountPath: /models
      volumes:
      - name: models
        persistentVolumeClaim:
          claimName: sd-models-storage
```

## Volume Mounts

- `/models` - SD models directory (mount your PVC here)
- `/config` - Optional config directory for `config.json`

## Environment Variables

- `COMMANDLINE_ARGS` - Additional command-line arguments (default: `--skip-torch-cuda-test`)
- `NVIDIA_VISIBLE_DEVICES` - GPU visibility (default: `all`)
- `NVIDIA_DRIVER_CAPABILITIES` - NVIDIA capabilities (default: `compute,utility`)

## Model Downloads

Place your models in the mounted `/models` volume:

```
/models/
  ├── Stable-diffusion/
  │   └── realisticVisionV20_v20.safetensors
  └── VAE/
      └── vae-ft-mse-840000-ema-pruned.safetensors
```

Models are NOT included in the image and must be provided via volume mount.

## API Usage

Generate images via HTTP POST to `http://localhost:7860/sdapi/v1/txt2img`:

```bash
curl -X POST http://localhost:7860/sdapi/v1/txt2img \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "a beautiful sunset over the ocean",
    "steps": 30,
    "width": 512,
    "height": 512
  }'
```

## Building Locally

```bash
git clone https://github.com/anyfavors/sd-webui-weather.git
cd sd-webui-weather
docker build -t sd-webui-weather .
```

## License

This image packages AUTOMATIC1111's Stable Diffusion WebUI. See [upstream license](https://github.com/AUTOMATIC1111/stable-diffusion-webui/blob/master/LICENSE.txt).
