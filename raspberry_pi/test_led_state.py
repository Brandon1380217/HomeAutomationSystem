"""
Test script to verify LED state tracking
"""

import sys
import os
import time

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import *
from actuators.lighting_control import LightingControl

def test_led_state():
    """Test LED state tracking"""
    print("Testing LED State Tracking")
    print("=" * 30)
    
    try:
        # Initialize lighting control
        lighting = LightingControl()
        
        # Test initial state
        print("1. Initial state:")
        status = lighting.get_light_status('main')
        print(f"   Enabled: {status['enabled']}, Brightness: {status['brightness']}")
        
        # Turn on LED
        print("\n2. Turning ON LED at 50% brightness:")
        lighting.turn_on_light('main', 50)
        status = lighting.get_light_status('main')
        print(f"   Enabled: {status['enabled']}, Brightness: {status['brightness']}")
        
        # Turn off LED
        print("\n3. Turning OFF LED:")
        lighting.turn_off_light('main')
        status = lighting.get_light_status('main')
        print(f"   Enabled: {status['enabled']}, Brightness: {status['brightness']}")
        
        # Turn on again
        print("\n4. Turning ON LED at 75% brightness:")
        lighting.turn_on_light('main', 75)
        status = lighting.get_light_status('main')
        print(f"   Enabled: {status['enabled']}, Brightness: {status['brightness']}")
        
        # Set brightness to 0 (should turn off)
        print("\n5. Setting brightness to 0:")
        lighting.set_light_brightness('main', 0)
        status = lighting.get_light_status('main')
        print(f"   Enabled: {status['enabled']}, Brightness: {status['brightness']}")
        
        # Set brightness to 25 (should turn on)
        print("\n6. Setting brightness to 25%:")
        lighting.set_light_brightness('main', 25)
        status = lighting.get_light_status('main')
        print(f"   Enabled: {status['enabled']}, Brightness: {status['brightness']}")
        
        print("\n✅ LED state tracking test completed!")
        
        # Cleanup
        lighting.cleanup()
        
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    test_led_state()

