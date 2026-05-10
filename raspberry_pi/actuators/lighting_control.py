"""
Lighting Control System
Controls LED lighting with PWM for brightness adjustment
"""

import RPi.GPIO as GPIO
import logging
import threading
import time
from typing import Dict, Optional, Callable
from config.config import GPIO_PINS, ACTUATOR_CONFIG

class LightingControl:
    def __init__(self, status_callback: Optional[Callable] = None):
        """
        Initialize lighting control system
        
        Args:
            status_callback: Function to call when lighting status changes
        """
        self.status_callback = status_callback
        self.lights = {
            'main': {'pin': GPIO_PINS['LED_RED'], 'pwm': None, 'brightness': 0, 'enabled': False}
        }
        
        # Configure logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize GPIO
        self._setup_gpio()
    
    def _setup_gpio(self):
        """Setup GPIO pins for PWM control"""
        try:
            GPIO.setmode(GPIO.BCM)
            
            for light_name, light_data in self.lights.items():
                GPIO.setup(light_data['pin'], GPIO.OUT)
                light_data['pwm'] = GPIO.PWM(light_data['pin'], ACTUATOR_CONFIG['PWM_FREQUENCY'])
                light_data['pwm'].start(0)  # Start with 0% duty cycle
                
            self.logger.info("GPIO setup completed for lighting control")
            
        except Exception as e:
            self.logger.error(f"Error setting up GPIO: {e}")
            raise
    
    def set_light_brightness(self, light_name: str, brightness: int) -> bool:
        """
        Set brightness for the main light
        
        Args:
            light_name: Name of the light (main)
            brightness: Brightness percentage (0-100)
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Always use 'main' light regardless of input
            light_name = 'main'
            
            if light_name not in self.lights:
                self.logger.error(f"Unknown light: {light_name}")
                return False
            
            # Clamp brightness to valid range (0-100)
            # Allow 0 to turn off the LED completely
            if brightness > 0:
                brightness = max(ACTUATOR_CONFIG['LED_MIN_BRIGHTNESS'], 
                               min(ACTUATOR_CONFIG['LED_MAX_BRIGHTNESS'], brightness))
            else:
                brightness = 0
            
            # Update brightness
            self.lights[light_name]['brightness'] = brightness
            self.lights[light_name]['pwm'].ChangeDutyCycle(brightness)
            
            # Update enabled status based on brightness
            self.lights[light_name]['enabled'] = brightness > 0
            
            self.logger.info(f"Set main light brightness to {brightness}% (enabled: {self.lights[light_name]['enabled']})")
            
            # Notify status change
            if self.status_callback:
                self.status_callback(self.get_status())
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error setting main light brightness: {e}")
            return False
    
    def turn_on_light(self, light_name: str, brightness: int = 100) -> bool:
        """
        Turn on the main light
        
        Args:
            light_name: Name of the light (ignored, always uses main)
            brightness: Brightness percentage (0-100)
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Ensure brightness is at least minimum when turning on
            if brightness > 0:
                brightness = max(ACTUATOR_CONFIG['LED_MIN_BRIGHTNESS'], 
                               min(ACTUATOR_CONFIG['LED_MAX_BRIGHTNESS'], brightness))
            else:
                # If brightness is 0, default to 50%
                brightness = 50
            
            # Set brightness and enabled status
            self.lights['main']['brightness'] = brightness
            self.lights['main']['pwm'].ChangeDutyCycle(brightness)
            self.lights['main']['enabled'] = True
            
            self.logger.info(f"Main light turned ON at {brightness}%")
            
            # Notify status change
            if self.status_callback:
                self.status_callback(self.get_status())
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error turning on main light: {e}")
            return False
    
    def turn_off_light(self, light_name: str) -> bool:
        """
        Turn off the main light
        
        Args:
            light_name: Name of the light (ignored, always uses main)
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Set brightness to 0 and update enabled status
            self.lights['main']['brightness'] = 0
            self.lights['main']['pwm'].ChangeDutyCycle(0)
            self.lights['main']['enabled'] = False
            
            self.logger.info("Main light turned OFF")
            
            # Notify status change
            if self.status_callback:
                self.status_callback(self.get_status())
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error turning off main light: {e}")
            return False
    
    def turn_on_all_lights(self, brightness: int = 100) -> bool:
        """
        Turn on the main light
        
        Args:
            brightness: Brightness percentage (0-100)
            
        Returns:
            bool: True if successful, False otherwise
        """
        return self.turn_on_light('main', brightness)
    
    def turn_off_all_lights(self) -> bool:
        """
        Turn off the main light
        
        Returns:
            bool: True if successful, False otherwise
        """
        return self.turn_off_light('main')
    
    def set_color(self, red: int, green: int, blue: int) -> bool:
        """
        Set brightness for the main light (ignores color parameters)
        
        Args:
            red: Red brightness (0-100) - used as main brightness
            green: Green brightness (0-100) - ignored
            blue: Blue brightness (0-100) - ignored
            
        Returns:
            bool: True if successful, False otherwise
        """
        # Use red value as the main brightness since we only have one LED
        return self.set_light_brightness('main', red)
    
    def get_status(self) -> Dict:
        """
        Get current lighting status
        
        Returns:
            Dict: Current status of all lights
        """
        status = {}
        for light_name, light_data in self.lights.items():
            status[light_name] = {
                'enabled': light_data['enabled'],
                'brightness': light_data['brightness'],
                'pin': light_data['pin']
            }
        return status
    
    def get_light_status(self, light_name: str) -> Optional[Dict]:
        """
        Get status of a specific light
        
        Args:
            light_name: Name of the light (red, green, blue)
            
        Returns:
            Dict: Status of the light, or None if not found
        """
        if light_name in self.lights:
            light_data = self.lights[light_name]
            return {
                'enabled': light_data['enabled'],
                'brightness': light_data['brightness'],
                'pin': light_data['pin']
            }
        return None
    
    def cleanup(self):
        """Cleanup GPIO resources"""
        try:
            for light_data in self.lights.values():
                if light_data['pwm']:
                    light_data['pwm'].stop()
            GPIO.cleanup()
            self.logger.info("GPIO cleanup completed")
        except Exception as e:
            self.logger.error(f"Error during cleanup: {e}")

# Example usage
if __name__ == "__main__":
    def status_handler(status):
        print(f"Lighting status: {status}")
    
    lighting = LightingControl(status_callback=status_handler)
    
    try:
        # Test different lighting scenarios
        print("Turning on red light at 50% brightness")
        lighting.turn_on_light('red', 50)
        time.sleep(2)
        
        print("Setting RGB color (100, 50, 25)")
        lighting.set_color(100, 50, 25)
        time.sleep(2)
        
        print("Turning off all lights")
        lighting.turn_off_all_lights()
        time.sleep(1)
        
    except KeyboardInterrupt:
        print("Stopping lighting control")
    finally:
        lighting.cleanup()
