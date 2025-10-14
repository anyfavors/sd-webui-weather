FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Copy and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY app.py .

# Create data directory
RUN mkdir -p /data/weather-art

EXPOSE 5000

CMD ["python", "app.py"]
```

**3. Create `api/app.py`:**

(The entire Flask app from the ConfigMap - I'll paste it in next message to keep this readable)

**4. Create `api/requirements.txt`:**
```
Flask==3.0.0
requests==2.31.0
Pillow==10.1.0
