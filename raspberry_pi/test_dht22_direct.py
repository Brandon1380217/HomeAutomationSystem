"""
Direct DHT22 Sensor Test (Minimal)
Tests the sensor using Adafruit library directly without any wrappers
"""

import sys
import time

print("\n" + "=" * 60)
print("DHT22 Direct Test (Minimal)")
print("=" * 60)

# Test 1: Check if libraries are available
print("\n[1] Checking required libraries...")
try:
    import board
    print("    ✓ board module available")
except ImportError:
    print("    ✗ board module NOT available")
    print("    Install: pip install adafruit-blinka")
    sys.exit(1)

try:
    import adafruit_dht
    print("    ✓ adafruit_dht module available")
except ImportError:
    print("    ✗ adafruit_dht module NOT available")
    print("    Install: pip install adafruit-circuitpython-dht")
    sys.exit(1)

# Test 2: Try to initialize sensor
print("\n[2] Initializing DHT22 sensor on GPIO 4 (board.D4)...")
print("    If you see 'Unable to set line 4 to input', GPIO 4 is in conflict!")
print("    Check with: python check_gpio_conflicts.py")
print()

dht = None
try:
    dht = adafruit_dht.DHT22(board.D4)
    print("    ✓ Sensor initialized (warning may appear but can be ignored if sensor works)")
except Exception as e:
    error_msg = str(e)
    if "Unable to set line" in error_msg or "GPIO" in error_msg.upper():
        print(f"    ⚠ GPIO Conflict Warning: {e}")
        print("\n    This usually means:")
        print("    1. GPIO 4 is used by I2C - Disable it: sudo raspi-config → I2C → Disable")
        print("    2. GPIO 4 is in use by another program")
        print("    3. GPIO permissions issue")
        print("\n    The sensor may still work despite this warning!")
        print("    Continuing test... (press Ctrl+C if you want to fix the conflict first)")
        time.sleep(2)
        
        # Try to continue anyway - sometimes it works despite the warning
        try:
            dht = adafruit_dht.DHT22(board.D4)
            print("    ✓ Sensor object created (will test if it reads)")
        except:
            print(f"    ✗ Cannot proceed: {e}")
            print("\n    Run this to check conflicts: python check_gpio_conflicts.py")
            print("    Or try a different GPIO pin (change in config/config.py)")
            sys.exit(1)
    else:
        print(f"    ✗ Failed to initialize: {e}")
        print("\n    Possible issues:")
        print("    - Not running on Raspberry Pi")
        print("    - GPIO 4 not available")
        print("    - Permission denied (try: sudo usermod -a -G gpio $USER)")
        sys.exit(1)

# Test 3: Try to read from sensor
print("\n[3] Attempting to read from sensor...")
print("    (DHT22 can be unreliable - may need a few attempts)")
print("    " + "-" * 50)

success_count = 0
fail_count = 0

for attempt in range(10):
    try:
        temperature = dht.temperature
        humidity = dht.humidity
        
        if temperature is not None and humidity is not None:
            print(f"    ✓ Attempt {attempt+1}: {temperature:.1f}°C, {humidity:.1f}%")
            success_count += 1
        else:
            print(f"    ✗ Attempt {attempt+1}: Got None values")
            fail_count += 1
            
    except RuntimeError as e:
        # This is common with DHT22 - it's not very reliable
        print(f"    ✗ Attempt {attempt+1}: RuntimeError - {str(e)[:50]}...")
        fail_count += 1
    except Exception as e:
        print(f"    ✗ Attempt {attempt+1}: {type(e).__name__} - {e}")
        fail_count += 1
    
    if attempt < 9:  # Don't wait after last attempt
        time.sleep(2)

print("    " + "-" * 50)
print(f"\n    Results: {success_count} successful, {fail_count} failed out of 10 attempts")

# Test 4: Continuous reading test
if success_count > 0:
    print("\n[4] Sensor is working! Testing continuous readings...")
    print("    Reading every 3 seconds (press Ctrl+C to stop)")
    print("    " + "-" * 50)
    
    try:
        reading_count = 0
        while reading_count < 5:
            try:
                temp = dht.temperature
                hum = dht.humidity
                
                if temp is not None and hum is not None:
                    reading_count += 1
                    print(f"    Reading {reading_count}: {temp:.1f}°C, {hum:.1f}%")
                else:
                    print(f"    Waiting for valid reading...")
                    
            except RuntimeError:
                print(f"    Sensor busy, retrying...")
            
            time.sleep(3)
            
    except KeyboardInterrupt:
        print("\n    Stopped by user")
    
    print("    " + "-" * 50)
    print("\n✓ Sensor is working correctly!")
    print("   Your DHT22 sensor can successfully read temperature and humidity.")
    print("   If GUI is not showing data, the issue is likely in the GUI integration, not the sensor.")
    
else:
    print("\n✗ Sensor not reading successfully")
    print("\n    Troubleshooting:")
    print("    1. Check wiring:")
    print("       - + (VCC) → 3.3V (Pin 1) - NOT 5V!")
    print("       - - (GND) → GND (Pin 6)")
    print("       - OUT (DATA) → GPIO 4 (Pin 7)")
    print("    2. Check sensor power (must be 3.3V for Raspberry Pi)")
    print("    3. Try a different GPIO pin")
    print("    4. Check if sensor is damaged")
    print("    5. Ensure short wires (under 20cm/8 inches)")

print("\n" + "=" * 60)
print("Test Complete")
print("=" * 60 + "\n")

# Cleanup
try:
    dht.exit()
except:
    pass

