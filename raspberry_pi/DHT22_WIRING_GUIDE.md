# DHT22 Sensor Wiring Guide

## 3-Pin Module with 5V Power (Recommended)

### Wiring Configuration
```
DHT22 Module    →    Raspberry Pi
─────────────────────────────────
+ (VCC/5V)      →    Pin 2 (5V)     ← 5V Power (More Reliable)
- (GND)         →    Pin 6 (GND)
OUT (DATA)      →    Pin 11 (GPIO 17)  ← 3.3V Safe (with level shifting module)
```

### Physical Pin Connections
- **+ (VCC)**: Connect to **Pin 2 (5V)** - More reliable than 3.3V
- **- (GND)**: Connect to **Pin 6 (GND)** or any GND pin
- **OUT (DATA)**: Connect to **Pin 11 (GPIO 17)**

### Why 5V?
- DHT22 sensors are more reliable with 5V power
- Provides better signal strength and range
- Most 3-pin modules have built-in level shifting to protect GPIO pins

### Safety Note
⚠️ **IMPORTANT**: Most 3-pin DHT22 modules have built-in protection/level shifting. However, if you're using a raw DHT22 sensor without a module, you should use a voltage divider to protect the GPIO pin.

## 3-Pin Module with 3.3V Power (Original)

### Wiring Configuration
```
DHT22 Module    →    Raspberry Pi
─────────────────────────────────
+ (VCC/3.3V)    →    Pin 1 (3.3V)
- (GND)         →    Pin 6 (GND)
OUT (DATA)      →    Pin 11 (GPIO 17)
```

## Pin Reference (Physical Header)

```
       3.3V  [1]  [2]  5V      ← Use Pin 2 for 5V power
     GPIO 2  [3]  [4]  5V
     GPIO 3  [5]  [6]  GND     ← GND
     GPIO 4  [7]  [8]  GPIO 14
        GND  [9] [10]  GPIO 15
    GPIO 17 [11] [12]  GPIO 18 ← DATA wire connects here
    GPIO 27 [13] [14]  GND
    GPIO 22 [15] [16]  GPIO 23
       3.3V [17] [18]  GPIO 24
    GPIO 10 [19] [20]  GND
     GPIO 9 [21] [22]  GPIO 25
    GPIO 11 [23] [24]  GPIO 8
        GND [25] [26]  GPIO 7
```

## Troubleshooting

### No Readings?
1. ✅ **Try 5V power** - Most reliable solution
2. Check DATA wire is on GPIO 17 (Pin 11)
3. Check all connections are secure
4. Wait 2-3 seconds between readings (DHT22 needs time)
5. Keep wires short (under 20cm/8 inches)

### Still Not Working?
1. Try different GPIO pin (GPIO 27 on Pin 13)
2. Check sensor is working with: `python test_dht22_direct.py`
3. Verify library: `pip install adafruit-circuitpython-dht`
4. Check GPIO permissions: `sudo usermod -a -G gpio $USER`

## Testing After Wiring Change

After changing to 5V power:

```bash
cd raspberry_pi
python test_dht22_direct.py
```

You should see successful readings within a few attempts.

