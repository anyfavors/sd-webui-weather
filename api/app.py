import os
import json
import requests
from datetime import datetime, timedelta
from flask import Flask, jsonify, request
from PIL import Image, ImageDraw, ImageFont
import io
import base64
from pathlib import Path
import time
from functools import wraps

app = Flask(__name__)

# Configuration
WEATHER_LAT = os.getenv('WEATHER_LAT', '56.0364')
WEATHER_LON = os.getenv('WEATHER_LON', '12.6136')
WEATHER_LOCATION = os.getenv('WEATHER_LOCATION', 'Helsingør')
OLLAMA_HOST = os.getenv('OLLAMA_HOST', 'http://ollama.ai.svc.cluster.local:11434')
SD_HOST = os.getenv('SD_HOST', 'http://sd-webui.ai.svc.cluster.local:7860')
STORAGE_PATH = Path('/data/weather-art')
API_TOKEN = os.getenv('API_TOKEN', 'changeme')

# Rate limiting
last_generation = None
RATE_LIMIT_MINUTES = 30

WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
    80: "Slight rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    85: "Slight snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with slight hail", 99: "Thunderstorm with heavy hail"
}

SEVERE_WEATHER_CODES = [63, 65, 73, 75, 82, 86, 95, 96, 99]

STYLE_PROMPTS = {
    'fantasy': 'mystical, magical, ethereal, dreamlike, enchanted atmosphere',
    'photorealistic': 'photorealistic, ultra detailed, natural lighting, cinematic',
    'minimalist': 'minimalist, simple, clean lines, subtle colors, zen atmosphere',
    'abstract': 'abstract, artistic interpretation, bold colors, expressive',
    'dramatic': 'dramatic lighting, intense atmosphere, powerful, epic scale'
}

def rate_limit(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        global last_generation
        if last_generation:
            elapsed = (datetime.now() - last_generation).total_seconds() / 60
            if elapsed < RATE_LIMIT_MINUTES:
                return jsonify({
                    'status': 'error',
                    'message': f'Rate limited. Please wait {int(RATE_LIMIT_MINUTES - elapsed)} more minutes.'
                }), 429
        return f(*args, **kwargs)
    return decorated_function

def fetch_weather():
    """Fetch weather from Open-Meteo API"""
    url = f"https://api.open-meteo.com/v1/forecast"
    params = {
        'latitude': WEATHER_LAT,
        'longitude': WEATHER_LON,
        'current': 'temperature_2m,relative_humidity_2m,weathercode,windspeed_10m',
        'daily': 'temperature_2m_max,temperature_2m_min',
        'timezone': 'Europe/Copenhagen'
    }
    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()
    data = response.json()
    
    current = data['current']
    daily = data['daily']
    
    return {
        'temperature': round(current['temperature_2m'], 1),
        'humidity': current['relative_humidity_2m'],
        'wind_speed': round(current['windspeed_10m'], 1),
        'condition': WEATHER_CODES.get(current['weathercode'], 'Unknown'),
        'condition_code': current['weathercode'],
        'temp_max': round(daily['temperature_2m_max'][0], 1),
        'temp_min': round(daily['temperature_2m_min'][0], 1),
        'timestamp': current['time'],
        'location': WEATHER_LOCATION,
        'is_severe': current['weathercode'] in SEVERE_WEATHER_CODES
    }

def generate_prompt(weather, style='mixed'):
    """Generate artistic prompt using Ollama"""
    hour = datetime.now().hour
    season = ['Winter', 'Winter', 'Spring', 'Spring', 'Spring', 'Summer', 
             'Summer', 'Summer', 'Autumn', 'Autumn', 'Autumn', 'Winter'][datetime.now().month - 1]
    time_of_day = 'night' if hour < 6 or hour > 20 else 'morning' if hour < 12 else 'afternoon' if hour < 18 else 'evening'
    
    # Auto-select dramatic style for severe weather
    if weather['is_severe'] and style == 'mixed':
        style = 'dramatic'
    
    style_instruction = STYLE_PROMPTS.get(style, 'mix photorealistic elements with fantasy and artistic flair')
    
    context = f"""Weather in {weather['location']}:
- Condition: {weather['condition']}
- Temperature: {weather['temperature']}°C
- Time: {time_of_day}
- Season: {season}
{'- SEVERE WEATHER ALERT' if weather['is_severe'] else ''}

Create a vivid, artistic image prompt that captures this weather. Style: {style_instruction}
The prompt should evoke the mood and atmosphere of the current weather conditions.
Keep it under 100 words. Focus on visual details, lighting, atmosphere, and mood.
Do not include any text, labels, or overlays in the scene description."""
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = requests.post(
                f"{OLLAMA_HOST}/api/generate",
                json={
                    'model': 'qwen2.5:3b',
                    'prompt': context,
                    'stream': False
                },
                timeout=60
            )
            response.raise_for_status()
            return response.json()['response'].strip()
        except Exception as e:
            if attempt == max_retries - 1:
                raise
            time.sleep(2)

def generate_image(prompt, width=1920, height=1080):
    """Generate image using Stable Diffusion WebUI API with retry logic"""
    payload = {
        'prompt': f"{prompt}, masterpiece, best quality, highly detailed, 8k",
        'negative_prompt': 'text, watermark, signature, username, people, faces, cars, buildings, low quality, blurry, distorted, ugly, deformed, oversaturated',
        'steps': 30,
        'cfg_scale': 7,
        'width': width,
        'height': height,
        'sampler_name': 'DPM++ 2M Karras'
    }
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = requests.post(
                f"{SD_HOST}/sdapi/v1/txt2img",
                json=payload,
                timeout=180
            )
            response.raise_for_status()
            result = response.json()
            
            # Decode base64 image
            image_data = base64.b64decode(result['images'][0])
            return Image.open(io.BytesIO(image_data))
        except requests.exceptions.Timeout:
            # Try lower resolution on timeout
            if width > 1280 and attempt < max_retries - 1:
                print(f"Timeout at {width}x{height}, retrying with lower resolution...")
                width = 1280
                height = 720
                payload['width'] = width
                payload['height'] = height
                continue
            raise
        except Exception as e:
            if attempt == max_retries - 1:
                raise
            time.sleep(5)

def create_overlay(image, weather):
    """Add weather overlay to image"""
    overlay = Image.new('RGBA', image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    # Scale fonts based on image size
    scale = image.width / 1920
    try:
        font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(48 * scale))
        font_medium = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", int(36 * scale))
        font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", int(28 * scale))
    except:
        font_large = ImageFont.load_default()
        font_medium = ImageFont.load_default()
        font_small = ImageFont.load_default()
    
    # Top banner
    banner_height = int(120 * scale)
    draw.rectangle([(0, 0), (image.width, banner_height)], fill=(255, 255, 255, 200))
    
    # Location and temp
    padding = int(30 * scale)
    draw.text((padding, int(20 * scale)), weather['location'], fill=(0, 0, 0), font=font_large)
    draw.text((padding, int(70 * scale)), f"{weather['temperature']}°C", fill=(0, 0, 0), font=font_medium)
    
    # Condition
    draw.text((image.width - int(400 * scale), int(40 * scale)), weather['condition'], fill=(0, 0, 0), font=font_medium)
    
    # Bottom strip
    strip_height = int(80 * scale)
    draw.rectangle([(0, image.height - strip_height), (image.width, image.height)], fill=(255, 255, 255, 200))
    
    # Details
    details = f"High: {weather['temp_max']}°C  Low: {weather['temp_min']}°C  Humidity: {weather['humidity']}%  Wind: {weather['wind_speed']} km/h"
    draw.text((padding, image.height - int(60 * scale)), details, fill=(0, 0, 0), font=font_small)
    
    # Composite
    result = Image.alpha_composite(image.convert('RGBA'), overlay)
    return result.convert('RGB')

def save_variants(base_image, weather, prompt):
    """Save all image variants"""
    timestamp = datetime.now().strftime('%Y-%m-%d-%H%M')
    current_dir = STORAGE_PATH / 'current'
    archive_dir = STORAGE_PATH / 'archive' / timestamp
    
    current_dir.mkdir(parents=True, exist_ok=True)
    archive_dir.mkdir(parents=True, exist_ok=True)
    
    # Full HD - no overlay
    base_image.save(current_dir / 'full-hd.png')
    base_image.save(archive_dir / 'full-hd.png')
    
    # E-ink (800x480) - no overlay
    eink = base_image.resize((800, 480), Image.Resampling.LANCZOS)
    eink.save(current_dir / 'eink.png')
    eink.save(archive_dir / 'eink.png')
    
    # E-ink with overlay
    eink_overlay = create_overlay(eink, weather)
    eink_overlay.save(current_dir / 'eink-overlay.png')
    eink_overlay.save(archive_dir / 'eink-overlay.png')
    
    # Web (1200x800)
    web = base_image.resize((1200, 800), Image.Resampling.LANCZOS)
    web.save(current_dir / 'web.png')
    web.save(archive_dir / 'web.png')
    
    # Web with overlay
    web_overlay = create_overlay(web, weather)
    web_overlay.save(current_dir / 'web-overlay.png')
    web_overlay.save(archive_dir / 'web-overlay.png')
    
    # Save metadata
    metadata = {
        'timestamp': timestamp,
        'weather': weather,
        'prompt': prompt,
        'base_resolution': f"{base_image.width}x{base_image.height}",
        'variants': {
            'full_hd': str(current_dir / 'full-hd.png'),
            'eink': str(current_dir / 'eink.png'),
            'eink_overlay': str(current_dir / 'eink-overlay.png'),
            'web': str(current_dir / 'web.png'),
            'web_overlay': str(current_dir / 'web-overlay.png')
        }
    }
    
    with open(STORAGE_PATH / 'metadata.json', 'w') as f:
        json.dump(metadata, f, indent=2)
    
    # Update history
    history_file = STORAGE_PATH / 'history.json'
    history = []
    if history_file.exists():
        with open(history_file, 'r') as f:
            history = json.load(f)
    
    history.append(metadata)
    
    # Keep only last 7 days
    cutoff = datetime.now() - timedelta(days=7)
    history = [h for h in history if datetime.strptime(h['timestamp'], '%Y-%m-%d-%H%M') > cutoff]
    
    with open(history_file, 'w') as f:
        json.dump(history, f, indent=2)
    
    return metadata

@app.route('/generate', methods=['POST'])
@rate_limit
def generate():
    """Generate new weather art"""
    global last_generation
    
    # Optional style parameter
    style = request.json.get('style', 'mixed') if request.is_json else 'mixed'
    
    try:
        weather = fetch_weather()
        prompt = generate_prompt(weather, style)
        image = generate_image(prompt)
        metadata = save_variants(image, weather, prompt)
        last_generation = datetime.now()
        return jsonify({'status': 'success', 'metadata': metadata})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/latest', methods=['GET'])
def latest():
    """Get latest image metadata"""
    metadata_file = STORAGE_PATH / 'metadata.json'
    if not metadata_file.exists():
        return jsonify({'status': 'error', 'message': 'No images generated yet'}), 404
    
    with open(metadata_file, 'r') as f:
        return jsonify(json.load(f))

@app.route('/history', methods=['GET'])
def history():
    """Get image history"""
    history_file = STORAGE_PATH / 'history.json'
    if not history_file.exists():
        return jsonify([])
    
    with open(history_file, 'r') as f:
        return jsonify(json.load(f))

@app.route('/health', methods=['GET'])
def health():
    """Service health check with component status"""
    health_status = {
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'components': {}
    }
    
    # Check Ollama
    try:
        response = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=5)
        health_status['components']['ollama'] = 'healthy' if response.ok else 'unhealthy'
    except:
        health_status['components']['ollama'] = 'unreachable'
        health_status['status'] = 'degraded'
    
    # Check SD WebUI
    try:
        response = requests.get(f"{SD_HOST}/sdapi/v1/sd-models", timeout=5)
        health_status['components']['sd_webui'] = 'healthy' if response.ok else 'unhealthy'
    except:
        health_status['components']['sd_webui'] = 'unreachable'
        health_status['status'] = 'degraded'
    
    # Check last generation
    metadata_file = STORAGE_PATH / 'metadata.json'
    if metadata_file.exists():
        with open(metadata_file, 'r') as f:
            metadata = json.load(f)
            last_gen = datetime.strptime(metadata['timestamp'], '%Y-%m-%d-%H%M')
            hours_since = (datetime.now() - last_gen).total_seconds() / 3600
            health_status['last_generation'] = {
                'timestamp': metadata['timestamp'],
                'hours_ago': round(hours_since, 1)
            }
            if hours_since > 6:
                health_status['status'] = 'degraded'
                health_status['warning'] = 'No generation in over 6 hours'
    else:
        health_status['last_generation'] = None
        health_status['warning'] = 'No images generated yet'
    
    status_code = 200 if health_status['status'] == 'healthy' else 503
    return jsonify(health_status), status_code

@app.route('/status', methods=['GET'])
def status():
    """Service configuration info"""
    return jsonify({
        'status': 'online',
        'ollama': OLLAMA_HOST,
        'sd_webui': SD_HOST,
        'location': f"{WEATHER_LOCATION} ({WEATHER_LAT}, {WEATHER_LON})",
        'rate_limit_minutes': RATE_LIMIT_MINUTES,
        'available_styles': list(STYLE_PROMPTS.keys())
    })

if __name__ == '__main__':
    STORAGE_PATH.mkdir(parents=True, exist_ok=True)
    app.run(host='0.0.0.0', port=5000)
