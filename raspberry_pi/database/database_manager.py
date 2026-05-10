"""
Database Manager for Home Automation System
Handles SQLite database operations for user preferences and data storage
"""

import sqlite3
import json
import logging
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from config.config import DATABASE_CONFIG

class DatabaseManager:
    def __init__(self, db_path: str = None):
        """
        Initialize database manager
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path or DATABASE_CONFIG['DB_PATH']
        self.lock = threading.Lock()
        
        # Configure logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize database
        self._init_database()
    
    def _init_database(self):
        """Initialize database tables"""
        try:
            with self.lock:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                
                # Create tables
                self._create_tables(cursor)
                
                conn.commit()
                conn.close()
                
            self.logger.info("Database initialized successfully")
            
        except Exception as e:
            self.logger.error(f"Error initializing database: {e}")
            raise
    
    def _create_tables(self, cursor):
        """Create database tables"""
        # User preferences table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_preferences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                preference_type TEXT NOT NULL,
                preference_key TEXT NOT NULL,
                preference_value TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, preference_type, preference_key)
            )
        ''')
        
        # Sensor data table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sensor_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sensor_type TEXT NOT NULL,
                sensor_id TEXT NOT NULL,
                value REAL NOT NULL,
                unit TEXT NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT
            )
        ''')
        
        # Actuator status table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS actuator_status (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actuator_type TEXT NOT NULL,
                actuator_id TEXT NOT NULL,
                status TEXT NOT NULL,
                value REAL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT
            )
        ''')
        
        # Calendar events table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS calendar_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                location TEXT,
                start_time TIMESTAMP NOT NULL,
                end_time TIMESTAMP,
                all_day BOOLEAN DEFAULT FALSE,
                event_type TEXT NOT NULL,
                category TEXT DEFAULT 'general',
                color TEXT DEFAULT '#4285F4',
                reminder_minutes INTEGER DEFAULT 15,
                is_recurring BOOLEAN DEFAULT FALSE,
                recurrence_pattern TEXT,
                recurrence_end_date TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                synced_at TIMESTAMP,
                sync_id TEXT
            )
        ''')
        
        # Create index for faster queries (basic indexes that always exist)
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_calendar_events_user_start ON calendar_events(user_id, start_time)')
        
        # Create indexes for new columns only if they exist (for backward compatibility)
        try:
            cursor.execute("PRAGMA table_info(calendar_events)")
            columns = [row[1] for row in cursor.fetchall()]
            if 'category' in columns:
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_calendar_events_category ON calendar_events(category)')
            if 'sync_id' in columns:
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_calendar_events_sync ON calendar_events(sync_id)')
        except Exception:
            # Ignore errors - indexes will be created by migration script
            pass
        
        # Emergency contacts table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS emergency_contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                phone_number TEXT NOT NULL,
                email TEXT,
                relationship TEXT,
                is_primary BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Emergency events log: one row per SOS press / alert dispatch.
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS emergency_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                triggered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                reason TEXT,
                contacts_notified INTEGER DEFAULT 0,
                contacts_failed INTEGER DEFAULT 0,
                status TEXT
            )
        ''')
        
        # Notifications table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                notification_type TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                is_read BOOLEAN DEFAULT FALSE,
                priority TEXT DEFAULT 'normal',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT
            )
        ''')
        
        # Weather data table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS weather_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                location TEXT NOT NULL,
                temperature REAL,
                humidity REAL,
                pressure REAL,
                weather_condition TEXT,
                rain_probability REAL,
                wind_speed REAL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Create indexes for better performance
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_sensor_data_timestamp ON sensor_data(timestamp)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_calendar_events_user_start ON calendar_events(user_id, start_time)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_notifications_user_read ON notifications(user_id, is_read)')
        
        # Create indexes for new calendar columns (if they exist)
        # These are created conditionally in case migration hasn't run yet
        try:
            # Check if category column exists
            cursor.execute("PRAGMA table_info(calendar_events)")
            columns = [row[1] for row in cursor.fetchall()]
            if 'category' in columns:
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_calendar_events_category ON calendar_events(category)')
            if 'sync_id' in columns:
                cursor.execute('CREATE INDEX IF NOT EXISTS idx_calendar_events_sync ON calendar_events(sync_id)')
        except Exception as e:
            # Ignore errors - columns may not exist yet, migration will handle it
            pass
    
    def get_connection(self):
        """Get database connection"""
        return sqlite3.connect(self.db_path)
    
    def execute_query(self, query: str, params: tuple = ()) -> List[Dict]:
        """
        Execute a SELECT query
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            List[Dict]: Query results
        """
        try:
            with self.lock:
                conn = self.get_connection()
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                
                cursor.execute(query, params)
                results = [dict(row) for row in cursor.fetchall()]
                
                conn.close()
                return results
                
        except Exception as e:
            self.logger.error(f"Error executing query: {e}")
            return []
    
    def execute_update(self, query: str, params: tuple = ()) -> bool:
        """
        Execute an INSERT/UPDATE/DELETE query
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            with self.lock:
                conn = self.get_connection()
                cursor = conn.cursor()
                
                cursor.execute(query, params)
                conn.commit()
                conn.close()
                
                return True
                
        except Exception as e:
            self.logger.error(f"Error executing update: {e}")
            return False
    
    def save_user_preference(self, user_id: str, preference_type: str, 
                           preference_key: str, preference_value: Any) -> bool:
        """
        Save user preference
        
        Args:
            user_id: User identifier
            preference_type: Type of preference (lighting, fan, etc.)
            preference_key: Preference key
            preference_value: Preference value
            
        Returns:
            bool: True if successful, False otherwise
        """
        query = '''
            INSERT OR REPLACE INTO user_preferences 
            (user_id, preference_type, preference_key, preference_value, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        '''
        
        value_str = json.dumps(preference_value) if isinstance(preference_value, (dict, list)) else str(preference_value)
        return self.execute_update(query, (user_id, preference_type, preference_key, value_str))
    
    def get_user_preference(self, user_id: str, preference_type: str, 
                          preference_key: str) -> Optional[Any]:
        """
        Get user preference
        
        Args:
            user_id: User identifier
            preference_type: Type of preference
            preference_key: Preference key
            
        Returns:
            Any: Preference value or None if not found
        """
        query = '''
            SELECT preference_value FROM user_preferences
            WHERE user_id = ? AND preference_type = ? AND preference_key = ?
        '''
        
        results = self.execute_query(query, (user_id, preference_type, preference_key))
        if results:
            try:
                return json.loads(results[0]['preference_value'])
            except json.JSONDecodeError:
                return results[0]['preference_value']
        return None
    
    def save_sensor_data(self, sensor_type: str, sensor_id: str, 
                        value: float, unit: str, metadata: Dict = None) -> bool:
        """
        Save sensor data
        
        Args:
            sensor_type: Type of sensor
            sensor_id: Sensor identifier
            value: Sensor value
            unit: Unit of measurement
            metadata: Additional metadata
            
        Returns:
            bool: True if successful, False otherwise
        """
        query = '''
            INSERT INTO sensor_data (sensor_type, sensor_id, value, unit, metadata)
            VALUES (?, ?, ?, ?, ?)
        '''
        
        metadata_str = json.dumps(metadata) if metadata else None
        return self.execute_update(query, (sensor_type, sensor_id, value, unit, metadata_str))
    
    def get_sensor_data(self, sensor_type: str = None, sensor_id: str = None, 
                       start_time: datetime = None, end_time: datetime = None, 
                       limit: int = 100) -> List[Dict]:
        """
        Get sensor data
        
        Args:
            sensor_type: Type of sensor to filter by
            sensor_id: Sensor ID to filter by
            start_time: Start time for data range
            end_time: End time for data range
            limit: Maximum number of records to return
            
        Returns:
            List[Dict]: Sensor data records
        """
        query = 'SELECT * FROM sensor_data WHERE 1=1'
        params = []
        
        if sensor_type:
            query += ' AND sensor_type = ?'
            params.append(sensor_type)
        
        if sensor_id:
            query += ' AND sensor_id = ?'
            params.append(sensor_id)
        
        if start_time:
            query += ' AND timestamp >= ?'
            params.append(start_time.isoformat())
        
        if end_time:
            query += ' AND timestamp <= ?'
            params.append(end_time.isoformat())
        
        query += ' ORDER BY timestamp DESC LIMIT ?'
        params.append(limit)
        
        return self.execute_query(query, tuple(params))
    
    def save_actuator_status(self, actuator_type: str, actuator_id: str, 
                           status: str, value: float = None, metadata: Dict = None) -> bool:
        """
        Save actuator status
        
        Args:
            actuator_type: Type of actuator
            actuator_id: Actuator identifier
            status: Actuator status
            value: Actuator value (e.g., brightness, speed)
            metadata: Additional metadata
            
        Returns:
            bool: True if successful, False otherwise
        """
        query = '''
            INSERT INTO actuator_status (actuator_type, actuator_id, status, value, metadata)
            VALUES (?, ?, ?, ?, ?)
        '''
        
        metadata_str = json.dumps(metadata) if metadata else None
        return self.execute_update(query, (actuator_type, actuator_id, status, value, metadata_str))
    
    def add_calendar_event(self, user_id: str, title: str, description: str, 
                          start_time: datetime, end_time: datetime = None,
                          event_type: str = 'general', reminder_minutes: int = 15,
                          is_recurring: bool = False, recurrence_pattern: str = None) -> bool:
        """
        Add calendar event
        
        Args:
            user_id: User identifier
            title: Event title
            description: Event description
            start_time: Event start time
            end_time: Event end time
            event_type: Type of event
            reminder_minutes: Reminder time in minutes
            is_recurring: Whether event is recurring
            recurrence_pattern: Recurrence pattern
            
        Returns:
            bool: True if successful, False otherwise
        """
        query = '''
            INSERT INTO calendar_events 
            (user_id, title, description, start_time, end_time, event_type, 
             reminder_minutes, is_recurring, recurrence_pattern)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        '''
        
        return self.execute_update(query, (user_id, title, description, 
                                         start_time.isoformat(), 
                                         end_time.isoformat() if end_time else None,
                                         event_type, reminder_minutes, 
                                         is_recurring, recurrence_pattern))
    
    def get_upcoming_events(self, user_id: str, hours_ahead: int = 24) -> List[Dict]:
        """
        Get upcoming calendar events
        
        Args:
            user_id: User identifier
            hours_ahead: Hours ahead to look for events
            
        Returns:
            List[Dict]: Upcoming events
        """
        query = '''
            SELECT * FROM calendar_events
            WHERE user_id = ? AND start_time BETWEEN ? AND ?
            ORDER BY start_time ASC
        '''
        
        now = datetime.now()
        future_time = now + timedelta(hours=hours_ahead)
        
        return self.execute_query(query, (user_id, now.isoformat(), future_time.isoformat()))
    
    def add_emergency_contact(self, user_id: str, name: str, phone_number: str,
                            email: str = None, relationship: str = None, 
                            is_primary: bool = False) -> bool:
        """
        Add emergency contact
        
        Args:
            user_id: User identifier
            name: Contact name
            phone_number: Contact phone number
            email: Contact email
            relationship: Relationship to user
            is_primary: Whether this is the primary contact
            
        Returns:
            bool: True if successful, False otherwise
        """
        query = '''
            INSERT INTO emergency_contacts 
            (user_id, name, phone_number, email, relationship, is_primary)
            VALUES (?, ?, ?, ?, ?, ?)
        '''
        
        return self.execute_update(query, (user_id, name, phone_number, email, relationship, is_primary))
    
    def get_emergency_contacts(self, user_id: str) -> List[Dict]:
        """
        Get emergency contacts for user
        
        Args:
            user_id: User identifier
            
        Returns:
            List[Dict]: Emergency contacts
        """
        query = '''
            SELECT * FROM emergency_contacts
            WHERE user_id = ?
            ORDER BY is_primary DESC, name ASC
        '''
        
        return self.execute_query(query, (user_id,))

    def log_emergency_event(self, reason: str, contacts_notified: int = 0,
                            contacts_failed: int = 0, status: str = "ok") -> bool:
        """
        Append a row to ``emergency_events`` recording one SOS dispatch.

        Args:
            reason: Free-text trigger reason (e.g. "GUI SOS button").
            contacts_notified: Number of contacts the SMS reached.
            contacts_failed: Number of contacts the SMS failed for.
            status: One of "ok", "partial", "failed", "test".

        Returns:
            bool: True if the row was inserted.
        """
        query = '''
            INSERT INTO emergency_events
            (reason, contacts_notified, contacts_failed, status)
            VALUES (?, ?, ?, ?)
        '''
        return self.execute_update(
            query,
            (reason, int(contacts_notified or 0), int(contacts_failed or 0), status),
        )

    def cleanup_old_data(self, days_to_keep: int = 30) -> bool:
        """
        Clean up old sensor data
        
        Args:
            days_to_keep: Number of days of data to keep
            
        Returns:
            bool: True if successful, False otherwise
        """
        cutoff_date = datetime.now() - timedelta(days=days_to_keep)
        
        query = 'DELETE FROM sensor_data WHERE timestamp < ?'
        return self.execute_update(query, (cutoff_date.isoformat(),))

# Example usage
if __name__ == "__main__":
    db = DatabaseManager()
    
    # Test database operations
    print("Testing database operations...")
    
    # Save user preference
    db.save_user_preference('user1', 'lighting', 'brightness', 75)
    
    # Get user preference
    brightness = db.get_user_preference('user1', 'lighting', 'brightness')
    print(f"User lighting brightness preference: {brightness}")
    
    # Save sensor data
    db.save_sensor_data('temperature', 'DHT22_001', 25.5, 'C', {'location': 'living_room'})
    
    # Get sensor data
    sensor_data = db.get_sensor_data('temperature', limit=5)
    print(f"Recent temperature data: {sensor_data}")
    
    print("Database operations completed successfully")
