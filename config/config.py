"""
Configuration file for the Elderly Home Automation System
"""

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# GPIO Pin Configuration
GPIO_PINS = {
    'DHT22_DATA': 4,        # DHT22 sensor data pin (GPIO 4 = physical Pin 7)
    'LED_RED': 18,          # Red LED PWM pin
    'LED_GREEN': 19,        # Green LED PWM pin
    'LED_BLUE': 20,         # Blue LED PWM pin
    'FAN_MOTOR': 21,        # Fan motor control pin (single pin mode)
    # L298 Motor Driver pins (use these if using L298 driver)
    'FAN_ENA': 21,          # L298 Enable A pin (PWM for speed control) - Same as FAN_MOTOR
    'FAN_IN1': 26,          # L298 Input 1 pin (direction control)
    'FAN_IN2': 27,          # L298 Input 2 pin (direction control)
    'SOS_BUTTON': 22,       # Emergency SOS button
    'BUZZER': 25,           # Buzzer for alerts
}

# MQTT Configuration
MQTT_CONFIG = {
    'BROKER_HOST': os.getenv('MQTT_BROKER_HOST', 'localhost'),
    'BROKER_PORT': int(os.getenv('MQTT_BROKER_PORT', 1883)),
    'USERNAME': os.getenv('MQTT_USERNAME', ''),
    'PASSWORD': os.getenv('MQTT_PASSWORD', ''),
    'CLIENT_ID': 'elderly_home_automation',
    'TOPICS': {
        'TEMPERATURE': 'home/sensors/temperature',
        'HUMIDITY': 'home/sensors/humidity',
        'LIGHTING': 'home/actuators/lighting',
        'FAN': 'home/actuators/fan',
        'EMERGENCY': 'home/emergency',
        'WEATHER': 'home/weather',
        'NOTIFICATIONS': 'home/notifications'
    }
}

# Weather API Configuration
WEATHER_CONFIG = {
    'API_URL': 'https://data.weather.gov.hk/api/v1/',
    'API_KEY': os.getenv('WEATHER_API_KEY', ''),
    'LOCATION': 'Hong Kong',
    'UPDATE_INTERVAL': 300,  # 5 minutes
    'RAIN_THRESHOLD': 50     # Rain probability threshold for reminders
}

# Twilio Configuration for Emergency Alerts
#
# CHANNEL controls how SOS alerts are dispatched:
#   'sms'      - SMS only (requires Geo Permissions + paid/verified Twilio
#                number for international destinations)
#   'whatsapp' - WhatsApp only via the Twilio Sandbox or a paid WhatsApp
#                Sender. Default sandbox From-number is +14155238886.
#                Each recipient must opt-in once by sending the sandbox
#                join code from their WhatsApp.
#   'both'     - Send SMS AND WhatsApp to every emergency contact.
# NOTE: Real credentials must be supplied via the .env file at the project
# root (which is gitignored). The empty-string fallbacks below ensure no
# secrets are baked into the repository.
TWILIO_CONFIG = {
    'ACCOUNT_SID': os.getenv('TWILIO_ACCOUNT_SID', ''),
    'AUTH_TOKEN': os.getenv('TWILIO_AUTH_TOKEN', ''),
    'FROM_NUMBER': os.getenv('TWILIO_FROM_NUMBER', ''),
    'WHATSAPP_FROM': os.getenv('TWILIO_WHATSAPP_FROM', '+14155238886'),
    'CHANNEL': os.getenv('EMERGENCY_CHANNEL', 'sms').strip().lower(),
    'EMERGENCY_NUMBERS': [
        os.getenv('EMERGENCY_NUMBER_1', ''),
        os.getenv('EMERGENCY_NUMBER_2', '')
    ]
}

# Database Configuration
DATABASE_CONFIG = {
    'DB_PATH': 'home_automation.db',
    'BACKUP_INTERVAL': 3600,  # 1 hour
    'MAX_BACKUPS': 7
}

# GUI Configuration
GUI_CONFIG = {
    'WINDOW_TITLE': 'Elderly Home Automation',
    'WINDOW_SIZE': '1024x600',  # Optimized for Waveshare 7-inch 1024x600 display
    'FONT_SIZE_LARGE': 24,      # Optimized for 1024x600 display
    'FONT_SIZE_MEDIUM': 18,     # Optimized for 1024x600 display
    'FONT_SIZE_SMALL': 12,      # Reduced to fit all sections
    'BUTTON_HEIGHT': 50,        # Reduced for better fit
    'BUTTON_WIDTH': 120,        # Reduced for better fit
    'THEME': 'elderly_friendly'
}

# Sensor Configuration
SENSOR_CONFIG = {
    'DHT22_POLL_INTERVAL': 5,  # seconds between successful poll cycles (DHT22 needs >= ~2s between reads)
    # After monitor thread starts, wait before first read (sensor stabilisation)
    'DHT22_STARTUP_DELAY_SEC': 2.0,
    # Per poll cycle: number of read attempts before giving up until next cycle
    'DHT22_READ_RETRIES': 4,
    # Pause between retries (seconds); DHT22 timing often improves with ~1s between tries
    'DHT22_RETRY_DELAY_SEC': 1.0,
    'DATA_LOG_INTERVAL': 60,   # seconds
    'TEMPERATURE_THRESHOLD_HIGH': 30,
    'TEMPERATURE_THRESHOLD_LOW': 18,
    'HUMIDITY_THRESHOLD_HIGH': 80,
    'HUMIDITY_THRESHOLD_LOW': 30
}

# Actuator Configuration
ACTUATOR_CONFIG = {
    'PWM_FREQUENCY': 1000,     # Hz
    'FAN_MAX_SPEED': 100,      # Percentage
    'FAN_MIN_SPEED': 20,       # Percentage
    'LED_MAX_BRIGHTNESS': 100, # Percentage
    'LED_MIN_BRIGHTNESS': 10   # Percentage
}

# Voice Configuration
VOICE_CONFIG = {
    'LANGUAGE': 'en-US',
    'VOICE_RATE': 150,
    'VOICE_VOLUME': 0.8,
    'COMMAND_TIMEOUT': 5,      # seconds
    'LISTENING_TIMEOUT': 3     # seconds
}

# Security Configuration
SECURITY_CONFIG = {
    'ENCRYPTION_KEY': os.getenv('ENCRYPTION_KEY', ''),
    'JWT_SECRET': os.getenv('JWT_SECRET', ''),
    'SESSION_TIMEOUT': 3600,   # 1 hour
    'MAX_LOGIN_ATTEMPTS': 3
}

# Logging Configuration
LOGGING_CONFIG = {
    'LOG_LEVEL': 'INFO',
    'LOG_FILE': 'home_automation.log',
    'MAX_LOG_SIZE': 10485760,  # 10MB
    'BACKUP_COUNT': 5
}

