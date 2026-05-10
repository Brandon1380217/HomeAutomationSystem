"""
Calendar API Endpoints for React Native Sync
Provides REST-like API for calendar event synchronization
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from utils.calendar_service import CalendarService
from database.database_manager import DatabaseManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CalendarAPI:
    """API handler for calendar events sync with React Native app"""
    
    def __init__(self, calendar_service: CalendarService = None):
        """
        Initialize calendar API
        
        Args:
            calendar_service: CalendarService instance
        """
        self.calendar_service = calendar_service or CalendarService()
        logger.info("CalendarAPI initialized")
    
    def sync_events_from_app(self, events_data: List[Dict], user_id: str = None) -> Dict:
        """
        Sync events from React Native app to Pi
        
        Args:
            events_data: List of event dictionaries from app
            user_id: User ID (uses service default if None)
            
        Returns:
            Dict: Sync result with created/updated counts
        """
        try:
            if user_id:
                self.calendar_service.user_id = user_id
            
            created = 0
            updated = 0
            errors = []
            
            for event_data in events_data:
                try:
                    sync_id = event_data.get('sync_id')
                    if not sync_id:
                        sync_id = event_data.get('id')  # Use app's ID as sync_id
                    
                    # Check if event exists by sync_id
                    existing = self._find_event_by_sync_id(sync_id)
                    
                    if existing:
                        # Update existing event
                        event_id = existing['id']
                        update_data = self._parse_event_from_app(event_data)
                        if self.calendar_service.update_event(event_id, **update_data):
                            updated += 1
                    else:
                        # Create new event
                        event_data_parsed = self._parse_event_from_app(event_data)
                        event_id = self.calendar_service.create_event(
                            sync_id=sync_id,
                            **event_data_parsed
                        )
                        if event_id:
                            created += 1
                        else:
                            errors.append(f"Failed to create: {event_data.get('title', 'Unknown')}")
                            
                except Exception as e:
                    logger.error(f"Error syncing event: {e}")
                    errors.append(str(e))
            
            return {
                'success': True,
                'created': created,
                'updated': updated,
                'errors': errors,
                'total': len(events_data)
            }
            
        except Exception as e:
            logger.error(f"Error in sync_events_from_app: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }
    
    def sync_events_to_app(self, user_id: str = None, since: datetime = None) -> List[Dict]:
        """
        Get events to sync to React Native app
        
        Args:
            user_id: User ID
            since: Only return events modified since this time
            
        Returns:
            List[Dict]: Events formatted for app
        """
        try:
            if user_id:
                self.calendar_service.user_id = user_id
            
            # Get all upcoming events or events since last sync
            if since:
                events = self.calendar_service.get_events_by_date_range(
                    since, datetime.now() + timedelta(days=365)
                )
            else:
                events = self.calendar_service.get_upcoming_events(hours_ahead=8760)  # 1 year
            
            # Format for app
            app_events = []
            for event in events:
                app_event = self._format_event_for_app(event)
                app_events.append(app_event)
            
            return app_events
            
        except Exception as e:
            logger.error(f"Error in sync_events_to_app: {e}", exc_info=True)
            return []
    
    def _find_event_by_sync_id(self, sync_id: str) -> Optional[Dict]:
        """Find event by sync_id"""
        try:
            query = 'SELECT * FROM calendar_events WHERE sync_id = ? AND user_id = ?'
            results = self.calendar_service.db.execute_query(
                query, (sync_id, self.calendar_service.user_id)
            )
            return results[0] if results else None
        except Exception as e:
            logger.error(f"Error finding event by sync_id: {e}")
            return None
    
    def _parse_event_from_app(self, event_data: Dict) -> Dict:
        """Parse event data from app format to service format"""
        try:
            parsed = {}
            
            # Required fields
            if 'title' in event_data:
                parsed['title'] = event_data['title']
            
            if 'start_time' in event_data:
                if isinstance(event_data['start_time'], str):
                    parsed['start_time'] = datetime.fromisoformat(event_data['start_time'])
                else:
                    parsed['start_time'] = event_data['start_time']
            
            # Optional fields
            if 'description' in event_data:
                parsed['description'] = event_data['description']
            
            if 'location' in event_data:
                parsed['location'] = event_data['location']
            
            if 'end_time' in event_data:
                if isinstance(event_data['end_time'], str):
                    parsed['end_time'] = datetime.fromisoformat(event_data['end_time'])
                else:
                    parsed['end_time'] = event_data['end_time']
            
            if 'all_day' in event_data:
                parsed['all_day'] = bool(event_data['all_day'])
            
            if 'category' in event_data:
                parsed['category'] = event_data['category']
            
            if 'color' in event_data:
                parsed['color'] = event_data['color']
            
            if 'reminder_minutes' in event_data:
                parsed['reminder_minutes'] = int(event_data['reminder_minutes'])
            
            if 'is_recurring' in event_data:
                parsed['is_recurring'] = bool(event_data['is_recurring'])
            
            if 'recurrence_pattern' in event_data:
                parsed['recurrence_pattern'] = event_data['recurrence_pattern']
            
            if 'recurrence_end_date' in event_data and event_data['recurrence_end_date']:
                if isinstance(event_data['recurrence_end_date'], str):
                    parsed['recurrence_end_date'] = datetime.fromisoformat(event_data['recurrence_end_date'])
                else:
                    parsed['recurrence_end_date'] = event_data['recurrence_end_date']
            
            return parsed
            
        except Exception as e:
            logger.error(f"Error parsing event from app: {e}", exc_info=True)
            raise
    
    def _format_event_for_app(self, event: Dict) -> Dict:
        """Format event for React Native app"""
        try:
            app_event = {
                'id': event.get('id'),
                'sync_id': event.get('sync_id') or f"pi_{event.get('id')}",
                'title': event.get('title'),
                'description': event.get('description'),
                'location': event.get('location'),
                'start_time': event.get('start_time'),
                'end_time': event.get('end_time'),
                'all_day': event.get('all_day', False),
                'category': event.get('category', 'general'),
                'color': event.get('color'),
                'reminder_minutes': event.get('reminder_minutes', 15),
                'is_recurring': event.get('is_recurring', False),
                'recurrence_pattern': event.get('recurrence_pattern'),
                'recurrence_end_date': event.get('recurrence_end_date'),
                'created_at': event.get('created_at'),
                'updated_at': event.get('updated_at')
            }
            
            return app_event
            
        except Exception as e:
            logger.error(f"Error formatting event for app: {e}")
            return event
    
    def get_event(self, event_id: int) -> Optional[Dict]:
        """Get single event by ID"""
        event = self.calendar_service.get_event(event_id)
        if event:
            return self._format_event_for_app(event)
        return None
    
    def delete_event(self, event_id: int) -> bool:
        """Delete event"""
        return self.calendar_service.delete_event(event_id)
    
    def search_events(self, keyword: str = None, category: str = None,
                     start_date: str = None, end_date: str = None) -> List[Dict]:
        """Search events"""
        try:
            start_dt = datetime.fromisoformat(start_date) if start_date else None
            end_dt = datetime.fromisoformat(end_date) if end_date else None
            
            events = self.calendar_service.search_events(
                keyword=keyword,
                category=category,
                start_date=start_dt,
                end_date=end_dt
            )
            
            return [self._format_event_for_app(e) for e in events]
            
        except Exception as e:
            logger.error(f"Error searching events: {e}")
            return []

