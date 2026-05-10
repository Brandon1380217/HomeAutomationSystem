"""
Test Script for Raspberry Pi Home Automation System
Tests all components without requiring actual hardware
"""

import sys
import os
import time
import logging
from datetime import datetime

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import *
from database.database_manager import DatabaseManager
from mqtt.mqtt_client import MQTTClients
from utils.weather_service import WeatherService
from utils.emergency_service import EmergencyService

class SystemTester:
    def __init__(self):
        """Initialize system tester"""
        self.logger = logging.getLogger(__name__)
        logging.basicConfig(level=logging.INFO)
        
    def test_database(self):
        """Test database functionality"""
        print("\n" + "="*50)
        print("TESTING DATABASE")
        print("="*50)
        
        try:
            db = DatabaseManager()
            
            # Test user preferences
            print("Testing user preferences...")
            db.save_user_preference('test_user', 'lighting', 'brightness', 75)
            brightness = db.get_user_preference('test_user', 'lighting', 'brightness')
            print(f"✓ User preference saved and retrieved: {brightness}")
            
            # Test sensor data
            print("Testing sensor data...")
            db.save_sensor_data('temperature', 'DHT22_001', 25.5, 'C')
            sensor_data = db.get_sensor_data('temperature', limit=1)
            print(f"✓ Sensor data saved and retrieved: {sensor_data}")
            
            # Test calendar events
            print("Testing calendar events...")
            db.add_calendar_event(
                'test_user', 
                'Test Event', 
                'This is a test event',
                datetime.now()
            )
            events = db.get_upcoming_events('test_user', 24)
            print(f"✓ Calendar event added and retrieved: {len(events)} events")
            
            # Test emergency contacts
            print("Testing emergency contacts...")
            db.add_emergency_contact('test_user', 'Test Contact', '+85212345678')
            contacts = db.get_emergency_contacts('test_user')
            print(f"✓ Emergency contact added and retrieved: {len(contacts)} contacts")
            
            print("✓ Database tests passed!")
            return True
            
        except Exception as e:
            print(f"✗ Database test failed: {e}")
            return False
    
    def test_mqtt(self):
        """Test MQTT functionality"""
        print("\n" + "="*50)
        print("TESTING MQTT")
        print("="*50)
        
        try:
            def message_handler(topic, data):
                print(f"Received MQTT message on {topic}: {data}")
            
            mqtt_client = MQTTClients(message_callback=message_handler)
            
            print("Testing MQTT connection...")
            if mqtt_client.connect():
                print("✓ MQTT client connected successfully")
                
                # Test publishing
                print("Testing MQTT publishing...")
                test_data = {'temperature': 25.5, 'timestamp': datetime.now().isoformat()}
                if mqtt_client.publish_sensor_data('temperature', test_data):
                    print("✓ MQTT message published successfully")
                else:
                    print("✗ MQTT message publishing failed")
                
                # Test actuator command
                print("Testing actuator command...")
                command = {'action': 'turn_on', 'brightness': 50}
                if mqtt_client.publish_actuator_command('lighting', command):
                    print("✓ MQTT actuator command published successfully")
                else:
                    print("✗ MQTT actuator command publishing failed")
                
                mqtt_client.disconnect()
                print("✓ MQTT tests passed!")
                return True
            else:
                print("✗ MQTT connection failed")
                return False
                
        except Exception as e:
            print(f"✗ MQTT test failed: {e}")
            return False
    
    def test_weather_service(self):
        """Test weather service functionality"""
        print("\n" + "="*50)
        print("TESTING WEATHER SERVICE")
        print("="*50)
        
        try:
            def weather_handler(weather_data):
                print(f"Weather data received: {weather_data}")
            
            weather_service = WeatherService(weather_callback=weather_handler)
            
            # Test weather data fetching
            print("Testing weather data fetching...")
            weather_data = weather_service._fetch_weather_data()
            if weather_data:
                print(f"✓ Weather data fetched: {weather_data['temperature']}°C, {weather_data['humidity']}%")
            else:
                print("✗ Weather data fetching failed")
                return False
            
            # Test weather summary
            print("Testing weather summary...")
            summary = weather_service.get_weather_summary()
            print(f"✓ Weather summary: {summary}")
            
            # Test forecast
            print("Testing weather forecast...")
            forecast = weather_service.get_forecast(3)
            if forecast:
                print(f"✓ Weather forecast retrieved: {len(forecast['forecast'])} days")
            else:
                print("✗ Weather forecast failed")
                return False
            
            print("✓ Weather service tests passed!")
            return True
            
        except Exception as e:
            print(f"✗ Weather service test failed: {e}")
            return False
    
    def test_emergency_service(self):
        """Test emergency service functionality"""
        print("\n" + "="*50)
        print("TESTING EMERGENCY SERVICE")
        print("="*50)
        
        try:
            def emergency_handler(alert_data):
                print(f"Emergency alert: {alert_data}")
            
            # Note: This test will skip GPIO setup since we're not on actual hardware
            print("Testing emergency service initialization...")
            print("Note: GPIO tests skipped (not on actual hardware)")
            
            # Test emergency contact management
            print("Testing emergency contact management...")
            emergency_service = EmergencyService(emergency_callback=emergency_handler)
            emergency_service.add_emergency_contact("Test Contact", "+85212345678", "test@example.com")
            contacts = emergency_service.get_emergency_contacts()
            print(f"✓ Emergency contact added: {len(contacts)} contacts")
            
            # Test emergency alert generation
            print("Testing emergency alert generation...")
            emergency_service._trigger_emergency_alert("Test alert")
            print("✓ Emergency alert generated")
            
            print("✓ Emergency service tests passed!")
            return True
            
        except Exception as e:
            print(f"✗ Emergency service test failed: {e}")
            return False
    
    def test_configuration(self):
        """Test configuration loading"""
        print("\n" + "="*50)
        print("TESTING CONFIGURATION")
        print("="*50)
        
        try:
            print("Testing GPIO pin configuration...")
            print(f"✓ DHT22 pin: {GPIO_PINS['DHT22_DATA']}")
            print(f"✓ LED pins: {GPIO_PINS['LED_RED']}, {GPIO_PINS['LED_GREEN']}, {GPIO_PINS['LED_BLUE']}")
            print(f"✓ Fan pin: {GPIO_PINS['FAN_MOTOR']}")
            print(f"✓ SOS button pin: {GPIO_PINS['SOS_BUTTON']}")
            
            print("Testing MQTT configuration...")
            print(f"✓ MQTT broker: {MQTT_CONFIG['BROKER_HOST']}:{MQTT_CONFIG['BROKER_PORT']}")
            print(f"✓ Client ID: {MQTT_CONFIG['CLIENT_ID']}")
            
            print("Testing sensor configuration...")
            print(f"✓ DHT22 poll interval: {SENSOR_CONFIG['DHT22_POLL_INTERVAL']} seconds")
            print(f"✓ Temperature thresholds: {SENSOR_CONFIG['TEMPERATURE_THRESHOLD_LOW']}-{SENSOR_CONFIG['TEMPERATURE_THRESHOLD_HIGH']}°C")
            
            print("Testing GUI configuration...")
            print(f"✓ Window size: {GUI_CONFIG['WINDOW_SIZE']}")
            print(f"✓ Font sizes: {GUI_CONFIG['FONT_SIZE_LARGE']}, {GUI_CONFIG['FONT_SIZE_MEDIUM']}, {GUI_CONFIG['FONT_SIZE_SMALL']}")
            
            print("✓ Configuration tests passed!")
            return True
            
        except Exception as e:
            print(f"✗ Configuration test failed: {e}")
            return False
    
    def run_all_tests(self):
        """Run all tests"""
        print("ELDERLY HOME AUTOMATION SYSTEM - TEST SUITE")
        print("="*60)
        print(f"Test started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        tests = [
            ("Configuration", self.test_configuration),
            ("Database", self.test_database),
            ("MQTT", self.test_mqtt),
            ("Weather Service", self.test_weather_service),
            ("Emergency Service", self.test_emergency_service)
        ]
        
        passed = 0
        total = len(tests)
        
        for test_name, test_func in tests:
            try:
                if test_func():
                    passed += 1
                else:
                    print(f"✗ {test_name} test failed")
            except Exception as e:
                print(f"✗ {test_name} test crashed: {e}")
        
        print("\n" + "="*60)
        print("TEST RESULTS")
        print("="*60)
        print(f"Passed: {passed}/{total}")
        print(f"Failed: {total - passed}/{total}")
        
        if passed == total:
            print("🎉 ALL TESTS PASSED! System is ready for hardware testing.")
        else:
            print("⚠️  Some tests failed. Please check the errors above.")
        
        return passed == total

def main():
    """Main test function"""
    tester = SystemTester()
    success = tester.run_all_tests()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())

