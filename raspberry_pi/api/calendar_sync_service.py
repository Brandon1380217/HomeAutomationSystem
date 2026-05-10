"""
Calendar Sync Service for React Native Integration
Handles bidirectional sync between Pi and mobile app via MQTT or HTTP
"""

import json
import logging
import threading
from datetime import datetime
from typing import Dict, List, Optional
from utils.calendar_service import CalendarService
from api.calendar_api import CalendarAPI
from mqtt.mqtt_client import MQTTClients
from config.config import MQTT_CONFIG

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CalendarSyncService:
    """Service for syncing calendar events with React Native app"""
    
    def __init__(self, calendar_service: CalendarService, mqtt_client: MQTTClients = None):
        """
        Initialize sync service
        
        Args:
            calendar_service: CalendarService instance
            mqtt_client: MQTT client instance (optional)
        """
        self.calendar_service = calendar_service
        self.calendar_api = CalendarAPI(calendar_service)
        self.mqtt_client = mqtt_client
        
        # Sync topics
        self.sync_topics = {
            'events_to_app': 'home/calendar/events/sync',
            'events_from_app': 'home/calendar/events/sync/from_app',
            'event_create': 'home/calendar/events/create',
            'event_update': 'home/calendar/events/update',
            'event_delete': 'home/calendar/events/delete',
            'sync_request': 'home/calendar/sync/request'
        }
        
        self.syncing = False
        logger.info("CalendarSyncService initialized")
    
    def setup_mqtt_sync(self):
        """Setup MQTT message handlers for sync"""
        if not self.mqtt_client:
            logger.warning("MQTT client not available for sync")
            return
        
        # Subscribe to sync topics
        for topic in self.sync_topics.values():
            self.mqtt_client.client.subscribe(topic)
            logger.info(f"Subscribed to sync topic: {topic}")
        
        # Override message callback to handle calendar sync
        original_callback = self.mqtt_client.message_callback
        
        def sync_message_handler(topic, data):
            """Handle calendar sync messages"""
            try:
                if 'calendar' in topic:
                    self._handle_sync_message(topic, data)
                elif original_callback:
                    original_callback(topic, data)
            except Exception as e:
                logger.error(f"Error handling sync message: {e}")
        
        self.mqtt_client.message_callback = sync_message_handler
    
    def _handle_sync_message(self, topic: str, data: Dict):
        """Handle incoming sync messages"""
        try:
            if topic == self.sync_topics['events_from_app']:
                # Events synced from app
                events = data.get('events', [])
                result = self.calendar_api.sync_events_from_app(events)
                logger.info(f"Synced {result.get('created', 0)} new, {result.get('updated', 0)} updated events from app")
                
                # Send confirmation
                self.mqtt_client.publish(
                    self.sync_topics['events_to_app'],
                    {'status': 'synced', 'result': result}
                )
            
            elif topic == self.sync_topics['sync_request']:
                # App requesting sync
                user_id = data.get('user_id', 'default_user')
                since = data.get('since')
                
                since_dt = None
                if since:
                    since_dt = datetime.fromisoformat(since)
                
                events = self.calendar_api.sync_events_to_app(user_id=user_id, since=since_dt)
                
                # Send events to app
                self.mqtt_client.publish(
                    self.sync_topics['events_to_app'],
                    {'events': events, 'timestamp': datetime.now().isoformat()}
                )
                logger.info(f"Sent {len(events)} events to app")
            
            elif topic == self.sync_topics['event_create']:
                # Create event from app
                event_id = self.calendar_service.create_event(**data)
                if event_id:
                    event = self.calendar_api.get_event(event_id)
                    self.mqtt_client.publish(
                        self.sync_topics['events_to_app'],
                        {'action': 'created', 'event': event}
                    )
            
            elif topic == self.sync_topics['event_update']:
                # Update event from app
                event_id = data.get('id')
                update_data = {k: v for k, v in data.items() if k != 'id'}
                success = self.calendar_service.update_event(event_id, **update_data)
                self.mqtt_client.publish(
                    self.sync_topics['events_to_app'],
                    {'action': 'updated', 'id': event_id, 'success': success}
                )
            
            elif topic == self.sync_topics['event_delete']:
                # Delete event from app
                event_id = data.get('id')
                success = self.calendar_service.delete_event(event_id)
                self.mqtt_client.publish(
                    self.sync_topics['events_to_app'],
                    {'action': 'deleted', 'id': event_id, 'success': success}
                )
                
        except Exception as e:
            logger.error(f"Error handling sync message: {e}", exc_info=True)
    
    def sync_to_app(self, user_id: str = None):
        """Manually trigger sync to app"""
        try:
            events = self.calendar_api.sync_events_to_app(user_id=user_id)
            
            if self.mqtt_client:
                self.mqtt_client.publish(
                    self.sync_topics['events_to_app'],
                    {'events': events, 'timestamp': datetime.now().isoformat()}
                )
                logger.info(f"Synced {len(events)} events to app")
            
            return events
            
        except Exception as e:
            logger.error(f"Error syncing to app: {e}")
            return []
    
    def get_sync_status(self) -> Dict:
        """Get sync status information"""
        return {
            'mqtt_connected': self.mqtt_client.is_connected() if self.mqtt_client else False,
            'topics': self.sync_topics,
            'syncing': self.syncing
        }

