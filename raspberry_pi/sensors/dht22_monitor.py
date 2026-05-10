"""
DHT22 Temperature and Humidity Sensor Monitor
Monitors environmental conditions with 5-second polling interval

Uses use_pulseio=False to avoid "Unable to set line N to input" on Raspberry Pi
(PulseIO/libgpiod can leave GPIO locked). If you still see that error from an
older run, try: killall libgpiod_pulsein   or reboot.
"""

import time
import logging
import threading
from datetime import datetime
from typing import Dict, Optional, Callable

# Optional hardware imports (for non-Raspberry Pi systems or when libraries aren't installed)
try:
    import adafruit_dht
    import board
    HARDWARE_AVAILABLE = True
except ImportError:
    HARDWARE_AVAILABLE = False
    logger = logging.getLogger(__name__)
    logger.warning("adafruit_dht/board not installed. DHT22 sensor features will be disabled.")

# Try to import config, but don't fail if it doesn't exist
try:
    from config.config import SENSOR_CONFIG, GPIO_PINS
except ImportError:
    SENSOR_CONFIG = {
        'DHT22_POLL_INTERVAL': 5,
        'DHT22_STARTUP_DELAY_SEC': 2.0,
        'DHT22_READ_RETRIES': 4,
        'DHT22_RETRY_DELAY_SEC': 1.0,
        'TEMPERATURE_THRESHOLD_HIGH': 30,
        'TEMPERATURE_THRESHOLD_LOW': 18,
        'HUMIDITY_THRESHOLD_HIGH': 70,
        'HUMIDITY_THRESHOLD_LOW': 40,
    }
    GPIO_PINS = {'DHT22_DATA': 4}  # GPIO 4 = physical Pin 7
    logger = logging.getLogger(__name__)
    logger.warning("Config not available. Using defaults.")

class DHT22Monitor:
    def __init__(self, data_callback: Optional[Callable] = None):
        """
        Initialize DHT22 sensor monitor
        
        Args:
            data_callback: Function to call when new sensor data is available
        """
        self.pin = GPIO_PINS['DHT22_DATA']
        self.data_callback = data_callback
        self.monitoring = False
        self.monitor_thread = None
        self.last_reading = None
        
        # Configure logging first (before using logger)
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize DHT sensor (only if hardware libraries are available)
        self.sensor = None
        if not HARDWARE_AVAILABLE:
            self.logger.warning("Hardware libraries not available. DHT22 sensor disabled.")
            return
            
        try:
            # Map GPIO pin to board pin
            pin_map = {
                4: board.D4,   # GPIO 4 = physical Pin 7
                17: board.D17,
                18: board.D18,
                19: board.D19,
                20: board.D20,
                21: board.D21,
                22: board.D22,
                23: board.D23,
                24: board.D24,
                25: board.D25,
                27: board.D27,
            }
            board_pin = pin_map.get(self.pin, board.D4)  # Default GPIO 4 (Pin 7) if pin not in map
            # use_pulseio=False avoids "Unable to set line N to input" by using bit-bang instead of
            # libgpiod_pulsein, which can leave GPIO locked after exit or when running with GUI.
            self.sensor = adafruit_dht.DHT22(board_pin, use_pulseio=False)
            self.logger.info(f"DHT22 sensor initialized on GPIO {self.pin} (board.D{self.pin})")
        except Exception as e:
            self.logger.error(f"Error initializing DHT22 sensor: {e}")
            self.sensor = None
        
    def start_monitoring(self):
        """Start continuous monitoring in a separate thread"""
        if not self.monitoring:
            self.monitoring = True
            self.monitor_thread = threading.Thread(target=self._monitor_loop)
            self.monitor_thread.daemon = True
            self.monitor_thread.start()
            self.logger.info("DHT22 monitoring started")
    
    def stop_monitoring(self):
        """Stop monitoring"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join(timeout=5)
        self.logger.info("DHT22 monitoring stopped")

    def _read_temperature_humidity(self):
        """
        Read DHT22 with multiple retries. The sensor often returns RuntimeError
        (checksum, full buffer, timing) on individual attempts; spacing retries helps.

        Returns:
            (temperature, humidity) or (None, None) if all attempts fail.
        """
        if self.sensor is None:
            return None, None

        retries = int(SENSOR_CONFIG.get("DHT22_READ_RETRIES", 4))
        retry_delay = float(SENSOR_CONFIG.get("DHT22_RETRY_DELAY_SEC", 1.0))
        last_err = None

        for attempt in range(retries):
            try:
                temperature = self.sensor.temperature
                humidity = self.sensor.humidity
                if temperature is not None and humidity is not None:
                    return temperature, humidity
                last_err = "temperature or humidity was None"
            except RuntimeError as e:
                last_err = str(e)
                low = last_err.lower()
                if "full buffer" in low or "checksum" in low:
                    self.logger.debug(
                        "DHT22 attempt %s/%s: %s",
                        attempt + 1,
                        retries,
                        last_err,
                    )
                else:
                    self.logger.warning(
                        "DHT22 attempt %s/%s: %s",
                        attempt + 1,
                        retries,
                        last_err,
                    )
            if attempt < retries - 1:
                time.sleep(retry_delay)

        self.logger.warning(
            "DHT22 read failed after %s attempts (last error: %s)",
            retries,
            last_err,
        )
        return None, None
    
    def _monitor_loop(self):
        """Main monitoring loop"""
        startup_delay = float(SENSOR_CONFIG.get("DHT22_STARTUP_DELAY_SEC", 2.0))
        if startup_delay > 0:
            self.logger.info(
                "DHT22 waiting %.1fs before first read (startup stabilisation)",
                startup_delay,
            )
            time.sleep(startup_delay)

        while self.monitoring:
            try:
                # Read sensor data
                if self.sensor is None:
                    self.logger.warning("DHT22 sensor not initialized")
                    time.sleep(SENSOR_CONFIG['DHT22_POLL_INTERVAL'])
                    continue

                temperature, humidity = self._read_temperature_humidity()

                if humidity is not None and temperature is not None:
                    # Create reading data
                    reading = {
                        'timestamp': datetime.now().isoformat(),
                        'temperature': round(temperature, 1),
                        'humidity': round(humidity, 1),
                        'sensor_id': 'DHT22_001'
                    }
                    
                    # Store last reading
                    self.last_reading = reading
                    
                    # Log the reading
                    self.logger.info(
                        f"Temperature: {temperature:.1f}°C, "
                        f"Humidity: {humidity:.1f}%"
                    )
                    
                    # Check thresholds and generate alerts
                    self._check_thresholds(reading)
                    
                    # Call data callback if provided
                    if self.data_callback:
                        self.data_callback(reading)
                        
                else:
                    # Failure already logged in _read_temperature_humidity; keep last_reading for GUI
                    self.logger.debug("DHT22 cycle skipped (no new reading this interval)")
                    
            except Exception as e:
                self.logger.error(f"Error reading DHT22 sensor: {e}")
            
            # Wait for next reading
            time.sleep(SENSOR_CONFIG['DHT22_POLL_INTERVAL'])
    
    def _check_thresholds(self, reading: Dict):
        """Check sensor readings against configured thresholds"""
        temp = reading['temperature']
        humidity = reading['humidity']
        
        # Temperature alerts
        if temp > SENSOR_CONFIG['TEMPERATURE_THRESHOLD_HIGH']:
            self.logger.warning(f"High temperature alert: {temp}°C")
            self._generate_alert('high_temperature', temp)
        elif temp < SENSOR_CONFIG['TEMPERATURE_THRESHOLD_LOW']:
            self.logger.warning(f"Low temperature alert: {temp}°C")
            self._generate_alert('low_temperature', temp)
        
        # Humidity alerts
        if humidity > SENSOR_CONFIG['HUMIDITY_THRESHOLD_HIGH']:
            self.logger.warning(f"High humidity alert: {humidity}%")
            self._generate_alert('high_humidity', humidity)
        elif humidity < SENSOR_CONFIG['HUMIDITY_THRESHOLD_LOW']:
            self.logger.warning(f"Low humidity alert: {humidity}%")
            self._generate_alert('low_humidity', humidity)
    
    def _generate_alert(self, alert_type: str, value: float):
        """Generate alert for threshold violations"""
        alert = {
            'type': alert_type,
            'value': value,
            'timestamp': datetime.now().isoformat(),
            'severity': 'warning'
        }
        
        # Here you would typically send the alert via MQTT or other means
        self.logger.info(f"Alert generated: {alert}")
    
    def get_current_reading(self) -> Optional[Dict]:
        """Get the most recent sensor reading"""
        return self.last_reading
    
    def get_sensor_info(self) -> Dict:
        """Get sensor information"""
        return {
            'sensor_type': 'DHT22',
            'pin': self.pin,
            'poll_interval': SENSOR_CONFIG['DHT22_POLL_INTERVAL'],
            'monitoring': self.monitoring
        }

# Example usage
if __name__ == "__main__":
    def data_handler(reading):
        print(f"New reading: {reading}")
    
    monitor = DHT22Monitor(data_callback=data_handler)
    monitor.start_monitoring()
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        monitor.stop_monitoring()
        print("Monitoring stopped")
