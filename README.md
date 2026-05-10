# Elderly Home Automation System

A comprehensive home automation system designed specifically for elderly users, featuring environmental monitoring, appliance control, and mobile app integration.

## System Architecture

### Hardware
- **Core**: Raspberry Pi 4 Model B (8GB RAM)
- **Display**: 7-inch Raspberry Pi Touch Display 2
- **Sensors**: DHT22 (temperature/humidity)
- **Actuators**: LEDs with PWM control, DC motor for fan
- **Communication**: Wi-Fi/Bluetooth for mobile app connectivity

### Software Stack
- **Backend**: Python (Raspberry Pi)
- **Mobile App**: React Native
- **Database**: SQLite
- **Communication**: MQTT protocol
- **Weather API**: Hong Kong Observatory
- **Security**: HTTPS, local encryption

## Features

### Environmental Monitoring
- Real-time temperature and humidity monitoring
- 5-second polling interval
- Data logging and trend analysis

### Appliance Control
- Smart lighting with brightness control (PWM)
- Fan speed control (DC motor)
- Automatic scheduling and timers

### Mobile Integration
- React Native app with Material Design
- Voice commands via Google Speech API
- Real-time data synchronization via MQTT

### Safety Features
- SOS button with SMS/email alerts (Twilio)
- Weather-based reminders
- Emergency notifications

### User Interface
- Touch-friendly terminal GUI (Tkinter)
- Large buttons for accessibility
- Voice synthesis and recognition
- Calendar integration with notifications

## Project Structure

```
elderly-home-automation/
├── raspberry_pi/          # Backend Python code
│   ├── sensors/           # Sensor monitoring modules
│   ├── actuators/         # Appliance control modules
│   ├── gui/              # Terminal GUI components
│   ├── database/         # Database management
│   ├── mqtt/             # MQTT communication
│   └── utils/            # Utility functions
├── mobile_app/           # React Native mobile application
├── config/               # Configuration files
├── docs/                 # Documentation
└── tests/               # Test files
```

## Installation

### Raspberry Pi Setup
1. Install required Python packages
2. Configure GPIO pins
3. Set up MQTT broker
4. Configure weather API access

### Mobile App Setup
1. Install React Native dependencies
2. Configure MQTT client
3. Set up voice recognition
4. Configure push notifications

## Usage

1. Start the Raspberry Pi backend service
2. Launch the mobile app
3. Configure user preferences
4. Monitor environmental data
5. Control appliances via app or terminal

## Security

- All API calls use HTTPS
- Sensitive data encrypted locally
- Secure MQTT communication
- User authentication and authorization

## License

MIT License - See LICENSE file for details

