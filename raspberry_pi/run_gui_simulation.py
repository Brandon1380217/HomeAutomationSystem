"""
GUI Launcher for Elderly Home Automation System
Runs the GUI with real DHT22 sensor data
"""

import sys
import os
import time
import threading
import logging
from datetime import datetime

# Add both import roots so mixed absolute imports work:
# - project_root for `config.*`
# - raspberry_pi_dir for `utils.*`, `database.*`, `gui.*`, etc.
raspberry_pi_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(raspberry_pi_dir)
if project_root not in sys.path:
    sys.path.insert(0, project_root)
if raspberry_pi_dir not in sys.path:
    sys.path.insert(0, raspberry_pi_dir)

from config.config import *

# Configure logging first
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    from sensors.dht22_monitor import DHT22Monitor
    DHT22_AVAILABLE = True
except ImportError as e:
    DHT22_AVAILABLE = False
    DHT22Monitor = None
    logger.warning(f"DHT22Monitor not available: {e}")

try:
    from actuators.lighting_control import LightingControl
    LIGHTING_AVAILABLE = True
except ImportError:
    LIGHTING_AVAILABLE = False
    LightingControl = None

try:
    from actuators.fan_control import FanControl
    FAN_AVAILABLE = True
except ImportError:
    FAN_AVAILABLE = False
    FanControl = None

from database.database_manager import DatabaseManager
from gui.terminal_gui import TerminalGUI

try:
    from utils.emergency_service import EmergencyService
    EMERGENCY_SERVICE_AVAILABLE = True
except Exception as _e:
    EMERGENCY_SERVICE_AVAILABLE = False
    EmergencyService = None
    logging.getLogger(__name__).warning(
        f"EmergencyService not available - SOS SMS will be disabled: {_e}"
    )

# Set when shutting down so sensor/periodic callbacks skip GUI updates (avoids "main thread is not in main loop")
_shutting_down = False

def system_callback(component, command):
    """Handle system commands from GUI"""
    print(f"System callback: {component} - {command}")
    
    if component == 'lighting':
        action = command.get('action')
        light = command.get('light', 'main')
        brightness = command.get('brightness', 100)
        
        if action == 'toggle':
            print(f"Toggling main light")
            # Get current LED state
            current_status = lighting.get_light_status('main')
            print(f"Current LED state: {current_status}")
            
            # Toggle the actual LED
            if current_status['enabled']:
                lighting.turn_off_light('main')
                print("LED turned OFF")
                # Update GUI status
                if hasattr(gui, 'lighting_status'):
                    gui.lighting_status['main'] = False
                    gui._update_light_buttons()
            else:
                lighting.turn_on_light('main', brightness)
                print(f"LED turned ON at {brightness}% brightness")
                # Update GUI status
                if hasattr(gui, 'lighting_status'):
                    gui.lighting_status['main'] = True
                    gui._update_light_buttons()
        elif action == 'turn_on':
            print(f"Turning on main light at {brightness}% brightness")
            lighting.turn_on_light('main', brightness)
            if hasattr(gui, 'lighting_status'):
                gui.lighting_status['main'] = True
                gui._update_light_buttons()
        elif action == 'turn_off':
            print("Turning off main light")
            lighting.turn_off_light('main')
            if hasattr(gui, 'lighting_status'):
                gui.lighting_status['main'] = False
                gui._update_light_buttons()
        elif action == 'set_brightness':
            print(f"Setting main light brightness to {brightness}%")
            lighting.set_light_brightness('main', brightness)
        elif action == 'turn_on_all':
            print(f"Turning on main light at {brightness}% brightness")
            lighting.turn_on_light('main', brightness)
            if hasattr(gui, 'lighting_status'):
                gui.lighting_status['main'] = True
                gui._update_light_buttons()
        elif action == 'turn_off_all':
            print("Turning off main light")
            lighting.turn_off_light('main')
            if hasattr(gui, 'lighting_status'):
                gui.lighting_status['main'] = False
                gui._update_light_buttons()
    
    elif component == 'fan':
        action = command.get('action')
        speed = command.get('speed', 50)
        
        if fan:
            if action == 'turn_on':
                print(f"Turning on fan at {speed}% speed")
                fan.turn_on(speed)
                if hasattr(gui, 'fan_status'):
                    gui.fan_status['enabled'] = True
                    gui.fan_status['speed'] = speed
                    gui._update_fan_display()
            elif action == 'turn_off':
                print("Turning off fan")
                fan.turn_off()
                if hasattr(gui, 'fan_status'):
                    gui.fan_status['enabled'] = False
                    gui.fan_status['speed'] = 0
                    gui._update_fan_display()
            elif action == 'set_speed':
                print(f"Setting fan speed to {speed}%")
                fan.set_speed(speed)
                if hasattr(gui, 'fan_status'):
                    gui.fan_status['speed'] = speed
                    gui._update_fan_display()
            elif action == 'increase_speed':
                increment = command.get('increment', 10)
                print(f"Increasing fan speed by {increment}%")
                fan.increase_speed(increment)
                if hasattr(gui, 'fan_status'):
                    gui.fan_status['speed'] = fan.get_speed()
                    gui._update_fan_display()
            elif action == 'decrease_speed':
                decrement = command.get('decrement', 10)
                print(f"Decreasing fan speed by {decrement}%")
                fan.decrease_speed(decrement)
                if hasattr(gui, 'fan_status'):
                    gui.fan_status['speed'] = fan.get_speed()
                    gui._update_fan_display()
        else:
            print(f"Fan control not initialized - {action}")
    
    elif component == 'emergency':
        action = command.get('action')
        if action == 'sos_alert':
            print("SOS ALERT TRIGGERED")
            if emergency_service is not None:
                try:
                    result = emergency_service.trigger_sos_alert(
                        reason="GUI SOS button"
                    )
                    print(
                        f"SOS dispatch: {result.get('sent', 0)} sent / "
                        f"{result.get('failed', 0)} failed "
                        f"(status={result.get('status')})"
                    )
                except Exception as sos_err:
                    logger.error(f"trigger_sos_alert failed: {sos_err}", exc_info=True)
                    print(f"SOS dispatch ERROR: {sos_err}")
            else:
                print("EmergencyService unavailable - SMS not sent")

# Global variables for sensor, lighting control, fan control, and GUI
dht22_sensor = None
lighting = None
fan = None
gui = None
db = None
emergency_service = None

def handle_sensor_data(data):
    """Callback function for DHT22 sensor data - updates GUI with real sensor readings"""
    global gui
    try:
        print(f"[SENSOR CALLBACK] Received data: {data}")  # Debug output
        logger.info(f"Received sensor data: {data}")
        
        if 'temperature' in data and 'humidity' in data:
            temperature = data['temperature']
            humidity = data['humidity']
            
            print(f"[SENSOR CALLBACK] Temperature: {temperature}°C, Humidity: {humidity}%")
            logger.info(f"Received sensor data - Temperature: {temperature}°C, Humidity: {humidity}%")
            
            # Save to database
            if db:
                try:
                    db.save_sensor_data('temperature', data.get('sensor_id', 'DHT22_001'), temperature, 'C')
                    db.save_sensor_data('humidity', data.get('sensor_id', 'DHT22_001'), humidity, '%')
                    print(f"[DATABASE] Saved sensor data to database")
                except Exception as db_error:
                    logger.error(f"Error saving to database: {db_error}")
                    print(f"[DATABASE ERROR] {db_error}")
            
            # Update GUI with real sensor data (thread-safe)
            if _shutting_down:
                return
            if gui and getattr(gui, "_medication_capture_active", False):
                return
            if gui:
                try:
                    # Check if GUI components exist
                    if hasattr(gui, 'root') and gui.root and hasattr(gui, 'temp_label') and hasattr(gui, 'humidity_label'):
                        temp_val = temperature
                        hum_val = humidity

                        def update_gui():
                            if _shutting_down:
                                return
                            try:
                                gui.update_environment_data(temp_val, hum_val)
                            except Exception as update_error:
                                logger.debug(f"GUI update during shutdown: {update_error}")

                        try:
                            gui.root.after(0, update_gui)
                            logger.info(f"GUI update scheduled - Temp: {temperature}°C, Humidity: {humidity}%")
                        except RuntimeError as re:
                            if "main loop" not in str(re).lower():
                                raise
                            # Main loop already stopped (e.g. Ctrl+C); skip silently
                    else:
                        logger.warning("GUI components not ready for update")
                except RuntimeError as re:
                    if "main loop" in str(re).lower():
                        pass  # Shutdown in progress
                    else:
                        logger.error(f"Error updating GUI with sensor data: {re}", exc_info=True)
                except Exception as gui_error:
                    logger.error(f"Error updating GUI with sensor data: {gui_error}", exc_info=True)
            else:
                print(f"[GUI UPDATE ERROR] GUI is None!")
                logger.warning("GUI is None, cannot update")
        else:
            logger.warning(f"Incomplete sensor data received: {data}")
            print(f"[SENSOR CALLBACK] Incomplete data: {data}")
            
    except Exception as e:
        logger.error(f"Error handling sensor data: {e}", exc_info=True)
        print(f"[SENSOR CALLBACK ERROR] {e}")

def main():
    """Main entry point for GUI with real sensor data"""
    global dht22_sensor, lighting, fan, gui, db, emergency_service
    
    print("Elderly Home Automation System - GUI with Real Sensor Data")
    print("=" * 60)
    print("Starting GUI with REAL DHT22 sensor data...")
    print("Hardware components:")
    print("- DHT22 sensor (check config for GPIO pin) - Real temperature/humidity readings")
    print("- LED lighting control (GPIO 18) - Real hardware")
    print("- Fan control with L298 driver - Real hardware")
    print("- Touch interface GUI")
    print("- Voice commands")
    print("- Emergency SOS button")
    print("=" * 60)
    
    try:
        # IMPORTANT: Initialize DHT22 sensor FIRST before any RPi.GPIO components
        # This avoids GPIO conflicts between Adafruit CircuitPython and RPi.GPIO
        
        # Initialize database
        print("\n[1/6] Initializing database...")
        db = DatabaseManager()
        print("✓ Database initialized")

        # Initialize emergency (SOS -> SMS) service. The GUI's SOS button
        # calls system_callback('emergency', 'sos_alert'); that handler
        # dispatches to emergency_service.trigger_sos_alert(...). The
        # callback below logs every dispatch into the emergency_events
        # table so we have a record even if SMS delivery fails.
        if EMERGENCY_SERVICE_AVAILABLE and EmergencyService is not None:
            def _on_emergency_alert(alert):
                try:
                    if db is not None:
                        db.log_emergency_event(
                            reason=alert.get("reason", "sos"),
                            contacts_notified=alert.get("sent", 0),
                            contacts_failed=alert.get("failed", 0),
                            status=alert.get("status", "ok"),
                        )
                except Exception as log_err:
                    logger.error(
                        f"Failed to log emergency event to DB: {log_err}",
                        exc_info=True,
                    )

            try:
                emergency_service = EmergencyService(
                    emergency_callback=_on_emergency_alert
                )
                print("✓ Emergency (SOS SMS) service initialized")
            except Exception as svc_err:
                emergency_service = None
                logger.error(
                    f"EmergencyService init failed: {svc_err}",
                    exc_info=True,
                )
                print(f"⚠ Emergency service init failed: {svc_err}")
        else:
            emergency_service = None
            print("⚠ Emergency service unavailable - SOS SMS disabled")
        
        # Initialize DHT22 sensor FIRST (before RPi.GPIO components to avoid conflicts)
        print("\n[2/6] Initializing DHT22 sensor (MUST BE FIRST to avoid GPIO conflicts)...")
        if not DHT22_AVAILABLE or DHT22Monitor is None:
            print("⚠ DHT22 sensor not available (hardware libraries not installed)")
            print("  Install with: pip install adafruit-circuitpython-dht")
            print("  Continuing without sensor - GUI will show placeholder values")
            dht22_sensor = None
        else:
            try:
                dht22_sensor = DHT22Monitor(data_callback=handle_sensor_data)
                sensor_pin = dht22_sensor.pin
                print(f"✓ DHT22 sensor initialized on GPIO {sensor_pin}")
                
                # Test immediate reading to verify it works
                print("    Testing immediate sensor reading...")
                time.sleep(1)  # Give sensor a moment
                test_reading = dht22_sensor.get_current_reading()
                if test_reading:
                    print(f"    ✓ Sensor responding: {test_reading.get('temperature', 'N/A')}°C, {test_reading.get('humidity', 'N/A')}%")
                else:
                    print("    ⚠ No reading yet (will start monitoring)")
                    
            except Exception as sensor_error:
                logger.error(f"Failed to initialize DHT22 sensor: {sensor_error}", exc_info=True)
                print(f"✗ Error: Could not initialize DHT22 sensor")
                print(f"  Error details: {sensor_error}")
                print("\n  Troubleshooting:")
                print("  1. Check if GPIO is already in use:")
                print("     - Stop any other programs using GPIO")
                print("     - Check: python check_gpio_conflicts.py")
                print("  2. Check wiring:")
                print("     - + to 5V (Pin 2) recommended, or 3.3V (Pin 1)")
                print("     - - to GND (Pin 6)")
                print("     - OUT to GPIO 4 (Pin 7) - check config/config.py for current pin")
                print("  3. Check library: pip install adafruit-circuitpython-dht")
                print("  4. Verify sensor pin in config/config.py matches your wiring")
                print("  Continuing without sensor...")
                dht22_sensor = None
        
        # Initialize lighting control (uses RPi.GPIO - may conflict if done before DHT22)
        print("\n[3/6] Initializing lighting control...")
        if not LIGHTING_AVAILABLE or LightingControl is None:
            print("⚠ Lighting control not available")
            lighting = None
        else:
            try:
                lighting = LightingControl()
                print("✓ Lighting control initialized on GPIO 18")
            except Exception as light_error:
                logger.error(f"Failed to initialize lighting: {light_error}")
                print(f"⚠ Warning: Could not initialize lighting control: {light_error}")
                lighting = None
        
        # Initialize fan control with L298 driver (uses RPi.GPIO)
        print("\n[4/6] Initializing fan control...")
        if not FAN_AVAILABLE or FanControl is None:
            print("⚠ Fan control not available")
            fan = None
        else:
            try:
                fan = FanControl(use_l298=True)  # Set to True for L298, False for single-pin PWM
                print("✓ Fan control initialized (L298 mode)")
            except Exception as fan_error:
                logger.error(f"Failed to initialize fan: {fan_error}")
                print(f"⚠ Warning: Could not initialize fan control: {fan_error}")
                fan = None
        
        # Create GUI
        print("\n[5/6] Starting GUI...")
        gui = TerminalGUI(system_callback=system_callback)
        # Fixed resolution 1024x600, fullscreen (fills the display)
        if gui and hasattr(gui, 'root') and gui.root:
            gui.root.geometry('1024x600')
            gui.root.attributes('-fullscreen', True)
        print("✓ GUI initialized (1024x600 fullscreen)")
        
        # Give GUI a moment to fully initialize
        time.sleep(0.5)
        
        # Start DHT22 sensor monitoring (this will call handle_sensor_data callback)
        print("\n[6/6] Starting DHT22 sensor monitoring...")
        if dht22_sensor:
            dht22_sensor.start_monitoring()
            print("✓ Sensor monitoring started - GUI will update automatically every 5 seconds")
        else:
            print("⚠ Sensor monitoring skipped (sensor not available)")
            # Set placeholder values in GUI
            if gui and hasattr(gui, 'root') and gui.root:
                gui.root.after(100, lambda: gui.update_environment_data(22.0, 50.0))
        
        # Fallback mechanism: periodically check for sensor readings and update GUI
        # This ensures GUI updates even if callback has issues
        if dht22_sensor:
            def periodic_gui_update():
                """Periodically check sensor and update GUI as fallback"""
                while not _shutting_down:
                    try:
                        time.sleep(6)  # Check every 6 seconds (slightly after sensor reading interval)
                        if _shutting_down:
                            break
                        if dht22_sensor and gui:
                            reading = dht22_sensor.get_current_reading()
                            if reading and 'temperature' in reading and 'humidity' in reading:
                                if hasattr(gui, 'root') and gui.root:
                                    try:
                                        temp = reading.get('temperature', 0)
                                        hum = reading.get('humidity', 0)
                                        gui.root.after(0, lambda t=temp, h=hum: gui.update_environment_data(t, h))
                                        logger.debug(f"Fallback GUI update: {temp}°C, {hum}%")
                                    except RuntimeError as re:
                                        if "main loop" not in str(re).lower():
                                            logger.error(f"Error in periodic GUI update: {re}")
                    except Exception as e:
                        if not _shutting_down:
                            logger.error(f"Error in periodic GUI update: {e}")

            # Start fallback update thread
            fallback_thread = threading.Thread(target=periodic_gui_update, daemon=True)
            fallback_thread.start()
            print("✓ Fallback GUI update mechanism started")
        
        # Wait a moment for first reading
        print("Waiting for first sensor reading...")
        time.sleep(3)
        
        # Check if we got any readings and do initial update
        if dht22_sensor:
            last_reading = dht22_sensor.get_current_reading()
            if last_reading and 'temperature' in last_reading and 'humidity' in last_reading:
                print(f"✓ First reading received: Temp={last_reading['temperature']}°C, Hum={last_reading['humidity']}%")
                # Manually trigger GUI update with first reading
                if gui and hasattr(gui, 'root') and gui.root:
                    def initial_update():
                        gui.update_environment_data(
                            last_reading.get('temperature', 0),
                            last_reading.get('humidity', 0)
                        )
                        print(f"[INITIAL UPDATE] GUI labels should now show: {last_reading['temperature']}°C, {last_reading['humidity']}%")
                    gui.root.after(100, initial_update)  # Small delay to ensure GUI is ready
            else:
                print("⚠ No readings yet - sensor may need more time or check connections")
                print("  - Check sensor wiring: + to 5V (Pin 2) or 3.3V (Pin 1), - to GND, OUT to GPIO 17 (Pin 11)")
                print("  - Check console logs for sensor errors")
                print("  - GUI will update automatically when sensor readings become available")
        else:
            print("⚠ Sensor not available - GUI showing placeholder values")
        
        print("\n" + "=" * 60)
        print("System is running!")
        print("GUI will display real temperature and humidity from DHT22 sensor")
        print("Watch console for [SENSOR CALLBACK] messages to verify data flow")
        print("Press Ctrl+C to exit")
        print("=" * 60)
        
        # Run GUI (this blocks until GUI is closed)
        gui.run()
        
    except KeyboardInterrupt:
        print("\n\nReceived shutdown signal...")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        print(f"\n✗ Fatal error: {e}")
        print("Check the logs for more details")
    finally:
        global _shutting_down
        _shutting_down = True
        print("\nCleaning up...")
        try:
            # Stop sensor first so callbacks don't try to update GUI
            if dht22_sensor:
                dht22_sensor.stop_monitoring()
                print("✓ Sensor monitoring stopped")

            # Fan before lighting: lighting.cleanup() calls GPIO.cleanup() which clears
            # GPIO state; fan must clean up while GPIO is still valid.
            if fan:
                try:
                    fan.cleanup()
                    print("✓ Fan control cleaned up")
                except Exception as fan_err:
                    logger.debug(f"Fan cleanup: {fan_err}")

            if lighting:
                lighting.cleanup()
                print("✓ Lighting control cleaned up")

            print("\n✓ System stopped successfully")
        except Exception as cleanup_error:
            logger.error(f"Error during cleanup: {cleanup_error}")
            print(f"⚠ Warning during cleanup: {cleanup_error}")

if __name__ == "__main__":
    main()
