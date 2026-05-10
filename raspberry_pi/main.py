"""
Main Application for Elderly Home Automation System
Coordinates all system components and provides the main entry point
"""

import sys
import os
import time
import logging
import signal
import threading
from datetime import datetime

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import *
from sensors.dht22_monitor import DHT22Monitor
from actuators.lighting_control import LightingControl
from actuators.fan_control import FanControl
from mqtt.mqtt_client import MQTTClients
from database.database_manager import DatabaseManager

class HomeAutomationSystem:
    def __init__(self, enable_gui: bool = False):
        """
        Initialize the home automation system
        
        Args:
            enable_gui: If True, initialize and integrate GUI
        """
        self.running = False
        self.components = {}
        self.enable_gui = enable_gui
        self.gui = None
        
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
            self.logger.info("Initializing home automation system components...")
            
            # Initialize database
            self.components['database'] = DatabaseManager()
            self.logger.info("Database manager initialized")
            
            # Initialize MQTT client
            self.components['mqtt'] = MQTTClients(message_callback=self._handle_mqtt_message)
            self.logger.info("MQTT client initialized")
            
            # Initialize sensors
            self.components['dht22'] = DHT22Monitor(data_callback=self._handle_sensor_data)
            self.logger.info("DHT22 sensor monitor initialized")
            
            # Initialize actuators
            self.components['lighting'] = LightingControl(status_callback=self._handle_actuator_status)
            self.components['fan'] = FanControl(status_callback=self._handle_actuator_status)
            self.logger.info("Actuators initialized")
            
            # Initialize GUI if enabled
            if self.enable_gui:
                from gui.terminal_gui import TerminalGUI
                self.gui = TerminalGUI(system_callback=self._handle_gui_command)
                self.logger.info("GUI initialized")
            
            self.logger.info("All components initialized successfully")
            
        except Exception as e:
            self.logger.error(f"Error initializing components: {e}")
            raise
    
    def _handle_sensor_data(self, data):
        """Handle incoming sensor data"""
        try:
            # Log sensor data
            self.logger.info(f"Sensor data received: {data}")
            
            # Save to database
            if 'temperature' in data:
                self.components['database'].save_sensor_data(
                    'temperature', data['sensor_id'], data['temperature'], 'C'
                )
            
            if 'humidity' in data:
                self.components['database'].save_sensor_data(
                    'humidity', data['sensor_id'], data['humidity'], '%'
                )
            
            # Publish to MQTT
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
            
            # Update GUI with real sensor data if GUI is enabled
            if self.gui and hasattr(self.gui, 'root') and self.gui.root and 'temperature' in data and 'humidity' in data:
                try:
                    # Use root.after() for thread-safe GUI updates from sensor callback thread
                    temp = data['temperature']
                    hum = data['humidity']
                    self.gui.root.after(0, lambda t=temp, h=hum: self.gui.update_environment_data(t, h))
                    self.logger.debug(f"GUI updated with temperature: {temp}°C, humidity: {hum}%")
                except Exception as gui_error:
                    self.logger.error(f"Error updating GUI with sensor data: {gui_error}")
                
        except Exception as e:
            self.logger.error(f"Error handling sensor data: {e}")
    
    def _handle_actuator_status(self, status):
        """Handle actuator status changes"""
        try:
            self.logger.info(f"Actuator status changed: {status}")
            
            # Save to database
            # This would need to be implemented based on the specific actuator
            
            # Publish to MQTT
            # This would need to be implemented based on the specific actuator
            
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
            elif 'emergency' in topic:
                self._handle_emergency_alert(data)
                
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
    
    def _handle_emergency_alert(self, data):
        """Handle emergency alerts"""
        try:
            self.logger.warning(f"Emergency alert received: {data}")
            
            # Here you would implement emergency response logic
            # such as sending SMS, email, or triggering alarms
            
        except Exception as e:
            self.logger.error(f"Error handling emergency alert: {e}")
    
    def _handle_gui_command(self, component, command):
        """Handle commands from GUI"""
        try:
            if component == 'lighting':
                self._handle_lighting_command(command)
            elif component == 'fan':
                self._handle_fan_command(command)
            elif component == 'emergency':
                self._handle_emergency_alert({'action': command.get('action')})
        except Exception as e:
            self.logger.error(f"Error handling GUI command: {e}")
    
    def start(self):
        """Start the home automation system"""
        try:
            self.logger.info("Starting home automation system...")
            
            # Connect to MQTT broker
            if not self.components['mqtt'].connect():
                self.logger.error("Failed to connect to MQTT broker")
                return False
            
            # Start sensor monitoring
            self.components['dht22'].start_monitoring()
            
            self.running = True
            self.logger.info("Home automation system started successfully")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error starting system: {e}")
            return False
    
    def stop(self):
        """Stop the home automation system"""
        try:
            self.logger.info("Stopping home automation system...")
            
            self.running = False
            
            # Stop sensor monitoring
            if 'dht22' in self.components:
                self.components['dht22'].stop_monitoring()
            
            # Disconnect from MQTT
            if 'mqtt' in self.components:
                self.components['mqtt'].disconnect()
            
            # Cleanup actuators
            if 'lighting' in self.components:
                self.components['lighting'].cleanup()
            
            if 'fan' in self.components:
                self.components['fan'].cleanup()
            
            self.logger.info("Home automation system stopped")
            
        except Exception as e:
            self.logger.error(f"Error stopping system: {e}")
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {signum}, shutting down...")
        self.stop()
        sys.exit(0)
    
    def run(self):
        """Main run loop"""
        if not self.start():
            self.logger.error("Failed to start system")
            return
        
        try:
            # If GUI is enabled, run it in the main thread
            if self.gui:
                self.logger.info("Starting GUI...")
                self.gui.run()
            else:
                # Otherwise, just keep running
                while self.running:
                    time.sleep(1)
        except KeyboardInterrupt:
            self.logger.info("Received keyboard interrupt")
        finally:
            self.stop()

def main():
    """Main entry point"""
    import sys
    
    print("Elderly Home Automation System")
    print("=" * 40)
    
    # Check if GUI should be enabled (use --gui flag)
    enable_gui = '--gui' in sys.argv or '-g' in sys.argv
    
    if enable_gui:
        print("GUI mode enabled - sensor data will be displayed in GUI")
    else:
        print("Headless mode - sensor data logged to console")
        print("Use --gui flag to enable GUI mode")
    
    # Create and run the system
    system = HomeAutomationSystem(enable_gui=enable_gui)
    system.run()

if __name__ == "__main__":
    main()

