"""
Simple test script to verify LED control through GUI
"""

import sys
import os
import time
import threading
from datetime import datetime

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import *
from actuators.lighting_control import LightingControl
from gui.terminal_gui import TerminalGUI

# Global lighting control
lighting = None

def system_callback(component, command):
    """Handle system commands from GUI"""
    global lighting
    print(f"System callback: {component} - {command}")
    
    if component == 'lighting':
        action = command.get('action')
        light = command.get('light', 'main')
        brightness = command.get('brightness', 100)
        
        if action == 'toggle':
            print(f"Toggling main light")
            if lighting:
                current_status = lighting.get_light_status('main')
                if current_status['enabled']:
                    lighting.turn_off_light('main')
                    print("LED turned OFF")
                else:
                    lighting.turn_on_light('main', brightness)
                    print(f"LED turned ON at {brightness}% brightness")
        elif action == 'turn_on':
            print(f"Turning on main light at {brightness}% brightness")
            if lighting:
                lighting.turn_on_light('main', brightness)
                print(f"LED turned ON at {brightness}% brightness")
        elif action == 'turn_off':
            print("Turning off main light")
            if lighting:
                lighting.turn_off_light('main')
                print("LED turned OFF")
        elif action == 'set_brightness':
            print(f"Setting main light brightness to {brightness}%")
            if lighting:
                lighting.set_light_brightness('main', brightness)
                print(f"LED brightness set to {brightness}%")

def main():
    """Test LED control through GUI"""
    global lighting
    
    print("LED Control Test")
    print("=" * 30)
    print("This will test LED control through the GUI")
    print("Make sure your LED is connected to GPIO 18")
    print("=" * 30)
    
    try:
        # Initialize lighting control
        print("Initializing lighting control...")
        lighting = LightingControl()
        
        # Test LED directly first
        print("Testing LED directly...")
        lighting.turn_on_light('main', 50)
        print("LED should be ON at 50% brightness")
        time.sleep(2)
        
        lighting.turn_off_light('main')
        print("LED should be OFF")
        time.sleep(1)
        
        print("Direct LED test complete!")
        print("Now starting GUI...")
        print("Use the GUI to control the LED")
        print("Press Ctrl+C to exit")
        
        # Create GUI
        gui = TerminalGUI(system_callback=system_callback)
        
        # Run GUI
        gui.run()
        
    except KeyboardInterrupt:
        print("\nShutting down...")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if lighting:
            lighting.cleanup()
            print("LED control cleaned up")

if __name__ == "__main__":
    main()

