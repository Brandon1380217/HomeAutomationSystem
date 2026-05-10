"""
Weather Service for Home Automation System
Integrates with Hong Kong Observatory (HKO) Open Data API for weather data and health recommendations
"""

import requests
import logging
import time
import threading
import json
import os
import sys
from datetime import datetime, timedelta
from typing import Dict, Optional, Callable, List

# Import Hong Kong time utility
try:
    from utils.time_utils import get_hong_kong_time_naive as get_now
except ImportError:
    # Fallback if time_utils not available
    get_now = datetime.now

# Handle config import - add parent directory if needed
try:
    from config.config import WEATHER_CONFIG
except ImportError:
    # Add project root to path if running from raspberry_pi directory
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if project_root not in sys.path:
        sys.path.append(project_root)
from config.config import WEATHER_CONFIG

# Configure logging
logger = logging.getLogger(__name__)


class WeatherService:
    """
    Weather Service that integrates with Hong Kong Observatory Open Data API.
    Provides current weather, forecasts, warnings, and health recommendations.
    """
    
    def __init__(self, weather_callback: Optional[Callable] = None, district: str = "Kwun Tong"):
        """
        Initialize weather service
        
        Args:
            weather_callback: Function to call when weather data is updated
            district: District name for local weather (e.g., "Kwun Tong", "Central", "Tsim Sha Tsui")
        """
        self.weather_callback = weather_callback
        self.district = district
        self.current_weather = None
        self.forecast_data = None
        self.warnings = []
        self.uv_index = None
        self.last_update = None
        self.update_thread = None
        self.running = False
        
        # Cache file for offline operation
        self.cache_file = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            'weather_cache.json'
        )
        
        # HKO Open Data API endpoints (no API key required)
        self.api_base = "https://data.weather.gov.hk/weatherAPI/opendata"
        self.endpoints = {
            'local_weather': f"{self.api_base}/weather.php?dataType=rhrread",  # Current weather
            'forecast': f"{self.api_base}/weather.php?dataType=fnd",  # 9-day forecast
            'warnings': f"{self.api_base}/weather.php?dataType=warnsum",  # Weather warnings
            'uv_index': f"{self.api_base}/weather.php?dataType=uv",  # UV index (corrected endpoint)
            'district_temp': f"{self.api_base}/weather.php?dataType=flw"  # District temperature
        }
        
        # Request timeout and retry settings
        self.timeout = 10
        self.max_retries = 3
        self.retry_delay = 2
        
        # Load cached data if available
        self._load_cache()
        
        logger.info(f"WeatherService initialized for district: {district}")
    
    def start_monitoring(self, update_interval: int = None):
        """
        Start weather monitoring in a separate thread
        
        Args:
            update_interval: Update interval in seconds (default from config)
        """
        if not self.running:
            self.running = True
            interval = update_interval or WEATHER_CONFIG.get('UPDATE_INTERVAL', 300)
            self.update_thread = threading.Thread(
                target=self._monitor_loop,
                args=(interval,),
                daemon=True
            )
            self.update_thread.start()
            logger.info("Weather monitoring started")
    
    def stop_monitoring(self):
        """Stop weather monitoring"""
        self.running = False
        if self.update_thread:
            self.update_thread.join(timeout=5)
        logger.info("Weather monitoring stopped")
    
    def _monitor_loop(self, update_interval: int):
        """Main weather monitoring loop"""
        while self.running:
            try:
                # Fetch all weather data
                self.fetch_all_weather_data()
                    
                    # Call weather callback if provided
                if self.weather_callback and self.current_weather:
                    self.weather_callback(self.current_weather)
                    
            except Exception as e:
                logger.error(f"Error in weather monitoring loop: {e}", exc_info=True)
            
            # Wait for next update
            time.sleep(update_interval)
    
    def fetch_all_weather_data(self) -> bool:
        """
        Fetch all weather data (current, forecast, warnings, UV)
        
        Returns:
            bool: True if at least some data was fetched successfully
        """
        success = False
        
        try:
            # Fetch current local weather
            current = self.fetch_current_weather()
            if current:
                self.current_weather = current
                success = True
            
            # Fetch forecast
            forecast = self.fetch_forecast()
            if forecast:
                self.forecast_data = forecast
            
            # Fetch warnings
            warnings = self.fetch_warnings()
            if warnings is not None:
                self.warnings = warnings
            
            # UV index is already set from rhrread in fetch_current_weather(); no separate call needed
            
            # Wind description: rhrread has no district wind; use today's forecast (fnd)
            if self.current_weather and self.forecast_data and self.forecast_data.get('forecast'):
                self.current_weather['wind_desc'] = self.forecast_data['forecast'][0].get('wind_speed', 'N/A')
            
            if success:
                self.last_update = get_now()
                self._save_cache()
                logger.info("Weather data updated successfully")
            
        except Exception as e:
            logger.error(f"Error fetching weather data: {e}", exc_info=True)
        
        return success
    
    def fetch_current_weather(self) -> Optional[Dict]:
        """
        Fetch current local weather for the configured district
        
        Returns:
            Dict: Current weather data or None if failed
        """
        try:
            response = self._make_request(self.endpoints['local_weather'])
            if not response:
                return self._get_cached_weather()
            
            # Parse HKO local weather response
            # The API returns data in a specific format
            weather_data = {
                'location': self.district,
                'temperature': None,
                'humidity': None,
                'wind_speed': None,
                'wind_direction': None,
                'wind_desc': 'N/A',  # Filled from forecast (fnd) in fetch_all_weather_data
                'pressure': None,
                'weather_condition': None,
                'timestamp': get_now().isoformat()
            }
            
            # Extract temperature and humidity from response
            # HKO API structure: response contains 'temperature' and 'humidity' fields
            if 'temperature' in response:
                weather_data['temperature'] = float(response.get('temperature', {}).get('data', [{}])[0].get('value', 0))
            
            if 'humidity' in response:
                weather_data['humidity'] = float(response.get('humidity', {}).get('data', [{}])[0].get('value', 0))
            
            # Try to get district-specific temperature
            district_temp = self._fetch_district_temperature()
            if district_temp:
                weather_data['temperature'] = district_temp
                weather_data['location'] = self.district
            
            # Wind: rhrread does not contain wind speed for districts; use forecast (fnd) in fetch_all_weather_data
            if 'wind' in response:
                wind_data = response.get('wind', {})
                weather_data['wind_speed'] = wind_data.get('speed', {}).get('data', [{}])[0].get('value', 0)
                weather_data['wind_direction'] = wind_data.get('direction', {}).get('data', [{}])[0].get('value', 'N/A')
            
            # UV Index: from rhrread (only available during daylight ~7AM–6PM; King's Park). Safe fallback at night.
            weather_data['_uv_from_rhrread'] = self._parse_uv_from_rhrread(response)
            if weather_data['_uv_from_rhrread']:
                self.uv_index = weather_data['_uv_from_rhrread']
            del weather_data['_uv_from_rhrread']
            
            # Extract pressure
            if 'pressure' in response:
                weather_data['pressure'] = float(response.get('pressure', {}).get('data', [{}])[0].get('value', 1013.25))
            
            # Get weather condition from forecast
            forecast_flw = self._fetch_forecast_flw()
            if forecast_flw:
                weather_data['weather_condition'] = forecast_flw.get('forecastDesc', 'Partly Cloudy')
            
            return weather_data
            
        except Exception as e:
            logger.error(f"Error fetching current weather: {e}", exc_info=True)
            return self._get_cached_weather()
    
    def _fetch_district_temperature(self) -> Optional[float]:
        """Fetch temperature for specific district"""
        try:
            response = self._make_request(self.endpoints['district_temp'])
            if not response:
                return None
            
            # HKO district temperature format
            # Look for the district in the response
            if 'temperature' in response:
                temp_data = response.get('temperature', {}).get('data', [])
                for item in temp_data:
                    place = item.get('place', '').upper()
                    if self.district.upper() in place or place in self.district.upper():
                        return float(item.get('value', 0))
            
            # Fallback: get first available temperature
            if 'temperature' in response:
                temp_data = response.get('temperature', {}).get('data', [])
                if temp_data:
                    return float(temp_data[0].get('value', 0))
            
            return None
            
        except Exception as e:
            logger.error(f"Error fetching district temperature: {e}")
            return None
    
    def _parse_uv_from_rhrread(self, data: Dict) -> Dict:
        """
        Safely extract UV index from rhrread response. UV is only published during daylight (~7AM–6PM)
        and only at King's Park. At night the API returns empty string or omits uvindex.
        Always returns a dict with index and level (default 0 / 'Low (Night)').
        """
        uv_data = {
            'index': 0,
            'level': 'Low (Night)',
            'timestamp': get_now().isoformat()
        }
        if not data:
            return uv_data
        if 'uvindex' not in data or not isinstance(data.get('uvindex'), dict):
            return uv_data
        uv_container = data['uvindex']
        if 'data' not in uv_container or not uv_container['data']:
            return uv_data
        uv_list = uv_container['data']
        # UV is measured at King's Park (index 0)
        first = uv_list[0]
        val = first.get('value', 0)
        desc = first.get('desc', 'Low')
        try:
            uv_data['index'] = int(val) if val not in (None, '') else 0
        except (TypeError, ValueError):
            uv_data['index'] = 0
        uv_data['level'] = desc if desc else 'Low'
        if uv_data['index'] == 0 and not desc:
            uv_data['level'] = 'Low (Night)'
        return uv_data
    
    def _fetch_forecast_flw(self) -> Optional[Dict]:
        """Fetch forecast for weather condition description"""
        try:
            response = self._make_request(self.endpoints['district_temp'])
            return response
        except Exception as e:
            logger.error(f"Error fetching forecast FLW: {e}")
            return None
    
    def fetch_forecast(self, days: int = 9) -> Optional[Dict]:
        """
        Fetch weather forecast
        
        Args:
            days: Number of days to forecast (default 9 for HKO)
            
        Returns:
            Dict: Forecast data or None if failed
        """
        try:
            response = self._make_request(self.endpoints['forecast'])
            if not response:
                return self._get_cached_forecast()
            
            forecast = {
                'location': self.district,
                'forecast_days': days,
                'forecast': [],
                'timestamp': get_now().isoformat()
            }
            
            # Parse HKO forecast response
            if 'weatherForecast' in response:
                forecast_list = response.get('weatherForecast', [])
                for i, day_data in enumerate(forecast_list[:days]):
                    # Helper function to safely convert PSR to integer
                    def parse_psr(psr_value):
                        """Parse Probability of Significant Rain (PSR) value"""
                        if psr_value is None:
                            return 0
                        if isinstance(psr_value, (int, float)):
                            return int(psr_value)
                        if isinstance(psr_value, str):
                            # Handle string values like 'Low', 'Medium', 'High'
                            psr_lower = psr_value.lower()
                            if psr_lower in ['low', 'l']:
                                return 20  # Approximate low probability
                            elif psr_lower in ['medium', 'm', 'moderate']:
                                return 50  # Approximate medium probability
                            elif psr_lower in ['high', 'h']:
                                return 80  # Approximate high probability
                            # Try to extract number from string
                            try:
                                return int(psr_value)
                            except ValueError:
                                return 0
                        return 0
                    
                    # Get PSR value (could be nested in dict or direct)
                    psr_value = day_data.get('PSR', 0)
                    if isinstance(psr_value, dict):
                        psr_value = psr_value.get('value', 0)
                    
                    day_forecast = {
                        'date': day_data.get('forecastDate', ''),
                        'temperature_high': int(day_data.get('forecastMaxtemp', {}).get('value', 0)) if isinstance(day_data.get('forecastMaxtemp', {}), dict) else 0,
                        'temperature_low': int(day_data.get('forecastMintemp', {}).get('value', 0)) if isinstance(day_data.get('forecastMintemp', {}), dict) else 0,
                        'weather_condition': day_data.get('forecastWeather', ''),
                        'humidity_high': int(day_data.get('forecastMaxrh', {}).get('value', 0)) if isinstance(day_data.get('forecastMaxrh', {}), dict) else 0,
                        'humidity_low': int(day_data.get('forecastMinrh', {}).get('value', 0)) if isinstance(day_data.get('forecastMinrh', {}), dict) else 0,
                        'wind_speed': day_data.get('forecastWind', ''),
                        'rain_probability': parse_psr(psr_value)
                    }
                    forecast['forecast'].append(day_forecast)
            
            return forecast
            
        except Exception as e:
            logger.error(f"Error fetching forecast: {e}", exc_info=True)
            return self._get_cached_forecast()
    
    def fetch_warnings(self) -> Optional[List[Dict]]:
        """
        Fetch active weather warnings
        
        Returns:
            List[Dict]: List of active warnings or empty list if none
        """
        try:
            response = self._make_request(self.endpoints['warnings'])
            if not response:
                return []
            
            warnings = []
            
            # Parse HKO warnings response
            # HKO returns warnings in various formats
            if isinstance(response, dict):
                # Check for different warning types
                warning_types = [
                    'typhoon', 'rainstorm', 'thunderstorm', 
                    'landslip', 'fire', 'cold', 'hot'
                ]
                
                for warn_type in warning_types:
                    if warn_type in response:
                        warn_data = response[warn_type]
                        if isinstance(warn_data, dict) and warn_data.get('code'):
                            warnings.append({
                                'type': warn_type,
                                'code': warn_data.get('code', ''),
                                'description': warn_data.get('description', ''),
                                'level': warn_data.get('level', ''),
                                'timestamp': get_now().isoformat()
                            })
            
            return warnings
            
        except Exception as e:
            logger.error(f"Error fetching warnings: {e}", exc_info=True)
            return []
    
    def fetch_uv_index(self) -> Dict:
        """
        Fetch UV index from rhrread (same as current weather). UV is only published during
        daylight (~7AM–6PM) at King's Park; at night returns 0 / "Low (Night)".
        Always returns a dict; never None.
        """
        try:
            response = self._make_request(self.endpoints['local_weather'])
            uv_data = self._parse_uv_from_rhrread(response or {})
            self.uv_index = uv_data
            return uv_data
        except Exception as e:
            logger.warning(f"UV index not available: {e}")
            fallback = {
                'index': 0,
                'level': 'Low (Night)',
                'timestamp': get_now().isoformat()
            }
            self.uv_index = fallback
            return fallback
    
    def _get_uv_level(self, index: int) -> str:
        """Get UV level description from index"""
        if index <= 2:
            return "Low"
        elif index <= 5:
            return "Moderate"
        elif index <= 7:
            return "High"
        elif index <= 10:
            return "Very High"
        else:
            return "Extreme"
    
    def generate_health_advice(self) -> str:
        """
        Generate health advice based on current weather conditions
        
        Returns:
            str: Health advice message suitable for elderly users
        """
        try:
            # Check for extreme weather warnings first
            if self.warnings:
                for warning in self.warnings:
                    warn_type = warning.get('type', '').lower()
                    code = warning.get('code', '').upper()
                    
                    # Typhoon Signal 8 or higher
                    if warn_type == 'typhoon' and '8' in code:
                        return "Extreme weather warning in effect. Please stay indoors and stay safe."
                    
                    # Black Rainstorm
                    if warn_type == 'rainstorm' and 'BLACK' in code:
                        return "Extreme weather warning in effect. Please stay indoors and stay safe."
            
            # Get current weather data
            if not self.current_weather:
                return "Weather data not available. Please check again later."
            
            temp = self.current_weather.get('temperature')
            humidity = self.current_weather.get('humidity')
            condition = self.current_weather.get('weather_condition', '').lower()
            
            # Get UV index
            uv_index = self.uv_index.get('index') if self.uv_index else None
            
            # Check for hot weather
            if temp and temp >= 30:
                if uv_index and uv_index >= 7:
                    return "It is hot today with high UV. Please wear sunscreen and drink plenty of water."
                return "It is hot today. Please wear sunscreen and drink plenty of water."
            
            # Check for cold weather
            if temp and temp <= 15:
                return "The temperature is low. Please wear extra layers to stay warm."
            
            # Check for rainy weather
            if any(word in condition for word in ['rain', 'shower', 'thunderstorm', 'drizzle']):
                return "It is raining. Please remember to bring an umbrella if you go out."
            
            # Check for high UV
            if uv_index and uv_index >= 7:
                return "UV index is high today. Please wear sunscreen and avoid prolonged sun exposure."
            
            # Good weather
            if temp and 18 <= temp <= 28:
                return "The weather is pleasant today. Good for a walk!"
            
            # Default message
            return "Weather conditions are normal. Stay safe and healthy!"
            
        except Exception as e:
            logger.error(f"Error generating health advice: {e}", exc_info=True)
            return "Unable to generate health advice at this time."
    
    def _make_request(self, url: str) -> Optional[Dict]:
        """
        Make HTTP request with retry logic and error handling
        
        Args:
            url: API endpoint URL
            
        Returns:
            Dict: JSON response or None if failed
        """
        for attempt in range(self.max_retries):
            try:
                response = requests.get(url, timeout=self.timeout, headers={'Accept': 'application/json'})
                response.raise_for_status()
                
                # Check if response is empty
                if not response.text or not response.text.strip():
                    logger.debug(f"Empty response from {url}")
                    if attempt < self.max_retries - 1:
                        time.sleep(self.retry_delay)
                        continue
                    return None
                
                # Try to parse JSON
                try:
                    return response.json()
                except ValueError as json_error:
                    # Log first 200 chars of response for debugging (only on last attempt)
                    if attempt == self.max_retries - 1:
                        preview = response.text[:200] if response.text else "(empty response)"
                        logger.debug(f"JSON parse error for {url}: {json_error}")
                        logger.debug(f"Response preview: {preview}")
                    # If it's the last attempt, return None silently
                    if attempt == self.max_retries - 1:
                        return None
                    time.sleep(self.retry_delay)
                    continue
                
            except requests.exceptions.Timeout:
                logger.debug(f"Request timeout for {url} (attempt {attempt + 1}/{self.max_retries})")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
                    
            except requests.exceptions.ConnectionError:
                logger.debug(f"Connection error for {url} (attempt {attempt + 1}/{self.max_retries})")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
                    
            except requests.exceptions.HTTPError as e:
                status_code = e.response.status_code if hasattr(e, 'response') and e.response else 'unknown'
                logger.debug(f"HTTP error for {url}: {status_code}")
                # Don't retry on 4xx errors (client errors)
                if hasattr(e, 'response') and e.response and 400 <= e.response.status_code < 500:
                    return None
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
                    
            except ValueError as e:
                # JSON parsing errors - already handled above, but catch here as fallback
                logger.debug(f"JSON parse error for {url}: {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
                else:
                    return None
                    
            except Exception as e:
                # Only log unexpected errors on last attempt to reduce noise
                if attempt == self.max_retries - 1:
                    logger.debug(f"Unexpected error for {url}: {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
        
        logger.debug(f"Failed to fetch data from {url} after {self.max_retries} attempts")
        return None
    
    def _save_cache(self):
        """Save weather data to cache file"""
        try:
            cache_data = {
                'current_weather': self.current_weather,
                'forecast_data': self.forecast_data,
                'warnings': self.warnings,
                'uv_index': self.uv_index,
                'last_update': self.last_update.isoformat() if self.last_update else None,
                'district': self.district
            }
            
            with open(self.cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, indent=2)
                
        except Exception as e:
            logger.error(f"Error saving cache: {e}")
    
    def _load_cache(self):
        """Load weather data from cache file"""
        try:
            if os.path.exists(self.cache_file):
                with open(self.cache_file, 'r', encoding='utf-8') as f:
                    cache_data = json.load(f)
                    
                self.current_weather = cache_data.get('current_weather')
                self.forecast_data = cache_data.get('forecast_data')
                self.warnings = cache_data.get('warnings', [])
                self.uv_index = cache_data.get('uv_index')
                
                if cache_data.get('last_update'):
                    self.last_update = datetime.fromisoformat(cache_data['last_update'])
                
                logger.info("Loaded weather data from cache")
                
        except Exception as e:
            logger.warning(f"Error loading cache: {e}")
    
    def _get_cached_weather(self) -> Optional[Dict]:
        """Get cached weather data"""
        if self.current_weather:
            return self.current_weather
        return None
    
    def _get_cached_forecast(self) -> Optional[Dict]:
        """Get cached forecast data"""
        return self.forecast_data
    
    def get_current_weather(self) -> Optional[Dict]:
        """Get current weather data"""
        return self.current_weather
    
    def get_forecast(self, days: int = 7) -> Optional[Dict]:
        """Get weather forecast"""
        if self.forecast_data:
            forecast = self.forecast_data.copy()
            forecast['forecast'] = forecast['forecast'][:days]
            return forecast
        return None
    
    def get_warnings(self) -> List[Dict]:
        """Get active weather warnings"""
        return self.warnings
    
    def get_uv_index(self) -> Dict:
        """Get UV index data (always a dict; default 0 / 'Low (Night)' if not yet loaded)"""
        if self.uv_index is not None:
            return self.uv_index
        return {
            'index': 0,
            'level': 'Low (Night)',
            'timestamp': get_now().isoformat()
        }
    
    def get_weather_summary(self) -> str:
        """Get a human-readable weather summary"""
        if not self.current_weather:
            return "Weather data not available"
        
        temp = self.current_weather.get('temperature', 'N/A')
        condition = self.current_weather.get('weather_condition', 'Unknown')
        humidity = self.current_weather.get('humidity', 'N/A')
        
        if isinstance(temp, (int, float)):
            temp_str = f"{temp:.1f}°C"
        else:
            temp_str = str(temp)
        
        if isinstance(humidity, (int, float)):
            humidity_str = f"{humidity:.0f}%"
        else:
            humidity_str = str(humidity)
        
        return f"{temp_str}, {condition}, {humidity_str} humidity"
    
    def is_weather_data_fresh(self, max_age_minutes: int = 10) -> bool:
        """Check if weather data is fresh"""
        if not self.last_update:
            return False
        
        age = get_now() - self.last_update
        return age.total_seconds() < (max_age_minutes * 60)
    

# Example usage and integration
if __name__ == "__main__":
    def weather_handler(weather_data):
        print(f"Weather update: {weather_data}")
    
    weather_service = WeatherService(
        weather_callback=weather_handler,
        district="Kwun Tong"
    )
    
    # Fetch initial data
    print("Fetching weather data...")
    weather_service.fetch_all_weather_data()
    
    # Display current weather
    current = weather_service.get_current_weather()
    if current:
        print(f"\nCurrent Weather:")
        print(f"Temperature: {current.get('temperature', 'N/A')}°C")
        print(f"Humidity: {current.get('humidity', 'N/A')}%")
        print(f"Condition: {current.get('weather_condition', 'N/A')}")
    
    # Display health advice
    print(f"\nHealth Advice:")
    print(weather_service.generate_health_advice())
    
    # Start monitoring
    weather_service.start_monitoring()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping weather service")
        weather_service.stop_monitoring()
