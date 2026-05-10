"""
Simple DHT22 Sensor Test Script
Tests if the DHT22 sensor is working correctly without GUI or other components
"""

import sys
import os
import time
import logging

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import GPIO_PINS, SENSOR_CONFIG
from sensors.dht22_monitor import DHT22Monitor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def test_sensor_basic():
    """Basic sensor test - check if sensor can be initialized"""
    print("\n" + "=" * 60)
    print("DHT22 Sensor Basic Test")
    print("=" * 60)
    
    print(f"\n[1] Checking GPIO configuration...")
    print(f"    DHT22_DATA pin: GPIO {GPIO_PINS.get('DHT22_DATA', 'NOT SET')}")
    print(f"    Poll interval: {SENSOR_CONFIG.get('DHT22_POLL_INTERVAL', 'NOT SET')} seconds")
    
    print(f"\n[2] Attempting to initialize DHT22 sensor...")
    try:
        sensor = DHT22Monitor(data_callback=None)  # No callback for basic test
        print(f"    ✓ Sensor object created")
        
        # Check sensor attributes
        print(f"\n[3] Checking sensor attributes...")
        print(f"    Pin: GPIO {sensor.pin}")
        print(f"    Sensor object: {sensor.sensor}")
        
        if sensor.sensor is None:
            print(f"    ✗ ERROR: Sensor hardware not initialized!")
            print(f"    This usually means:")
            print(f"    - Adafruit DHT library not installed")
            print(f"    - Running on non-Raspberry Pi system")
            print(f"    - GPIO access denied")
            return False
        else:
            print(f"    ✓ Sensor hardware initialized")
            return True
            
    except Exception as e:
        logger.error(f"Failed to initialize sensor: {e}", exc_info=True)
        print(f"    ✗ ERROR: {e}")
        print(f"\n    Common causes:")
        print(f"    - Missing library: pip install adafruit-circuitpython-dht")
        print(f"    - Not running on Raspberry Pi")
        print(f"    - GPIO permissions issue: sudo usermod -a -G gpio $USER")
        return False

def test_sensor_readings(sensor, num_readings=5, delay=2):
    """Test sensor readings"""
    print(f"\n[4] Testing sensor readings ({num_readings} readings, {delay}s apart)...")
    print(f"    This may take a few moments...")
    print(f"    " + "-" * 50)
    
    successful_readings = 0
    failed_readings = 0
    
    for i in range(num_readings):
        try:
            # Try to read directly from sensor
            if sensor.sensor is None:
                print(f"    ✗ Reading {i+1}/{num_readings}: Sensor not initialized")
                failed_readings += 1
                time.sleep(delay)
                continue
            
            try:
                temperature = sensor.sensor.temperature
                humidity = sensor.sensor.humidity
                
                if temperature is not None and humidity is not None:
                    print(f"    ✓ Reading {i+1}/{num_readings}: {temperature:.1f}°C, {humidity:.1f}%")
                    successful_readings += 1
                else:
                    print(f"    ✗ Reading {i+1}/{num_readings}: Got None values (sensor may need more time)")
                    failed_readings += 1
                    
            except RuntimeError as e:
                print(f"    ✗ Reading {i+1}/{num_readings}: RuntimeError - {e}")
                print(f"       (This is normal occasionally - DHT22 can be unreliable)")
                failed_readings += 1
            except Exception as e:
                print(f"    ✗ Reading {i+1}/{num_readings}: Error - {e}")
                failed_readings += 1
                
        except Exception as e:
            logger.error(f"Error during reading {i+1}: {e}")
            print(f"    ✗ Reading {i+1}/{num_readings}: Exception - {e}")
            failed_readings += 1
        
        if i < num_readings - 1:  # Don't wait after last reading
            time.sleep(delay)
    
    print(f"    " + "-" * 50)
    print(f"    Results: {successful_readings} successful, {failed_readings} failed")
    
    if successful_readings > 0:
        print(f"    ✓ Sensor is working! (Some failures are normal for DHT22)")
        return True
    else:
        print(f"    ✗ Sensor not reading successfully")
        print(f"    Check wiring:")
        print(f"    - + (VCC) → 3.3V (Pin 1)")
        print(f"    - - (GND) → GND (Pin 6)")
        print(f"    - OUT (DATA) → GPIO 4 (Pin 7)")
        return False

def test_sensor_monitoring(sensor):
    """Test sensor monitoring with callback"""
    print(f"\n[5] Testing sensor monitoring with callback...")
    
    readings_received = []
    
    def test_callback(data):
        """Test callback to capture readings"""
        if 'temperature' in data and 'humidity' in data:
            readings_received.append(data)
            print(f"    ✓ Callback received: {data['temperature']:.1f}°C, {data['humidity']:.1f}%")
        else:
            print(f"    ✗ Callback received incomplete data: {data}")
    
    # Create new sensor with callback
    try:
        sensor_with_callback = DHT22Monitor(data_callback=test_callback)
        print(f"    ✓ Sensor with callback initialized")
        
        print(f"    Starting monitoring for 15 seconds...")
        sensor_with_callback.start_monitoring()
        
        # Wait for readings
        time.sleep(15)
        
        sensor_with_callback.stop_monitoring()
        print(f"    Stopped monitoring")
        
        print(f"    " + "-" * 50)
        print(f"    Callbacks received: {len(readings_received)}")
        
        if len(readings_received) > 0:
            print(f"    ✓ Callback system working!")
            print(f"    Latest reading:")
            latest = readings_received[-1]
            print(f"      Temperature: {latest['temperature']:.1f}°C")
            print(f"      Humidity: {latest['humidity']:.1f}%")
            print(f"      Timestamp: {latest['timestamp']}")
            return True
        else:
            print(f"    ✗ No callbacks received - sensor may not be reading")
            return False
            
    except Exception as e:
        logger.error(f"Error testing monitoring: {e}", exc_info=True)
        print(f"    ✗ Error: {e}")
        return False

def main():
    """Main test function"""
    print("\n" + "=" * 60)
    print("DHT22 Sensor Diagnostic Test")
    print("=" * 60)
    print("\nThis script will test your DHT22 sensor step by step.")
    print("Make sure your sensor is connected:")
    print("  - + (VCC) → 3.3V (Pin 1)")
    print("  - - (GND) → GND (Pin 6)")
    print("  - OUT (DATA) → GPIO 4 (Pin 7)")
    print("\nPress Ctrl+C to stop at any time\n")
    
    try:
        # Test 1: Basic initialization
        sensor = None
        if test_sensor_basic():
            # Get sensor instance for further tests
            sensor = DHT22Monitor(data_callback=None)
        else:
            print("\n" + "=" * 60)
            print("BASIC TEST FAILED - Cannot proceed with further tests")
            print("=" * 60)
            return
        
        # Test 2: Direct readings
        if sensor and test_sensor_readings(sensor, num_readings=5, delay=2):
            print("\n✓ Direct reading test passed")
        else:
            print("\n✗ Direct reading test had issues - check wiring")
        
        # Test 3: Monitoring with callback
        if sensor and test_sensor_monitoring(sensor):
            print("\n✓ Monitoring callback test passed")
        else:
            print("\n✗ Monitoring callback test had issues")
        
        print("\n" + "=" * 60)
        print("TEST COMPLETE")
        print("=" * 60)
        print("\nIf all tests passed, your sensor is working correctly!")
        print("If tests failed, check:")
        print("  1. Wiring connections")
        print("  2. Library installation: pip install adafruit-circuitpython-dht")
        print("  3. Running on Raspberry Pi")
        print("  4. GPIO permissions: sudo usermod -a -G gpio $USER")
        print("  5. Sensor power (should use 3.3V, not 5V)")
        print("\n")
        
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        if sensor:
            try:
                sensor.stop_monitoring()
            except:
                pass
    except Exception as e:
        logger.error(f"Fatal error during test: {e}", exc_info=True)
        print(f"\n✗ Fatal error: {e}")
        print("Check the error message above for details")

if __name__ == "__main__":
    main()

