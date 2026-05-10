"""
Simple test script for HKO Weather Service
Tests all functionality without GUI
"""

import sys
import os

# Add project root to path (same as run_gui_simulation.py)
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.weather_service import WeatherService
import time

def main():
    print("=" * 60)
    print("HKO Weather Service Test")
    print("=" * 60)
    
    # Initialize service
    print("\n[1] Initializing Weather Service...")
    weather_service = WeatherService(district="Kwun Tong")
    print(f"✓ Service initialized for district: {weather_service.district}")
    
    # Fetch all weather data
    print("\n[2] Fetching weather data from HKO API...")
    print("    (This may take a few seconds...)")
    success = weather_service.fetch_all_weather_data()
    
    if success:
        print("✓ Weather data fetched successfully")
    else:
        print("⚠ Failed to fetch new data (using cache if available)")
    
    # Display current weather
    print("\n[3] Current Weather:")
    print("-" * 60)
    current = weather_service.get_current_weather()
    if current:
        print(f"Location: {current.get('location', 'N/A')}")
        print(f"Temperature: {current.get('temperature', 'N/A')}°C")
        print(f"Humidity: {current.get('humidity', 'N/A')}%")
        print(f"Condition: {current.get('weather_condition', 'N/A')}")
        print(f"Wind Speed: {current.get('wind_speed', 'N/A')} km/h")
        print(f"Wind Direction: {current.get('wind_direction', 'N/A')}")
        print(f"Pressure: {current.get('pressure', 'N/A')} hPa")
    else:
        print("No current weather data available")
    
    # Display forecast
    print("\n[4] 7-Day Forecast:")
    print("-" * 60)
    forecast = weather_service.get_forecast(days=7)
    if forecast and forecast.get('forecast'):
        for day in forecast['forecast'][:7]:
            print(f"Date: {day.get('date', 'N/A')}")
            print(f"  High: {day.get('temperature_high', 'N/A')}°C")
            print(f"  Low: {day.get('temperature_low', 'N/A')}°C")
            print(f"  Condition: {day.get('weather_condition', 'N/A')}")
            print(f"  Rain Probability: {day.get('rain_probability', 'N/A')}%")
            print()
    else:
        print("No forecast data available")
    
    # Display warnings
    print("\n[5] Weather Warnings:")
    print("-" * 60)
    warnings = weather_service.get_warnings()
    if warnings:
        for warning in warnings:
            print(f"Type: {warning.get('type', 'N/A')}")
            print(f"Code: {warning.get('code', 'N/A')}")
            print(f"Description: {warning.get('description', 'N/A')}")
            print(f"Level: {warning.get('level', 'N/A')}")
            print()
    else:
        print("No active weather warnings")
    
    # Display UV index
    print("\n[6] UV Index:")
    print("-" * 60)
    uv_data = weather_service.get_uv_index()
    if uv_data:
        print(f"UV Index: {uv_data.get('index', 'N/A')}")
        print(f"Level: {uv_data.get('level', 'N/A')}")
    else:
        print("No UV index data available")
    
    # Display health advice
    print("\n[7] Health Advice:")
    print("-" * 60)
    advice = weather_service.generate_health_advice()
    print(advice)
    
    # Display summary
    print("\n[8] Weather Summary:")
    print("-" * 60)
    summary = weather_service.get_weather_summary()
    print(summary)
    
    # Check data freshness
    print("\n[9] Data Status:")
    print("-" * 60)
    if weather_service.last_update:
        print(f"Last Update: {weather_service.last_update.strftime('%Y-%m-%d %H:%M:%S')}")
        is_fresh = weather_service.is_weather_data_fresh(max_age_minutes=10)
        print(f"Data Fresh: {'Yes' if is_fresh else 'No'}")
    else:
        print("No update timestamp available")
    
    print("\n" + "=" * 60)
    print("Test Complete!")
    print("=" * 60)
    
    # Test background monitoring
    print("\n[10] Testing Background Monitoring:")
    print("-" * 60)
    print("Starting background monitoring (will run for 10 seconds)...")
    
    def test_callback(weather_data):
        print(f"  → Background update received: {weather_data.get('temperature', 'N/A')}°C")
    
    weather_service.weather_callback = test_callback
    weather_service.start_monitoring(update_interval=5)  # Update every 5 seconds
    
    time.sleep(10)
    
    weather_service.stop_monitoring()
    print("✓ Background monitoring test complete")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
    except Exception as e:
        print(f"\n\nError during test: {e}")
        import traceback
        traceback.print_exc()
