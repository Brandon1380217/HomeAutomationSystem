"""
Simulation Mode for Elderly Home Automation System
Tests LEDs and GUI without DHT22 sensor and fan hardware
"""

import sys
import os
import time
import logging
import signal
import threading
import random
from datetime import datetime

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import *
from actuators.lighting_control import LightingControl
from mqtt.mqtt_client import MQTTClients
from database.database_manager import DatabaseManager
from gui.terminal_gui import TerminalGUI

class SimulatedDHT22Monitor:
    """Simulated DHT22 sensor for testing without hardware"""
    
    def __init__(self, data_callback=None):
        self.data_callback = data_callback
        self.monitoring = False
        self.monitor_thread = None
        self.last_reading = None
        
        # Configure logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
    def start_monitoring(self):
        """Start simulated monitoring"""
        if not self.monitoring:
            self.monitoring = True
            self.monitor_thread = threading.Thread(target=self._simulate_loop)
            self.monitor_thread.daemon = True
            self.monitor_thread.start()
            self.logger.info("Simulated DHT22 monitoring started")
    
    def stop_monitoring(self):
        """Stop simulated monitoring"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join()
        self.logger.info("Simulated DHT22 monitoring stopped")
    
    def _simulate_loop(self):
        """Simulate sensor readings"""
        while self.monitoring:
            try:
                # Generate realistic temperature and humidity values
                temperature = round(random.uniform(20.0, 30.0), 1)
                humidity = round(random.uniform(40.0, 80.0), 1)
                
                reading = {
                    'timestamp': datetime.now().isoformat(),
                    'temperature': temperature,
                    'humidity': humidity,
                    'sensor_id': 'DHT22_SIM'
                }
                
                self.last_reading = reading
                
                self.logger.info(f"Simulated reading - Temperature: {temperature}°C, Humidity: {humidity}%")
                
                # Call data callback if provided
                if self.data_callback:
                    self.data_callback(reading)
                    
            except Exception as e:
                self.logger.error(f"Error in simulated sensor loop: {e}")
            
            time.sleep(SENSOR_CONFIG['DHT22_POLL_INTERVAL'])
    
    def get_current_reading(self):
        """Get the most recent simulated reading"""
        return self.last_reading

class SimulatedFanControl:
    """Simulated fan control for testing without hardware"""
    
    def __init__(self, status_callback=None):
        self.status_callback = status_callback
        self.speed = 0
        self.enabled = False
        
        # Configure logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
    
    def set_speed(self, speed):
        """Simulate setting fan speed"""
        try:
            speed = max(0, min(100, speed))
            self.speed = speed
            self.enabled = speed > 0
            
            self.logger.info(f"Simulated fan speed set to {speed}%")
            
            if self.status_callback:
                self.status_callback(self.get_status())
            
            return True
        except Exception as e:
            self.logger.error(f"Error setting simulated fan speed: {e}")
            return False
    
    def turn_on(self, speed=50):
        """Simulate turning on fan"""
        return self.set_speed(speed)
    
    def turn_off(self):
        """Simulate turning off fan"""
        return self.set_speed(0)
    
    def increase_speed(self, increment=10):
        """Simulate increasing fan speed"""
        new_speed = min(self.speed + increment, 100)
        return self.set_speed(new_speed)
    
    def decrease_speed(self, decrement=10):
        """Simulate decreasing fan speed"""
        new_speed = max(self.speed - decrement, 0)
        return self.set_speed(new_speed)
    
    def get_status(self):
        """Get simulated fan status"""
        return {
            'enabled': self.enabled,
            'speed': self.speed,
            'pin': GPIO_PINS['FAN_MOTOR'],
            'max_speed': 100,
            'min_speed': 0
        }
    
    def get_speed(self):
        """Get current simulated speed"""
        return self.speed
    
    def is_enabled(self):
        """Check if fan is enabled"""
        return self.enabled
    
    def cleanup(self):
        """Simulated cleanup"""
        self.logger.info("Simulated fan control cleanup completed")

class HomeAutomationSimulation:
    def __init__(self):
        """Initialize the home automation simulation"""
        self.running = False
        self.components = {}
        
        # Configure logging
        logging.basicConfig(
            level=getattr(logging, LOGGING_CONFIG['LOG_LEVEL']),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(LOGGING_CONFIG['LOG_FILE']),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
        # Initialize components
        self._initialize_components()
        
        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _initialize_components(self):
        """Initialize all system components"""
        try:
            self.logger.info("Initializing home automation simulation components...")
            
            # Initialize database
            self.components['database'] = DatabaseManager()
            self.logger.info("Database manager initialized")
            
            # Initialize MQTT client (optional for simulation)
            try:
                self.components['mqtt'] = MQTTClients(message_callback=self._handle_mqtt_message)
                self.logger.info("MQTT client initialized")
            except Exception as e:
                self.logger.warning(f"MQTT client not available: {e}")
                self.components['mqtt'] = None
            
            # Initialize simulated sensors
            self.components['dht22'] = SimulatedDHT22Monitor(data_callback=self._handle_sensor_data)
            self.logger.info("Simulated DHT22 sensor initialized")
            
            # Initialize actuators (real LEDs, simulated fan)
            self.components['lighting'] = LightingControl(status_callback=self._handle_actuator_status)
            self.components['fan'] = SimulatedFanControl(status_callback=self._handle_actuator_status)
            self.logger.info("Actuators initialized (real LEDs, simulated fan)")
            
            self.logger.info("All simulation components initialized successfully")
            
        except Exception as e:
            self.logger.error(f"Error initializing simulation components: {e}")
            raise
    
    def _handle_sensor_data(self, data):
        """Handle incoming sensor data"""
        try:
            self.logger.info(f"Simulated sensor data: {data}")
            
            # Save to database
            if 'temperature' in data:
                self.components['database'].save_sensor_data(
                    'temperature', data['sensor_id'], data['temperature'], 'C'
                )
            
            if 'humidity' in data:
                self.components['database'].save_sensor_data(
                    'humidity', data['sensor_id'], data['humidity'], '%'
                )
            
            # Publish to MQTT if available
            if self.components['mqtt']:
                if 'temperature' in data:
                    self.components['mqtt'].publish_sensor_data('temperature', {
                        'value': data['temperature'],
                        'unit': 'C',
                        'timestamp': data['timestamp']
                    })
                
                if 'humidity' in data:
                    self.components['mqtt'].publish_sensor_data('humidity', {
                        'value': data['humidity'],
                        'unit': '%',
                        'timestamp': data['timestamp']
                    })
                
        except Exception as e:
            self.logger.error(f"Error handling sensor data: {e}")
    
    def _handle_actuator_status(self, status):
        """Handle actuator status changes"""
        try:
            self.logger.info(f"Actuator status changed: {status}")
        except Exception as e:
            self.logger.error(f"Error handling actuator status: {e}")
    
    def _handle_mqtt_message(self, topic, data):
        """Handle incoming MQTT messages"""
        try:
            self.logger.info(f"MQTT message received on {topic}: {data}")
            
            # Handle different message types
            if 'lighting' in topic:
                self._handle_lighting_command(data)
            elif 'fan' in topic:
                self._handle_fan_command(data)
                
        except Exception as e:
            self.logger.error(f"Error handling MQTT message: {e}")
    
    def _handle_lighting_command(self, data):
        """Handle lighting control commands"""
        try:
            action = data.get('action')
            light = data.get('light', 'all')
            brightness = data.get('brightness', 100)
            
            if action == 'turn_on':
                if light == 'all':
                    self.components['lighting'].turn_on_all_lights(brightness)
                else:
                    self.components['lighting'].turn_on_light(light, brightness)
            elif action == 'turn_off':
                if light == 'all':
                    self.components['lighting'].turn_off_all_lights()
                else:
                    self.components['lighting'].turn_off_light(light)
            elif action == 'set_brightness':
                self.components['lighting'].set_light_brightness(light, brightness)
            elif action == 'set_color':
                red = data.get('red', 0)
                green = data.get('green', 0)
                blue = data.get('blue', 0)
                self.components['lighting'].set_color(red, green, blue)
                
        except Exception as e:
            self.logger.error(f"Error handling lighting command: {e}")
    
    def _handle_fan_command(self, data):
        """Handle fan control commands"""
        try:
            action = data.get('action')
            speed = data.get('speed', 50)
            
            if action == 'turn_on':
                self.components['fan'].turn_on(speed)
            elif action == 'turn_off':
                self.components['fan'].turn_off()
            elif action == 'set_speed':
                self.components['fan'].set_speed(speed)
            elif action == 'increase_speed':
                increment = data.get('increment', 10)
                self.components['fan'].increase_speed(increment)
            elif action == 'decrease_speed':
                decrement = data.get('decrement', 10)
                self.components['fan'].decrease_speed(decrement)
                
        except Exception as e:
            self.logger.error(f"Error handling fan command: {e}")
    
    def start(self):
        """Start the home automation simulation"""
        try:
            self.logger.info("Starting home automation simulation...")
            
            # Connect to MQTT broker if available
            if self.components['mqtt']:
                if not self.components['mqtt'].connect():
                    self.logger.warning("Failed to connect to MQTT broker - continuing without MQTT")
                    self.components['mqtt'] = None
            
            # Start sensor monitoring
            self.components['dht22'].start_monitoring()
            
            self.running = True
            self.logger.info("Home automation simulation started successfully")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error starting simulation: {e}")
            return False
    
    def stop(self):
        """Stop the home automation simulation"""
        try:
            self.logger.info("Stopping home automation simulation...")
            
            self.running = False
            
            # Stop sensor monitoring
            if 'dht22' in self.components:
                self.components['dht22'].stop_monitoring()
            
            # Disconnect from MQTT
            if 'mqtt' in self.components and self.components['mqtt']:
                self.components['mqtt'].disconnect()
            
            # Cleanup actuators
            if 'lighting' in self.components:
                self.components['lighting'].cleanup()
            
            if 'fan' in self.components:
                self.components['fan'].cleanup()
            
            self.logger.info("Home automation simulation stopped")
            
        except Exception as e:
            self.logger.error(f"Error stopping simulation: {e}")
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {signum}, shutting down...")
        self.stop()
        sys.exit(0)
    
    def run(self):
        """Main run loop"""
        if not self.start():
            self.logger.error("Failed to start simulation")
            return
        
        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            self.logger.info("Received keyboard interrupt")
        finally:
            self.stop()

def main():
    """Main entry point for simulation"""
    print("Elderly Home Automation System - SIMULATION MODE")
    print("=" * 50)
    print("This mode simulates sensor data and allows testing of:")
    print("- LED lighting control (real hardware)")
    print("- GUI interface")
    print("- Database operations")
    print("- MQTT communication (if available)")
    print("=" * 50)
    
    # Create and run the simulation
    system = HomeAutomationSimulation()
    system.run()

if __name__ == "__main__":
    main()

