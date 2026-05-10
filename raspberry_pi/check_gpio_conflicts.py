"""
Check for GPIO conflicts on GPIO 4
Helps diagnose why DHT22 sensor might not work
"""

import subprocess
import sys

print("\n" + "=" * 60)
print("GPIO 4 Conflict Checker")
print("=" * 60)

print("\n[1] Checking if GPIO 4 is already exported...")
try:
    result = subprocess.run(['cat', '/sys/class/gpio/gpio4/direction'], 
                          capture_output=True, text=True, stderr=subprocess.DEVNULL)
    if result.returncode == 0:
        print(f"    ⚠ WARNING: GPIO 4 is already exported!")
        print(f"    Direction: {result.stdout.strip()}")
        print(f"    Solution: Unexport it: echo 4 > /sys/class/gpio/unexport")
    else:
        print("    ✓ GPIO 4 is not exported")
except Exception as e:
    print(f"    ✓ Cannot check (may need sudo): {e}")

print("\n[2] Checking for I2C services (GPIO 4 is used by I2C on some boards)...")
try:
    result = subprocess.run(['raspi-config', 'nonint', 'get_i2c'], 
                          capture_output=True, text=True, stderr=subprocess.DEVNULL)
    if result.returncode == 0:
        i2c_status = result.stdout.strip()
        if i2c_status == "0":
            print("    ⚠ WARNING: I2C is ENABLED!")
            print("    I2C uses GPIO 4 (SDA) which conflicts with DHT22")
            print("    Solution: sudo raspi-config → Interface Options → I2C → Disable")
        else:
            print("    ✓ I2C is disabled")
    else:
        print("    ⚠ Cannot check I2C status (raspi-config not available)")
except Exception as e:
    print(f"    ⚠ Cannot check I2C: {e}")

print("\n[3] Checking for running Python processes using GPIO...")
try:
    result = subprocess.run(['ps', 'aux'], capture_output=True, text=True)
    gpio_processes = [line for line in result.stdout.split('\n') 
                     if 'python' in line.lower() and 'gpio' in line.lower()]
    if gpio_processes:
        print("    ⚠ Found Python processes that might use GPIO:")
        for proc in gpio_processes[:3]:  # Show first 3
            print(f"      {proc}")
        print("    Solution: Kill these processes or restart Raspberry Pi")
    else:
        print("    ✓ No obvious GPIO-using Python processes")
except Exception as e:
    print(f"    ⚠ Cannot check processes: {e}")

print("\n[4] Recommendations:")
print("    If GPIO 4 is in conflict, try these solutions:")
print("    1. Change DHT22 to a different GPIO pin (GPIO 17, 27, 22)")
print("    2. Disable I2C: sudo raspi-config → Interface Options → I2C → Disable")
print("    3. Reboot: sudo reboot")
print("    4. Use GPIO cleanup: echo 4 > /sys/class/gpio/unexport (if exported)")

print("\n[5] Alternative GPIO pins for DHT22:")
print("    GPIO 17 (Pin 11) - Good choice, no special functions")
print("    GPIO 27 (Pin 13) - Good choice")
print("    GPIO 22 (Pin 15) - Already used for SOS button in your config")
print("    GPIO 23 (Pin 16) - Good choice")

print("\n" + "=" * 60)
print("To change DHT22 pin, edit config/config.py:")
print("  Change 'DHT22_DATA': 4 to 'DHT22_DATA': 17 (or another pin)")
print("=" * 60 + "\n")

