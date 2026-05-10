# Keyes L298 Motor Driver Wiring Guide

## Problem Fixed

The original code used **single-pin PWM** control, but the **Keyes L298** motor driver requires **3 GPIO pins**:
- **ENA** (Enable A) - PWM speed control
- **IN1** (Input 1) - Direction control
- **IN2** (Input 2) - Direction control

## Updated Code

The code has been updated to support L298 motor driver with proper 3-pin control.

---

## Wiring Connections

### Keyes L298 to Raspberry Pi

```
Keyes L298 Module          Raspberry Pi GPIO
═══════════════════        ═══════════════════
ENA (Enable A)      →      GPIO 21 (PWM)
IN1 (Input 1)       →      GPIO 26 (Direction)
IN2 (Input 2)       →      GPIO 27 (Direction)
VCC                 →      5V (Pin 2 or 4)
GND                 →      GND (Pin 6 or 9)
```

### TT Motor to L298

```
TT Motor Wires              Keyes L298 Module
══════════════              ════════════════════
TT Motor Red Wire    →      OUT1
TT Motor Black Wire  →      OUT2
```

### Power Supply

```
External Power             Keyes L298 Module
══════════════             ════════════════════
Positive (+)       →       +12V or +5V
Negative (-)       →       GND
```

**Note:** If using small TT motors, you may connect Raspberry Pi 5V to VCC and use same ground.

---

## Pin Configuration (config.py)

The updated GPIO pins are:

```python
'FAN_ENA': 21,   # Enable/PWM pin
'FAN_IN1': 26,   # Direction control 1
'FAN_IN2': 27,   # Direction control 2
```

---

## How L298 Control Works

### Speed Control:
- **ENA pin** receives PWM signal (0-100% duty cycle)
- Higher duty cycle = faster motor speed

### Direction Control:
- **IN1 = HIGH, IN2 = LOW** = Forward
- **IN1 = LOW, IN2 = HIGH** = Reverse
- **IN1 = LOW, IN2 = LOW** = Stop (brake)

Current code always runs **forward direction** for fan use.

---

## Troubleshooting

### Motor Doesn't Start

1. **Check Power Supply:**
   ```bash
   # Verify L298 has power (LED on module should light up)
   ```

2. **Check Wiring:**
   - ENA connected to GPIO 21
   - IN1 connected to GPIO 26
   - IN2 connected to GPIO 27
   - All GND connected together
   - Motor wires to OUT1 and OUT2

3. **Check GPIO Pin Status:**
   ```python
   # Test pins manually
   import RPi.GPIO as GPIO
   GPIO.setmode(GPIO.BCM)
   GPIO.setup(26, GPIO.OUT)
   GPIO.setup(27, GPIO.OUT)
   GPIO.output(26, GPIO.HIGH)  # Set direction
   GPIO.output(27, GPIO.LOW)
   ```

4. **Check Voltage:**
   - TT motors typically need 3-6V
   - Verify motor voltage matches power supply
   - Use jumper on L298 to enable motor outputs

### Motor Runs But Speed Doesn't Change

- **Issue:** PWM not working properly
- **Solution:** Verify GPIO 21 supports PWM (it does on Raspberry Pi)

### Motor Runs in Wrong Direction

- **Solution:** Swap IN1 and IN2 wires, OR swap motor wires (OUT1 ↔ OUT2)

---

## Testing the Motor

### Test Script

Run this to test motor without GUI:

```python
cd /home/fypuser/elderly-home-automation/raspberry_pi
python3 actuators/fan_control.py
```

This will:
- Turn on motor at 30% speed
- Increase to 60%
- Decrease to 20%
- Turn off

### Check Logs

When running the GUI simulation, check the logs for:

```
L298 Motor Driver setup completed:
  ENA (PWM): GPIO 21
  IN1: GPIO 26
  IN2: GPIO 27
Set fan speed to 50% (L298: True)
```

---

## Keyes L298 Module Features

- **Enable Jumper:** If L298 has enable jumper, make sure it's removed to allow PWM control
- **5V/12V Jumper:** Set according to your motor voltage
- **LED Indicators:** Module LED indicates power and status

---

## Common Issues & Solutions

### Issue: "GPIO already in use"

**Solution:** Make sure you're not running multiple instances. Kill previous processes:
```bash
pkill -f run_gui_simulation
```

### Issue: Motor vibrates but doesn't rotate

**Possible causes:**
1. Not enough power
2. Motor wires not connected properly
3. Enable jumper still on L298
4. PWM frequency too high

**Solution:** Try lowering PWM frequency in `config.py`:
```python
'PWM_FREQUENCY': 500,  # Lower from 1000 to 500 Hz
```

### Issue: Motor runs at full speed only

**Solution:** This means PWM isn't working. Check:
- ENA pin is connected correctly
- No enable jumper on L298
- GPIO pin supports PWM (GPIO 21 does)

---

## Verification Steps

1. ✅ **Code updated** - `fan_control.py` now supports L298
2. ✅ **Pins configured** - GPIO 21, 26, 27 set in config
3. ✅ **GUI integration** - Fan control initialized in simulation
4. ⚠️ **Hardware wiring** - Follow diagram above
5. ⚠️ **Power supply** - Ensure adequate voltage/current
6. ⚠️ **Enable jumper** - Remove if present on L298

---

## Alternative Pin Configuration

If GPIO 26 or 27 are not available, you can change pins in `config/config.py`:

```python
'FAN_IN1': 16,  # Use GPIO 16 instead
'FAN_IN2': 12,  # Use GPIO 12 instead
```

**Important:** Only use GPIO pins that are **NOT** already in use:
- GPIO 4: DHT22
- GPIO 18, 19, 20: LEDs
- GPIO 21: Fan ENA (don't change)
- GPIO 22: SOS Button
- GPIO 25: Buzzer

Available pins: 5, 6, 12, 13, 16, 23, 24, 26, 27

---

## Next Steps

1. **Verify wiring** using the diagram above
2. **Run the test script** to verify motor works:
   ```bash
   python3 actuators/fan_control.py
   ```
3. **Run GUI simulation**:
   ```bash
   python3 run_gui_simulation.py
   ```
4. **Test fan control** from GUI buttons

If motor still doesn't work after following this guide, check:
- Motor is functional (test with direct battery)
- L298 module has power LED lit
- All connections are secure
- No short circuits

