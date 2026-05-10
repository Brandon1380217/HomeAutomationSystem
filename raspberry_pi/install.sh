#!/bin/bash

# Installation script for Elderly Home Automation System
# Run this script on your Raspberry Pi

echo "=========================================="
echo "Elderly Home Automation System Installer"
echo "=========================================="

# Update system packages
echo "Updating system packages..."
sudo apt update
sudo apt upgrade -y

# Install Python dependencies
echo "Installing Python dependencies..."
sudo apt install -y python3-pip python3-venv python3-dev

# Install system dependencies
echo "Installing system dependencies..."
sudo apt install -y git build-essential cmake pkg-config
sudo apt install -y libjpeg-dev libtiff5-dev libjasper-dev libpng12-dev
sudo apt install -y libavcodec-dev libavformat-dev libswscale-dev libv4l-dev
sudo apt install -y libxvidcore-dev libx264-dev
sudo apt install -y libgtk2.0-dev libgtk-3-dev
sudo apt install -y libatlas-base-dev gfortran

# Install MQTT broker (Mosquitto)
echo "Installing MQTT broker..."
sudo apt install -y mosquitto mosquitto-clients
sudo systemctl enable mosquitto
sudo systemctl start mosquitto

# Install audio dependencies for voice features
echo "Installing audio dependencies..."
sudo apt install -y portaudio19-dev python3-pyaudio
sudo apt install -y espeak espeak-data libespeak1 libespeak-dev

# Create virtual environment
echo "Creating Python virtual environment..."
python3 -m venv venv
source venv/bin/activate

# Install Python packages
echo "Installing Python packages..."
pip install --upgrade pip
pip install -r requirements.txt

# Install additional packages for Raspberry Pi
echo "Installing Raspberry Pi specific packages..."
pip install RPi.GPIO
pip install adafruit-circuitpython-dht

# Set up GPIO permissions
echo "Setting up GPIO permissions..."
sudo usermod -a -G gpio $USER
sudo usermod -a -G i2c $USER
sudo usermod -a -G spi $USER

# Create systemd service file
echo "Creating systemd service..."
sudo tee /etc/systemd/system/home-automation.service > /dev/null <<EOF
[Unit]
Description=Elderly Home Automation System
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$(pwd)
Environment=PATH=$(pwd)/venv/bin
ExecStart=$(pwd)/venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# Enable service
sudo systemctl daemon-reload
sudo systemctl enable home-automation.service

# Create configuration file
echo "Creating configuration file..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "Please edit .env file with your configuration"
fi

# Set up log directory
echo "Setting up log directory..."
mkdir -p logs
chmod 755 logs

# Set up database directory
echo "Setting up database directory..."
mkdir -p data
chmod 755 data

# Make scripts executable
echo "Making scripts executable..."
chmod +x test_system.py

echo "=========================================="
echo "Installation completed!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "1. Edit .env file with your configuration"
echo "2. Connect your hardware (DHT22, LEDs, fan, etc.)"
echo "3. Run: python test_system.py (to test without hardware)"
echo "4. Run: python main.py (to start the system)"
echo "5. Run: sudo systemctl start home-automation (to start as service)"
echo ""
echo "Hardware connections:"
echo "- DHT22 data pin: GPIO 4"
echo "- Red LED: GPIO 18"
echo "- Green LED: GPIO 19"
echo "- Blue LED: GPIO 20"
echo "- Fan motor: GPIO 21"
echo "- SOS button: GPIO 22"
echo "- Buzzer: GPIO 23"
echo ""
echo "For the 7-inch touch display, enable it in raspi-config:"
echo "sudo raspi-config -> Advanced Options -> Enable/Disable Wayland"
echo ""
echo "Installation complete!"

