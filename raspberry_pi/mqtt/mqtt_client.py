"""
MQTT Client for Home Automation System
Handles real-time communication between Raspberry Pi and mobile app
"""

import paho.mqtt.client as mqtt
import json
import logging
import threading
import time
from typing import Dict, Optional, Callable, Any
from config.config import MQTT_CONFIG

class MQTTClients:
    def __init__(self, message_callback: Optional[Callable] = None):
        """
        Initialize MQTT client
        
        Args:
            message_callback: Function to call when messages are received
        """
        self.message_callback = message_callback
        self.client = None
        self.connected = False
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = 5
        
        # Configure logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize MQTT client
        self._setup_client()
    
    def _setup_client(self):
        """Setup MQTT client with callbacks"""
        try:
            self.client = mqtt.Client(client_id=MQTT_CONFIG['CLIENT_ID'])
            
            # Set callbacks
            self.client.on_connect = self._on_connect
            self.client.on_disconnect = self._on_disconnect
            self.client.on_message = self._on_message
            self.client.on_publish = self._on_publish
            self.client.on_subscribe = self._on_subscribe
            
            # Set username and password if provided
            if MQTT_CONFIG['USERNAME'] and MQTT_CONFIG['PASSWORD']:
                self.client.username_pw_set(
                    MQTT_CONFIG['USERNAME'], 
                    MQTT_CONFIG['PASSWORD']
                )
            
            self.logger.info("MQTT client setup completed")
            
        except Exception as e:
            self.logger.error(f"Error setting up MQTT client: {e}")
            raise
    
    def connect(self) -> bool:
        """
        Connect to MQTT broker
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            self.client.connect(
                MQTT_CONFIG['BROKER_HOST'], 
                MQTT_CONFIG['BROKER_PORT'], 
                60
            )
            self.client.loop_start()
            self.logger.info(f"Connecting to MQTT broker at {MQTT_CONFIG['BROKER_HOST']}:{MQTT_CONFIG['BROKER_PORT']}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error connecting to MQTT broker: {e}")
            return False
    
    def disconnect(self):
        """Disconnect from MQTT broker"""
        try:
            self.client.loop_stop()
            self.client.disconnect()
            self.connected = False
            self.logger.info("Disconnected from MQTT broker")
        except Exception as e:
            self.logger.error(f"Error disconnecting from MQTT broker: {e}")
    
    def _on_connect(self, client, userdata, flags, rc):
        """Callback for when client connects to broker"""
        if rc == 0:
            self.connected = True
            self.reconnect_attempts = 0
            self.logger.info("Connected to MQTT broker")
            
            # Subscribe to all topics
            self._subscribe_to_topics()
        else:
            self.logger.error(f"Failed to connect to MQTT broker. Return code: {rc}")
    
    def _on_disconnect(self, client, userdata, rc):
        """Callback for when client disconnects from broker"""
        self.connected = False
        self.logger.warning(f"Disconnected from MQTT broker. Return code: {rc}")
        
        # Attempt to reconnect
        if self.reconnect_attempts < self.max_reconnect_attempts:
            self.reconnect_attempts += 1
            self.logger.info(f"Attempting to reconnect ({self.reconnect_attempts}/{self.max_reconnect_attempts})")
            time.sleep(5)
            self.connect()
    
    def _on_message(self, client, userdata, msg):
        """Callback for when a message is received"""
        try:
            topic = msg.topic
            payload = msg.payload.decode('utf-8')
            
            self.logger.info(f"Received message on topic '{topic}': {payload}")
            
            # Parse JSON payload if possible
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                data = payload
            
            # Call message callback if provided
            if self.message_callback:
                self.message_callback(topic, data)
                
        except Exception as e:
            self.logger.error(f"Error processing received message: {e}")
    
    def _on_publish(self, client, userdata, mid):
        """Callback for when a message is published"""
        self.logger.debug(f"Message published with mid: {mid}")
    
    def _on_subscribe(self, client, userdata, mid, granted_qos):
        """Callback for when a subscription is successful"""
        self.logger.info(f"Successfully subscribed to topic with mid: {mid}")
    
    def _subscribe_to_topics(self):
        """Subscribe to all configured topics"""
        for topic_name, topic in MQTT_CONFIG['TOPICS'].items():
            try:
                self.client.subscribe(topic)
                self.logger.info(f"Subscribed to topic: {topic}")
            except Exception as e:
                self.logger.error(f"Error subscribing to topic {topic}: {e}")
    
    def publish(self, topic: str, data: Any, qos: int = 0, retain: bool = False) -> bool:
        """
        Publish data to a topic
        
        Args:
            topic: MQTT topic
            data: Data to publish
            qos: Quality of Service level
            retain: Whether to retain the message
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Convert data to JSON if it's a dictionary
            if isinstance(data, dict):
                payload = json.dumps(data)
            else:
                payload = str(data)
            
            result = self.client.publish(topic, payload, qos=qos, retain=retain)
            
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                self.logger.info(f"Published to topic '{topic}': {payload}")
                return True
            else:
                self.logger.error(f"Failed to publish to topic '{topic}'. Return code: {result.rc}")
                return False
                
        except Exception as e:
            self.logger.error(f"Error publishing to topic '{topic}': {e}")
            return False
    
    def publish_sensor_data(self, sensor_type: str, data: Dict) -> bool:
        """
        Publish sensor data to appropriate topic
        
        Args:
            sensor_type: Type of sensor (temperature, humidity)
            data: Sensor data
            
        Returns:
            bool: True if successful, False otherwise
        """
        topic = MQTT_CONFIG['TOPICS'].get(sensor_type.upper())
        if topic:
            return self.publish(topic, data)
        else:
            self.logger.error(f"No topic configured for sensor type: {sensor_type}")
            return False
    
    def publish_actuator_command(self, actuator_type: str, command: Dict) -> bool:
        """
        Publish actuator command to appropriate topic
        
        Args:
            actuator_type: Type of actuator (lighting, fan)
            command: Actuator command
            
        Returns:
            bool: True if successful, False otherwise
        """
        topic = MQTT_CONFIG['TOPICS'].get(actuator_type.upper())
        if topic:
            return self.publish(topic, command)
        else:
            self.logger.error(f"No topic configured for actuator type: {actuator_type}")
            return False
    
    def publish_emergency_alert(self, alert_data: Dict) -> bool:
        """
        Publish emergency alert
        
        Args:
            alert_data: Emergency alert data
            
        Returns:
            bool: True if successful, False otherwise
        """
        topic = MQTT_CONFIG['TOPICS']['EMERGENCY']
        return self.publish(topic, alert_data, qos=2)  # High QoS for emergency messages
    
    def is_connected(self) -> bool:
        """
        Check if client is connected to broker
        
        Returns:
            bool: True if connected, False otherwise
        """
        return self.connected

# Example usage
if __name__ == "__main__":
    def message_handler(topic, data):
        print(f"Received on {topic}: {data}")
    
    mqtt_client = MQTTClients(message_callback=message_handler)
    
    if mqtt_client.connect():
        try:
            # Publish some test data
            mqtt_client.publish_sensor_data('temperature', {'value': 25.5, 'unit': 'C'})
            mqtt_client.publish_actuator_command('lighting', {'action': 'turn_on', 'brightness': 75})
            
            # Keep running
            while True:
                time.sleep(1)
                
        except KeyboardInterrupt:
            print("Stopping MQTT client")
        finally:
            mqtt_client.disconnect()
    else:
        print("Failed to connect to MQTT broker")

