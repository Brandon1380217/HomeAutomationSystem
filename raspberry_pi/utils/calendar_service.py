"""
Calendar Service for Elderly Home Automation System
Comprehensive calendar and event management with CRUD operations,
recurring events, search/filtering, and notification support
"""

import logging
import json
from datetime import datetime, timedelta, date
from typing import Dict, List, Optional, Tuple
from database.database_manager import DatabaseManager

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Elderly-friendly event categories
EVENT_CATEGORIES = {
    'medical': {
        'name': 'Medical Appointment',
        'color': '#E53935',  # Red
        'icon': '🏥',
        'quick_add': True
    },
    'medication': {
        'name': 'Medication Reminder',
        'color': '#FB8C00',  # Orange
        'icon': '💊',
        'quick_add': True
    },
    'family': {
        'name': 'Family Event',
        'color': '#43A047',  # Green
        'icon': '👨‍👩‍👧‍👦',
        'quick_add': True
    },
    'meal': {
        'name': 'Meal Time',
        'color': '#FDD835',  # Yellow
        'icon': '🍽️',
        'quick_add': True
    },
    'exercise': {
        'name': 'Exercise',
        'color': '#1E88E5',  # Blue
        'icon': '🏃',
        'quick_add': True
    },
    'maintenance': {
        'name': 'Maintenance Reminder',
        'color': '#8E24AA',  # Purple
        'icon': '🔧',
        'quick_add': True
    },
    'appointment': {
        'name': 'Appointment',
        'color': '#00ACC1',  # Cyan
        'icon': '📅',
        'quick_add': True
    },
    'reminder': {
        'name': 'General Reminder',
        'color': '#757575',  # Grey
        'icon': '⏰',
        'quick_add': True
    },
    'general': {
        'name': 'General',
        'color': '#4285F4',  # Default blue
        'icon': '📌',
        'quick_add': False
    }
}

# Recurrence patterns
RECURRENCE_PATTERNS = {
    'daily': {'days': 1},
    'weekly': {'days': 7},
    'monthly': {'months': 1},
    'yearly': {'years': 1},
    'weekdays': {'weekdays_only': True},
    'weekends': {'weekends_only': True}
}

class CalendarService:
    """Comprehensive calendar and event management service"""
    
    def __init__(self, db: DatabaseManager = None, user_id: str = 'default_user'):
        """
        Initialize calendar service
        
        Args:
            db: DatabaseManager instance (creates new if None)
            user_id: Default user ID for events
        """
        self.db = db or DatabaseManager()
        self.user_id = user_id
        logger.info(f"CalendarService initialized for user: {user_id}")
    
    # ==================== CRUD Operations ====================
    
    def create_event(self, title: str, start_time: datetime, 
                    description: str = None, location: str = None,
                    end_time: datetime = None, all_day: bool = False,
                    category: str = 'general', reminder_minutes: int = 15,
                    is_recurring: bool = False, recurrence_pattern: str = None,
                    recurrence_end_date: datetime = None, color: str = None,
                    sync_id: str = None) -> Optional[int]:
        """
        Create a new calendar event
        
        Args:
            title: Event title
            start_time: Event start time
            description: Event description
            location: Event location
            end_time: Event end time (optional)
            all_day: Whether event is all-day
            category: Event category (from EVENT_CATEGORIES)
            reminder_minutes: Minutes before event to remind
            is_recurring: Whether event repeats
            recurrence_pattern: Recurrence pattern ('daily', 'weekly', etc.)
            recurrence_end_date: When recurring events should stop
            color: Event color (hex code)
            sync_id: Sync ID for React Native app
            
        Returns:
            int: Event ID if successful, None otherwise
        """
        try:
            # Validate category
            if category not in EVENT_CATEGORIES:
                category = 'general'
                logger.warning(f"Invalid category, using 'general'")
            
            # Get color from category if not provided
            if not color:
                color = EVENT_CATEGORIES[category]['color']
            
            # Set default end_time for all-day events
            if all_day and not end_time:
                end_time = start_time.replace(hour=23, minute=59, second=59)
            
            # Build recurrence pattern JSON
            recurrence_json = None
            if is_recurring and recurrence_pattern:
                recurrence_json = json.dumps({
                    'pattern': recurrence_pattern,
                    'end_date': recurrence_end_date.isoformat() if recurrence_end_date else None
                })
            
            query = '''
                INSERT INTO calendar_events 
                (user_id, title, description, location, start_time, end_time, 
                 all_day, event_type, category, color, reminder_minutes, 
                 is_recurring, recurrence_pattern, recurrence_end_date, sync_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            '''
            
            # Use event_type for backward compatibility
            event_type = category
            
            params = (
                self.user_id, title, description, location,
                start_time.isoformat(),
                end_time.isoformat() if end_time else None,
                all_day, event_type, category, color, reminder_minutes,
                is_recurring, recurrence_json,
                recurrence_end_date.isoformat() if recurrence_end_date else None,
                sync_id
            )
            
            # Execute insert and get ID in same connection
            # Need to use the db's lock and connection management
            try:
                with self.db.lock:
                    conn = self.db.get_connection()
                    cursor = conn.cursor()
                    cursor.execute(query, params)
                    event_id = cursor.lastrowid
                    conn.commit()
                    conn.close()
                    
                    if event_id and event_id > 0:
                        logger.info(f"Event created: ID={event_id}, Title={title}")
                        return event_id
                    else:
                        logger.error(f"Failed to create event: lastrowid={event_id}")
                        return None
                    
            except Exception as e:
                logger.error(f"Error executing insert: {e}", exc_info=True)
                return None
            
        except Exception as e:
            logger.error(f"Error creating event: {e}", exc_info=True)
            return None
    
    def get_event(self, event_id: int) -> Optional[Dict]:
        """
        Get a single event by ID
        
        Args:
            event_id: Event ID
            
        Returns:
            Dict: Event data or None if not found
        """
        try:
            query = 'SELECT * FROM calendar_events WHERE id = ? AND user_id = ?'
            results = self.db.execute_query(query, (event_id, self.user_id))
            
            if results:
                return self._format_event(results[0])
            return None
            
        except Exception as e:
            logger.error(f"Error getting event: {e}")
            return None
    
    def update_event(self, event_id: int, **kwargs) -> bool:
        """
        Update an existing event
        
        Args:
            event_id: Event ID
            **kwargs: Fields to update (title, description, start_time, etc.)
            
        Returns:
            bool: True if successful
        """
        try:
            # Build update query dynamically
            updates = []
            params = []
            
            allowed_fields = [
                'title', 'description', 'location', 'start_time', 'end_time',
                'all_day', 'category', 'color', 'reminder_minutes',
                'is_recurring', 'recurrence_pattern', 'recurrence_end_date', 'sync_id'
            ]
            
            for field, value in kwargs.items():
                if field in allowed_fields:
                    if field in ['start_time', 'end_time', 'recurrence_end_date'] and value:
                        if isinstance(value, datetime):
                            value = value.isoformat()
                    elif field == 'recurrence_pattern' and value:
                        if isinstance(value, dict):
                            value = json.dumps(value)
                    
                    updates.append(f"{field} = ?")
                    params.append(value)
            
            if not updates:
                return False
            
            # Add updated_at timestamp
            updates.append("updated_at = CURRENT_TIMESTAMP")
            params.extend([event_id, self.user_id])
            
            query = f"UPDATE calendar_events SET {', '.join(updates)} WHERE id = ? AND user_id = ?"
            
            return self.db.execute_update(query, tuple(params))
            
        except Exception as e:
            logger.error(f"Error updating event: {e}", exc_info=True)
            return False
    
    def delete_event(self, event_id: int) -> bool:
        """
        Delete an event
        
        Args:
            event_id: Event ID
            
        Returns:
            bool: True if successful
        """
        try:
            query = 'DELETE FROM calendar_events WHERE id = ? AND user_id = ?'
            return self.db.execute_update(query, (event_id, self.user_id))
            
        except Exception as e:
            logger.error(f"Error deleting event: {e}")
            return False
    
    # ==================== Query and Search ====================
    
    def get_events_by_date_range(self, start_date: datetime, end_date: datetime,
                                 category: str = None) -> List[Dict]:
        """
        Get events within a date range
        
        Args:
            start_date: Start of date range
            end_date: End of date range
            category: Optional category filter
            
        Returns:
            List[Dict]: List of events
        """
        try:
            query = '''
                SELECT * FROM calendar_events
                WHERE user_id = ? AND start_time >= ? AND start_time <= ?
            '''
            params = [self.user_id, start_date.isoformat(), end_date.isoformat()]
            
            if category:
                query += ' AND category = ?'
                params.append(category)
            
            query += ' ORDER BY start_time ASC'
            
            results = self.db.execute_query(query, tuple(params))
            return [self._format_event(event) for event in results]
            
        except Exception as e:
            logger.error(f"Error getting events by date range: {e}")
            return []
    
    def get_today_events(self) -> List[Dict]:
        """Get all events for today"""
        today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = today_start + timedelta(days=1)
        return self.get_events_by_date_range(today_start, today_end)
    
    def get_upcoming_events(self, hours_ahead: int = 24, limit: int = None) -> List[Dict]:
        """
        Get upcoming events
        
        Args:
            hours_ahead: Hours ahead to look
            limit: Maximum number of events to return
            
        Returns:
            List[Dict]: List of upcoming events
        """
        try:
            now = datetime.now()
            future_time = now + timedelta(hours=hours_ahead)
            
            query = '''
                SELECT * FROM calendar_events
                WHERE user_id = ? AND start_time >= ? AND start_time <= ?
                ORDER BY start_time ASC
            '''
            params = [self.user_id, now.isoformat(), future_time.isoformat()]
            
            if limit:
                query += f' LIMIT {limit}'
            
            results = self.db.execute_query(query, tuple(params))
            return [self._format_event(event) for event in results]
            
        except Exception as e:
            logger.error(f"Error getting upcoming events: {e}")
            return []
    
    def search_events(self, keyword: str = None, category: str = None,
                     start_date: datetime = None, end_date: datetime = None) -> List[Dict]:
        """
        Search events by keyword, category, and/or date range
        
        Args:
            keyword: Search in title, description, location
            category: Filter by category
            start_date: Filter by start date
            end_date: Filter by end date
            
        Returns:
            List[Dict]: List of matching events
        """
        try:
            query = 'SELECT * FROM calendar_events WHERE user_id = ?'
            params = [self.user_id]
            
            conditions = []
            
            if keyword:
                conditions.append('(title LIKE ? OR description LIKE ? OR location LIKE ?)')
                keyword_pattern = f'%{keyword}%'
                params.extend([keyword_pattern, keyword_pattern, keyword_pattern])
            
            if category:
                conditions.append('category = ?')
                params.append(category)
            
            if start_date:
                conditions.append('start_time >= ?')
                params.append(start_date.isoformat())
            
            if end_date:
                conditions.append('start_time <= ?')
                params.append(end_date.isoformat())
            
            if conditions:
                query += ' AND ' + ' AND '.join(conditions)
            
            query += ' ORDER BY start_time ASC'
            
            results = self.db.execute_query(query, tuple(params))
            return [self._format_event(event) for event in results]
            
        except Exception as e:
            logger.error(f"Error searching events: {e}")
            return []
    
    # ==================== Quick Add ====================
    
    def quick_add_event(self, category: str, date: date, time: datetime = None,
                       title: str = None, description: str = None) -> Optional[int]:
        """
        Quick add event using category templates
        
        Args:
            category: Event category (from EVENT_CATEGORIES)
            date: Event date
            time: Event time (optional, defaults to 9:00 AM)
            title: Custom title (optional, uses category default if None)
            description: Custom description (optional)
            
        Returns:
            int: Event ID if successful
        """
        try:
            if category not in EVENT_CATEGORIES:
                logger.error(f"Invalid category for quick add: {category}")
                return None
            
            cat_info = EVENT_CATEGORIES[category]
            
            # Default time if not provided
            if not time:
                start_time = datetime.combine(date, datetime.min.time().replace(hour=9, minute=0))
            else:
                start_time = datetime.combine(date, time.time())
            
            # Default title if not provided
            if not title:
                title = cat_info['name']
            
            # Default description based on category
            if not description:
                descriptions = {
                    'medication': 'Take medication as prescribed',
                    'meal': 'Meal time',
                    'exercise': 'Exercise routine',
                    'medical': 'Medical appointment',
                    'family': 'Family event',
                    'maintenance': 'Home maintenance reminder',
                    'appointment': 'Appointment',
                    'reminder': 'Reminder'
                }
                description = descriptions.get(category, '')
            
            return self.create_event(
                title=title,
                start_time=start_time,
                description=description,
                category=category,
                color=cat_info['color'],
                reminder_minutes=15
            )
            
        except Exception as e:
            logger.error(f"Error in quick add event: {e}", exc_info=True)
            return None
    
    # ==================== Recurring Events ====================
    
    def expand_recurring_events(self, event: Dict, end_date: datetime = None) -> List[Dict]:
        """
        Expand a recurring event into individual occurrences
        
        Args:
            event: Recurring event data
            end_date: End date for expansion (defaults to 1 year ahead)
            
        Returns:
            List[Dict]: List of expanded event occurrences
        """
        try:
            if not event.get('is_recurring') or not event.get('recurrence_pattern'):
                return [event]
            
            occurrences = []
            start_time = datetime.fromisoformat(event['start_time'])
            
            if not end_date:
                end_date = datetime.now() + timedelta(days=365)
            
            recurrence_end = event.get('recurrence_end_date')
            if recurrence_end:
                recurrence_end = datetime.fromisoformat(recurrence_end)
                if recurrence_end < end_date:
                    end_date = recurrence_end
            
            # Parse recurrence pattern
            pattern_str = event['recurrence_pattern']
            if isinstance(pattern_str, str):
                try:
                    pattern_data = json.loads(pattern_str)
                    pattern = pattern_data.get('pattern', 'daily')
                except:
                    pattern = pattern_str
            else:
                pattern = pattern_str
            
            current_time = start_time
            
            while current_time <= end_date:
                occurrence = event.copy()
                occurrence['id'] = None  # New occurrence
                occurrence['start_time'] = current_time.isoformat()
                
                if event.get('end_time'):
                    duration = datetime.fromisoformat(event['end_time']) - start_time
                    occurrence['end_time'] = (current_time + duration).isoformat()
                
                occurrences.append(occurrence)
                
                # Calculate next occurrence
                if pattern == 'daily':
                    current_time += timedelta(days=1)
                elif pattern == 'weekly':
                    current_time += timedelta(weeks=1)
                elif pattern == 'monthly':
                    # Add approximately 1 month
                    if current_time.month == 12:
                        current_time = current_time.replace(year=current_time.year + 1, month=1)
                    else:
                        current_time = current_time.replace(month=current_time.month + 1)
                elif pattern == 'yearly':
                    current_time = current_time.replace(year=current_time.year + 1)
                elif pattern == 'weekdays':
                    current_time += timedelta(days=1)
                    while current_time.weekday() >= 5:  # Skip weekends
                        current_time += timedelta(days=1)
                elif pattern == 'weekends':
                    current_time += timedelta(days=1)
                    while current_time.weekday() < 5:  # Skip weekdays
                        current_time += timedelta(days=1)
                else:
                    break  # Unknown pattern
            
            return occurrences
            
        except Exception as e:
            logger.error(f"Error expanding recurring events: {e}", exc_info=True)
            return [event]
    
    # ==================== Helper Methods ====================
    
    def _format_event(self, event: Dict) -> Dict:
        """Format event data for consistent output"""
        try:
            # Parse recurrence pattern if it's JSON
            if event.get('recurrence_pattern') and isinstance(event['recurrence_pattern'], str):
                try:
                    event['recurrence_pattern'] = json.loads(event['recurrence_pattern'])
                except:
                    pass
            
            # Ensure boolean fields
            event['all_day'] = bool(event.get('all_day', False))
            event['is_recurring'] = bool(event.get('is_recurring', False))
            
            # Add category info
            category = event.get('category', 'general')
            if category in EVENT_CATEGORIES:
                event['category_info'] = EVENT_CATEGORIES[category]
            
            return event
            
        except Exception as e:
            logger.error(f"Error formatting event: {e}")
            return event
    
    def get_categories(self) -> Dict:
        """Get all available event categories"""
        return EVENT_CATEGORIES
    
    def get_quick_add_categories(self) -> Dict:
        """Get categories available for quick add"""
        return {k: v for k, v in EVENT_CATEGORIES.items() if v.get('quick_add', False)}
    
    # ==================== Calendar View Helpers ====================
    
    def get_month_events(self, year: int, month: int) -> Dict[int, List[Dict]]:
        """
        Get all events for a specific month, organized by day
        
        Args:
            year: Year
            month: Month (1-12)
            
        Returns:
            Dict[int, List[Dict]]: Events organized by day of month
        """
        try:
            start_date = datetime(year, month, 1)
            if month == 12:
                end_date = datetime(year + 1, 1, 1)
            else:
                end_date = datetime(year, month + 1, 1)
            
            events = self.get_events_by_date_range(start_date, end_date)
            
            # Organize by day
            month_events = {}
            for event in events:
                event_date = datetime.fromisoformat(event['start_time'])
                day = event_date.day
                
                if day not in month_events:
                    month_events[day] = []
                month_events[day].append(event)
            
            return month_events
            
        except Exception as e:
            logger.error(f"Error getting month events: {e}")
            return {}

