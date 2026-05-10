"""
Live DHT22 sensor readings in the terminal.
Run from the raspberry_pi directory to see temperature and humidity every 5 seconds:

  cd raspberry_pi
  python read_sensor_live.py

DHT22 data: GPIO 4 (physical Pin 7). Ctrl+C to stop.
"""

import sys
import os
import time

# Project root (for config); run from raspberry_pi so sensors is importable
_script_dir = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(_script_dir)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# DHT22 data out on GPIO 4 (physical Pin 7)
DHT22_GPIO_PIN = 4

def main():
    try:
        from config.config import GPIO_PINS
        GPIO_PINS['DHT22_DATA'] = DHT22_GPIO_PIN
    except ImportError:
        pass
    try:
        from sensors.dht22_monitor import DHT22Monitor
    except ImportError as e:
        print("DHT22 monitor not available:", e)
        print("Run from raspberry_pi directory so sensors and config are on the path.")
        return

    def on_reading(reading):
        if reading:
            print(
                f"  [callback] {reading.get('temperature')}°C  "
                f"{reading.get('humidity')}%  "
                f"({reading.get('timestamp', '')})"
            )

    print("DHT22 live readings (Ctrl+C to stop)")
    print(f"DHT22 data: GPIO {DHT22_GPIO_PIN} (physical Pin 7). Poll interval: 5 s.")
    print("-" * 50)

    monitor = DHT22Monitor(data_callback=on_reading)
    if monitor.sensor is None:
        print("Sensor not initialized. Check wiring and libraries.")
        return
    monitor.start_monitoring()

    try:
        while True:
            time.sleep(5)
            r = monitor.get_current_reading()
            if r:
                print(
                    f"  LIVE ->  Temp: {r['temperature']}°C  "
                    f"Humidity: {r['humidity']}%"
                )
            else:
                print("  LIVE ->  (waiting for first reading...)")
    except KeyboardInterrupt:
        pass
    finally:
        monitor.stop_monitoring()
        print("\nStopped.")

if __name__ == "__main__":
    main()
