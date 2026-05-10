# Hong Kong Observatory (HKO) Weather Service Integration Guide

## Overview

This guide explains the robust Python module for integrating the Hong Kong Observatory (HKO) Open Data API into the Elderly Home Automation System. The module provides real-time weather data, forecasts, warnings, and health recommendations tailored for elderly users.

## Features

1. **Current Local Weather**: Temperature, humidity, and wind speed for configurable districts
2. **Weather Forecast**: 9-day weather forecast with daily min/max temperatures
3. **Weather Warnings**: Active warning signals (Typhoon, Rainstorm, Cold/Hot Weather)
4. **UV Index**: Real-time UV index readings and levels
5. **Health Recommendations**: Smart advice based on weather conditions
6. **Offline Support**: Caching mechanism for when internet is unavailable
7. **Background Threading**: Non-blocking updates for GUI applications

## Installation

The module uses the `requests` library which should already be in your requirements:

```bash
pip install requests
```

## Module Structure

### WeatherService Class

Located in: `raspberry_pi/utils/weather_service.py`

#### Initialization

```python
from utils.weather_service import WeatherService

# Create service with default district (Kwun Tong)
weather_service = WeatherService()

# Or specify a district
weather_service = WeatherService(district="Central")

# With callback for updates
def on_weather_update(weather_data):
    print(f"New weather: {weather_data}")

weather_service = WeatherService(
    weather_callback=on_weather_update,
    district="Tsim Sha Tsui"
)
```

#### Key Methods

##### Fetching Weather Data

```python
# Fetch all weather data (current, forecast, warnings, UV)
success = weather_service.fetch_all_weather_data()

# Fetch specific data types
current = weather_service.fetch_current_weather()
forecast = weather_service.fetch_forecast(days=7)
warnings = weather_service.fetch_warnings()
uv_index = weather_service.fetch_uv_index()
```

##### Getting Data

```python
# Get current weather
current = weather_service.get_current_weather()
# Returns: {
#     'location': 'Kwun Tong',
#     'temperature': 25.5,
#     'humidity': 65.0,
#     'wind_speed': 15,
#     'wind_direction': 'NE',
#     'pressure': 1013.25,
#     'weather_condition': 'Partly Cloudy',
#     'timestamp': '2024-01-15T10:30:00'
# }

# Get forecast
forecast = weather_service.get_forecast(days=7)
# Returns: {
#     'location': 'Kwun Tong',
#     'forecast_days': 7,
#     'forecast': [
#         {
#             'date': '2024-01-15',
#             'temperature_high': 28,
#             'temperature_low': 22,
#             'weather_condition': 'Sunny',
#             'humidity_high': 80,
#             'humidity_low': 60,
#             'wind_speed': 'Light',
#             'rain_probability': 20
#         },
#         ...
#     ]
# }

# Get warnings
warnings = weather_service.get_warnings()
# Returns: [
#     {
#         'type': 'typhoon',
#         'code': 'TC8',
#         'description': 'Typhoon Signal No. 8',
#         'level': 'high',
#         'timestamp': '2024-01-15T10:30:00'
#     }
# ]

# Get UV index
uv = weather_service.get_uv_index()
# Returns: {
#     'index': 6,
#     'level': 'High',
#     'timestamp': '2024-01-15T10:30:00'
# }
```

##### Health Recommendations

```python
# Generate health advice
advice = weather_service.generate_health_advice()
# Returns messages like:
# - "It is hot today. Please wear sunscreen and drink plenty of water."
# - "It is raining. Please remember to bring an umbrella if you go out."
# - "The temperature is low. Please wear extra layers to stay warm."
# - "Extreme weather warning in effect. Please stay indoors and stay safe."
# - "The weather is pleasant today. Good for a walk!"
```

##### Background Monitoring

```python
# Start background monitoring (updates every 5 minutes by default)
weather_service.start_monitoring()

# Or specify custom interval (in seconds)
weather_service.start_monitoring(update_interval=600)  # 10 minutes

# Stop monitoring
weather_service.stop_monitoring()
```

## Integration with Tkinter GUI

### Background Threading Pattern

The weather service runs in a background thread to avoid freezing the GUI. Here's the recommended pattern:

```python
import tkinter as tk
from utils.weather_service import WeatherService

class WeatherGUI:
    def __init__(self, root):
        self.root = root
        
        # Initialize service with callback
        self.weather_service = WeatherService(
            weather_callback=self._on_weather_update,
            district="Kwun Tong"
        )
        
        # Create GUI elements
        self.temp_label = tk.Label(root, text="--°C")
        self.advice_label = tk.Label(root, text="Loading...")
        
        # Fetch initial data
        self._update_weather()
        
        # Start background monitoring
        self.weather_service.start_monitoring()
    
    def _on_weather_update(self, weather_data):
        """
        Callback runs in background thread.
        Use root.after() for thread-safe GUI updates.
        """
        self.root.after(0, self._update_gui, weather_data)
    
    def _update_gui(self, weather_data):
        """
        Update GUI elements (runs in main thread)
        """
        temp = weather_data.get('temperature')
        if temp:
            self.temp_label.config(text=f"{temp:.1f}°C")
        
        advice = self.weather_service.generate_health_advice()
        self.advice_label.config(text=advice)
    
    def _update_weather(self):
        """Manually trigger update"""
        import threading
        
        def fetch():
            self.weather_service.fetch_all_weather_data()
            self.root.after(0, self._update_gui, 
                          self.weather_service.get_current_weather())
        
        thread = threading.Thread(target=fetch, daemon=True)
        thread.start()
```

### Simple Tkinter Example

```python
import tkinter as tk
from tkinter import ttk
from utils.weather_service import WeatherService

root = tk.Tk()
root.title("Weather Display")
root.geometry("600x400")

# Create weather service
weather_service = WeatherService(district="Kwun Tong")

# Create labels
temp_label = ttk.Label(root, text="--°C", font=('Arial', 24))
temp_label.pack(pady=20)

advice_label = ttk.Label(
    root, 
    text="Loading...", 
    font=('Arial', 14),
    wraplength=500,
    justify='left'
)
advice_label.pack(pady=20)

def update_display():
    """Update GUI with latest weather data"""
    current = weather_service.get_current_weather()
    if current:
        temp = current.get('temperature')
        if temp:
            temp_label.config(text=f"{temp:.1f}°C")
    
    advice = weather_service.generate_health_advice()
    advice_label.config(text=advice)
    
    # Schedule next update
    root.after(30000, update_display)  # Every 30 seconds

def fetch_weather():
    """Fetch weather in background thread"""
    import threading
    
    def fetch():
        weather_service.fetch_all_weather_data()
        root.after(0, update_display)
    
    thread = threading.Thread(target=fetch, daemon=True)
    thread.start()

# Initial fetch
fetch_weather()

# Start background monitoring
weather_service.start_monitoring(update_interval=300)

# Start GUI update loop
root.after(1000, update_display)

root.mainloop()
```

## Available Districts

The HKO API supports various districts in Hong Kong. Common options include:

- **Kwun Tong** (default)
- **Central**
- **Tsim Sha Tsui**
- **Mong Kok**
- **Causeway Bay**
- **Sha Tin**
- **Tuen Mun**
- **Yuen Long**

You can specify any district name when initializing the service.

## Error Handling

The module includes robust error handling:

1. **Network Errors**: Automatically retries up to 3 times with exponential backoff
2. **Connection Loss**: Falls back to cached data if available
3. **API Errors**: Returns `None` or empty data structures instead of crashing
4. **Timeout Protection**: 10-second timeout prevents hanging

### Example Error Handling

```python
try:
    weather_service.fetch_all_weather_data()
    current = weather_service.get_current_weather()
    
    if current:
        print(f"Temperature: {current.get('temperature', 'N/A')}°C")
    else:
        print("Weather data not available (checking cache...)")
        # Service automatically uses cache if available
        
except Exception as e:
    print(f"Error: {e}")
    # Service continues to work with cached data
```

## Caching Mechanism

The service automatically caches weather data to a JSON file (`weather_cache.json`) in the project root. This allows:

- **Offline Operation**: Continue working when internet is unavailable
- **Faster Startup**: Load previous data immediately
- **Data Persistence**: Weather data survives application restarts

Cache is automatically updated whenever new data is fetched successfully.

## Health Recommendation Logic

The `generate_health_advice()` method implements the following logic:

1. **Extreme Weather First**: Checks for Typhoon Signal 8+ or Black Rainstorm
   - Message: "Extreme weather warning in effect. Please stay indoors and stay safe."

2. **Hot Weather** (Temperature ≥ 30°C):
   - With High UV (≥7): "It is hot today with high UV. Please wear sunscreen and drink plenty of water."
   - Without High UV: "It is hot today. Please wear sunscreen and drink plenty of water."

3. **Cold Weather** (Temperature ≤ 15°C):
   - Message: "The temperature is low. Please wear extra layers to stay warm."

4. **Rainy Weather** (detected in condition):
   - Message: "It is raining. Please remember to bring an umbrella if you go out."

5. **High UV** (UV Index ≥ 7):
   - Message: "UV index is high today. Please wear sunscreen and avoid prolonged sun exposure."

6. **Pleasant Weather** (18°C ≤ Temperature ≤ 28°C):
   - Message: "The weather is pleasant today. Good for a walk!"

7. **Default**:
   - Message: "Weather conditions are normal. Stay safe and healthy!"

## API Endpoints Used

The module uses the following HKO Open Data API endpoints (no API key required):

- **Current Weather**: `https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=rhrread`
- **9-Day Forecast**: `https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=fnd`
- **Weather Warnings**: `https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=warnsum`
- **UV Index**: `https://data.weather.gov.hk/weatherAPI/opendata/uv.php`
- **District Temperature**: `https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=flw`

## Testing

Run the example GUI to test the integration:

```bash
cd raspberry_pi
python examples/weather_gui_integration.py
```

Or test the service directly:

```bash
cd raspberry_pi
python -m utils.weather_service
```

## Integration with Existing System

To integrate with the existing `terminal_gui.py`, you can add weather display to the Home view:

```python
# In terminal_gui.py __init__
from utils.weather_service import WeatherService

# Initialize weather service
self.weather_service = WeatherService(
    weather_callback=self._on_weather_update,
    district="Kwun Tong"
)
self.weather_service.start_monitoring()

# In show_home_view, add weather card
def _on_weather_update(self, weather_data):
    """Update weather display"""
    if hasattr(self, 'weather_temp_label'):
        temp = weather_data.get('temperature')
        if temp:
            self.weather_temp_label.config(text=f"{temp:.1f}°C")
    
    if hasattr(self, 'weather_advice_label'):
        advice = self.weather_service.generate_health_advice()
        self.weather_advice_label.config(text=advice)
```

## Troubleshooting

### No Data Available

1. Check internet connection
2. Verify HKO API is accessible: `curl https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=rhrread`
3. Check cache file exists: `weather_cache.json`
4. Review logs for error messages

### District Not Found

- The service will fall back to general Hong Kong weather if district-specific data is unavailable
- Try using more common district names

### GUI Freezing

- Ensure you're using `root.after()` for thread-safe GUI updates
- Don't call `fetch_all_weather_data()` directly in the main thread
- Use background threads for all API calls

## Best Practices

1. **Always use callbacks**: Set up `weather_callback` to receive updates automatically
2. **Thread-safe GUI updates**: Use `root.after()` when updating GUI from callbacks
3. **Handle None values**: Always check if data exists before using it
4. **Monitor connection**: Check `is_weather_data_fresh()` before displaying data
5. **Graceful degradation**: The service works with cached data when offline

## License

This module is part of the Elderly Home Automation System and follows the same license terms.
