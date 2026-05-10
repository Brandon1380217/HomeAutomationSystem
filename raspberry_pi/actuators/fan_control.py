"""
Fan Control System
Controls DC motor fan speed using PWM
Supports both direct PWM and L298 motor driver
"""

import RPi.GPIO as GPIO
import logging
import time
from typing import Dict, Optional, Callable
from config.config import GPIO_PINS, ACTUATOR_CONFIG

class FanControl:
    def __init__(self, status_callback: Optional[Callable] = None, use_l298: bool = True):
        """
        Initialize fan control system
        
        Args:
            status_callback: Function to call when fan status changes
            use_l298: If True, use L298 motor driver (requires 3 pins: ENA, IN1, IN2)
                     If False, use single pin PWM mode
        """
        self.status_callback = status_callback
        self.use_l298 = use_l298
        self.pwm = None
        self.speed = 0
        self.enabled = False
        
        # Configure logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize GPIO pins based on driver type
        self._setup_gpio()
    
    def _setup_gpio(self):
        """Setup GPIO pins for PWM control"""
        try:
            GPIO.setmode(GPIO.BCM)
            
            if self.use_l298:
                # L298 Motor Driver Setup (ENA, IN1, IN2)
                self.ena_pin = GPIO_PINS.get('FAN_ENA', 21)  # Enable/PWM pin
                self.in1_pin = GPIO_PINS.get('FAN_IN1', 26)  # Direction pin 1
                self.in2_pin = GPIO_PINS.get('FAN_IN2', 27)  # Direction pin 2
                
                # Setup pins
                GPIO.setup(self.ena_pin, GPIO.OUT)  # PWM pin
                GPIO.setup(self.in1_pin, GPIO.OUT)  # Direction control
                GPIO.setup(self.in2_pin, GPIO.OUT)  # Direction control
                
                # Set direction (forward: IN1=HIGH, IN2=LOW)
                GPIO.output(self.in1_pin, GPIO.HIGH)
                GPIO.output(self.in2_pin, GPIO.LOW)
                
                # Setup PWM on ENA pin
                self.pwm = GPIO.PWM(self.ena_pin, ACTUATOR_CONFIG['PWM_FREQUENCY'])
                self.pwm.start(0)  # Start with 0% duty cycle
                
                self.logger.info(f"L298 Motor Driver setup completed:")
                self.logger.info(f"  ENA (PWM): GPIO {self.ena_pin}")
                self.logger.info(f"  IN1: GPIO {self.in1_pin}")
                self.logger.info(f"  IN2: GPIO {self.in2_pin}")
            else:
                # Simple single-pin PWM mode
                self.pin = GPIO_PINS['FAN_MOTOR']
                GPIO.setup(self.pin, GPIO.OUT)
                self.pwm = GPIO.PWM(self.pin, ACTUATOR_CONFIG['PWM_FREQUENCY'])
                self.pwm.start(0)  # Start with 0% duty cycle
                self.logger.info(f"Single-pin PWM setup completed on GPIO {self.pin}")
            
        except Exception as e:
            self.logger.error(f"Error setting up GPIO: {e}")
            raise
    
    def set_speed(self, speed: int) -> bool:
        """
        Set fan speed
        
        Args:
            speed: Speed percentage (0-100)
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Clamp speed to valid range
            if speed > 0:
                speed = max(ACTUATOR_CONFIG['FAN_MIN_SPEED'], 
                           min(ACTUATOR_CONFIG['FAN_MAX_SPEED'], speed))
            else:
                speed = 0
            
            # Update speed
            self.speed = speed
            self.pwm.ChangeDutyCycle(speed)
            
            # For L298: Set direction pins when motor is on
            if self.use_l298:
                if speed > 0:
                    # Forward direction: IN1=HIGH, IN2=LOW
                    GPIO.output(self.in1_pin, GPIO.HIGH)
                    GPIO.output(self.in2_pin, GPIO.LOW)
                else:
                    # Stop: IN1=LOW, IN2=LOW
                    GPIO.output(self.in1_pin, GPIO.LOW)
                    GPIO.output(self.in2_pin, GPIO.LOW)
            
            # Update enabled status
            self.enabled = speed > 0
            
            self.logger.info(f"Set fan speed to {speed}% (L298: {self.use_l298})")
            
            # Notify status change
            if self.status_callback:
                self.status_callback(self.get_status())
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error setting fan speed: {e}")
            return False
    
    def turn_on(self, speed: int = 50) -> bool:
        """
        Turn on fan
        
        Args:
            speed: Speed percentage (0-100)
            
        Returns:
            bool: True if successful, False otherwise
        """
        return self.set_speed(speed)
    
    def turn_off(self) -> bool:
        """
        Turn off fan
        
        Returns:
            bool: True if successful, False otherwise
        """
        return self.set_speed(0)
    
    def increase_speed(self, increment: int = 10) -> bool:
        """
        Increase fan speed
        
        Args:
            increment: Speed increment percentage
            
        Returns:
            bool: True if successful, False otherwise
        """
        new_speed = min(self.speed + increment, ACTUATOR_CONFIG['FAN_MAX_SPEED'])
        return self.set_speed(new_speed)
    
    def decrease_speed(self, decrement: int = 10) -> bool:
        """
        Decrease fan speed
        
        Args:
            decrement: Speed decrement percentage
            
        Returns:
            bool: True if successful, False otherwise
        """
        new_speed = max(self.speed - decrement, 0)
        return self.set_speed(new_speed)
    
    def get_status(self) -> Dict:
        """
        Get current fan status
        
        Returns:
            Dict: Current fan status
        """
        return {
            'enabled': self.enabled,
            'speed': self.speed,
            'pin': self.pin,
            'max_speed': ACTUATOR_CONFIG['FAN_MAX_SPEED'],
            'min_speed': ACTUATOR_CONFIG['FAN_MIN_SPEED']
        }
    
    def get_speed(self) -> int:
        """
        Get current fan speed
        
        Returns:
            int: Current speed percentage
        """
        return self.speed
    
    def is_enabled(self) -> bool:
        """
        Check if fan is enabled
        
        Returns:
            bool: True if fan is on, False otherwise
        """
        return self.enabled
    
    def cleanup(self):
        """Cleanup GPIO resources"""
        try:
            # Re-set mode in case another component (e.g. lighting) already called GPIO.cleanup()
            try:
                GPIO.setmode(GPIO.BCM)
            except Exception:
                pass
            # Stop motor
            self.set_speed(0)
            # Stop PWM
            if self.pwm:
                self.pwm.stop()
            # Reset L298 pins to LOW
            if self.use_l298:
                GPIO.output(self.in1_pin, GPIO.LOW)
                GPIO.output(self.in2_pin, GPIO.LOW)
            self.logger.info("Fan control cleanup completed")
        except Exception as e:
            # Expected if GPIO was already cleaned up by another component
            self.logger.debug(f"Fan cleanup (may be redundant): {e}")

# Example usage
if __name__ == "__main__":
    def status_handler(status):
        print(f"Fan status: {status}")
    
    fan = FanControl(status_callback=status_handler)
    
    try:
        # Test fan control
        print("Turning on fan at 30% speed")
        fan.turn_on(30)
        time.sleep(3)
        
        print("Increasing speed to 60%")
        fan.set_speed(60)
        time.sleep(3)
        
        print("Decreasing speed to 20%")
        fan.set_speed(20)
        time.sleep(3)
        
        print("Turning off fan")
        fan.turn_off()
        time.sleep(1)
        
    except KeyboardInterrupt:
        print("Stopping fan control")
    finally:
        fan.cleanup()

