"""
Quick script to change DHT22 GPIO pin in config
Solves GPIO 4 conflicts by switching to a conflict-free pin
"""

import os
import sys

# GPIO pin suggestions (conflict-free)
RECOMMENDED_PINS = {
    17: "Pin 11 - Best choice, no special functions",
    27: "Pin 13 - Good alternative",
    23: "Pin 16 - Good alternative",
    24: "Pin 18 - But conflicts with LED_RED in your config",
    25: "Pin 22 - But conflicts with SOS_BUTTON in your config",
}

def change_pin_in_config(new_pin):
    """Change DHT22 pin in config.py"""
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config', 'config.py')
    
    if not os.path.exists(config_path):
        print(f"✗ Config file not found at: {config_path}")
        return False
    
    try:
        # Read current config
        with open(config_path, 'r') as f:
            lines = f.readlines()
        
        # Find and replace DHT22_DATA pin
        updated = False
        for i, line in enumerate(lines):
            if "'DHT22_DATA':" in line or '"DHT22_DATA":' in line:
                # Replace the pin number
                import re
                new_line = re.sub(r"'DHT22_DATA':\s*\d+", f"'DHT22_DATA': {new_pin}", line)
                new_line = re.sub(r'"DHT22_DATA":\s*\d+', f'"DHT22_DATA": {new_pin}', new_line)
                if new_line != line:
                    lines[i] = new_line
                    updated = True
                    print(f"    Changed: {line.strip()}")
                    print(f"    To:      {new_line.strip()}")
        
        if updated:
            # Write back
            with open(config_path, 'w') as f:
                f.writelines(lines)
            return True
        else:
            print(f"✗ Could not find DHT22_DATA in config file")
            return False
            
    except Exception as e:
        print(f"✗ Error updating config: {e}")
        return False

def main():
    print("\n" + "=" * 60)
    print("DHT22 GPIO Pin Changer")
    print("=" * 60)
    print("\nCurrent DHT22 pin: GPIO 4 (has conflicts with I2C)")
    print("\nRecommended conflict-free pins:")
    for pin, desc in RECOMMENDED_PINS.items():
        print(f"  GPIO {pin:2d} - {desc}")
    
    print("\n⚠ NOTE: If you change the pin, you must:")
    print("  1. Physically move the sensor DATA wire to the new pin")
    print("  2. Update your wiring accordingly")
    
    if len(sys.argv) > 1:
        try:
            new_pin = int(sys.argv[1])
            if new_pin not in RECOMMENDED_PINS and new_pin != 4:
                print(f"\n⚠ Warning: GPIO {new_pin} is not in recommended list")
                response = input(f"Continue anyway? (y/n): ")
                if response.lower() != 'y':
                    return
        except ValueError:
            print(f"\n✗ Invalid pin number: {sys.argv[1]}")
            print("Usage: python change_dht22_pin.py <GPIO_PIN_NUMBER>")
            print("Example: python change_dht22_pin.py 17")
            return
    else:
        # Interactive mode
        print("\nWhich GPIO pin would you like to use?")
        print("Recommended: 17 (Press Enter for default)")
        response = input("Enter GPIO pin number (or press Enter for 17): ").strip()
        
        if not response:
            new_pin = 17
        else:
            try:
                new_pin = int(response)
            except ValueError:
                print(f"✗ Invalid input: {response}")
                return
    
    print(f"\n[1] Changing DHT22 pin from GPIO 4 to GPIO {new_pin}...")
    if change_pin_in_config(new_pin):
        print(f"✓ Config file updated successfully!")
        
        # Get pin description
        pin_info = RECOMMENDED_PINS.get(new_pin, "Check Raspberry Pi pinout")
        
        print(f"\n[2] Next steps:")
        print(f"   1. PHYSICALLY move your DHT22 DATA wire:")
        print(f"      OLD: GPIO 4 (Physical Pin 7)")
        print(f"      NEW: GPIO {new_pin} ({pin_info.split(' - ')[0]})")
        print(f"   2. Re-run the sensor test:")
        print(f"      python test_dht22_sensor.py")
        print(f"   3. Verify the new pin works before using GUI")
        
        print(f"\nPhysical Pin Mapping for GPIO {new_pin}:")
        pin_mapping = {
            17: 11,
            27: 13,
            23: 16,
            24: 18,
            25: 22,
        }
        physical_pin = pin_mapping.get(new_pin, "Check pinout")
        if isinstance(physical_pin, int):
            print(f"   GPIO {new_pin} = Physical Pin {physical_pin}")
        
        print(f"\n✓ Configuration complete!")
    else:
        print(f"✗ Failed to update config file")

if __name__ == "__main__":
    main()

