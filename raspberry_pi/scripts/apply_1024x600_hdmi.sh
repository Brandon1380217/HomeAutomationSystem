#!/bin/bash
# Apply 1024x600 HDMI settings to /boot/firmware/config.txt on Raspberry Pi
# Run on the Pi: sudo bash apply_1024x600_hdmi.sh
# Or copy to Pi and run: chmod +x apply_1024x600_hdmi.sh && sudo ./apply_1024x600_hdmi.sh

set -e
CONFIG="/boot/firmware/config.txt"
BACKUP="/boot/firmware/config.txt.bak.$(date +%Y%m%d_%H%M%S)"

if [ ! -f "$CONFIG" ]; then
  echo "Error: $CONFIG not found. Are you on a Raspberry Pi?"
  exit 1
fi

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run with sudo."
  exit 1
fi

# Backup
cp "$CONFIG" "$BACKUP"
echo "Backup saved to $BACKUP"

# Check if our block is already present
if grep -q "hdmi_cvt=1024 600 60" "$CONFIG"; then
  echo "1024x600 HDMI block already present in config. No changes made."
  exit 0
fi

# Append the block (with a header comment)
cat >> "$CONFIG" << 'EOF'

# --- 1024x600 custom HDMI (added by apply_1024x600_hdmi.sh) ---
# Force HDMI output group to DMT (Display Monitor Timings)
hdmi_group=2
# Force specific mode
hdmi_mode=87
# Define the custom resolution (1024 width, 600 height, 60Hz freq, aspect ratio 6, 0, 0, 0)
hdmi_cvt=1024 600 60 6 0 0 0
# Force HDMI even if no monitor is detected (good for headless setups)
hdmi_force_hotplug=1
# Boost signal strength (optional, helps if screen flickers)
config_hdmi_boost=4
# --- end 1024x600 HDMI ---
EOF

echo "1024x600 HDMI settings added to $CONFIG"
echo "Reboot to apply: sudo reboot"
