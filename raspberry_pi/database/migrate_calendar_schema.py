"""
Database Migration Script for Calendar Events Schema Enhancement
Adds new columns: location, all_day, category, color, recurrence_end_date, synced_at, sync_id
"""

import sys
import os
import sqlite3
import logging

# Add project root to path (works from any directory)
script_dir = os.path.dirname(os.path.abspath(__file__))
# Go up from database/ to raspberry_pi/ to project root
raspberry_pi_dir = os.path.dirname(script_dir)
project_root = os.path.dirname(raspberry_pi_dir)

# Add both to path
sys.path.insert(0, project_root)
sys.path.insert(0, raspberry_pi_dir)

# Don't import DatabaseManager here - connect directly to avoid initialization issues
# from database.database_manager import DatabaseManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def migrate_calendar_schema():
    """Migrate calendar_events table to add new columns"""
    conn = None
    try:
        # Get database path from config
        from config.config import DATABASE_CONFIG
        import sqlite3
        
        db_path = DATABASE_CONFIG.get('DB_PATH', 'home_automation.db')
        logger.info(f"Connecting to database: {db_path}")
        
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        logger.info("Starting calendar schema migration...")
        
        # Check if table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='calendar_events'")
        if not cursor.fetchone():
            logger.error("calendar_events table does not exist! Run database initialization first.")
            return False
        
        # Check which columns exist
        cursor.execute("PRAGMA table_info(calendar_events)")
        existing_columns = [row[1] for row in cursor.fetchall()]
        logger.info(f"Existing columns: {existing_columns}")
        
        # Add new columns if they don't exist
        new_columns = {
            'location': 'TEXT',
            'all_day': 'BOOLEAN DEFAULT FALSE',
            'category': "TEXT DEFAULT 'general'",
            'color': "TEXT DEFAULT '#4285F4'",
            'recurrence_end_date': 'TIMESTAMP',
            'synced_at': 'TIMESTAMP',
            'sync_id': 'TEXT'
        }
        
        for column_name, column_def in new_columns.items():
            if column_name not in existing_columns:
                try:
                    alter_query = f"ALTER TABLE calendar_events ADD COLUMN {column_name} {column_def}"
                    cursor.execute(alter_query)
                    logger.info(f"✓ Added column: {column_name}")
                except sqlite3.OperationalError as e:
                    if "duplicate column" not in str(e).lower():
                        logger.error(f"Error adding column {column_name}: {e}")
                    else:
                        logger.info(f"Column {column_name} already exists")
        
        # Create indexes if they don't exist (only after columns are added)
        try:
            # Only create indexes if the columns exist now
            cursor.execute("PRAGMA table_info(calendar_events)")
            columns_after = [row[1] for row in cursor.fetchall()]
            
            if 'category' in columns_after:
                try:
                    cursor.execute("CREATE INDEX IF NOT EXISTS idx_calendar_events_category ON calendar_events(category)")
                    logger.info(f"✓ Created index on category")
                except Exception as e:
                    logger.warning(f"Index on category may already exist: {e}")
            
            if 'sync_id' in columns_after:
                try:
                    cursor.execute("CREATE INDEX IF NOT EXISTS idx_calendar_events_sync ON calendar_events(sync_id)")
                    logger.info(f"✓ Created index on sync_id")
                except Exception as e:
                    logger.warning(f"Index on sync_id may already exist: {e}")
        except Exception as e:
            logger.warning(f"Error creating indexes: {e}")
        
        conn.commit()
        
        logger.info("✓ Calendar schema migration completed successfully")
        return True
        
    except Exception as e:
        logger.error(f"Error during migration: {e}", exc_info=True)
        return False
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    print("Calendar Schema Migration")
    print("=" * 40)
    if migrate_calendar_schema():
        print("✓ Migration successful!")
    else:
        print("✗ Migration failed - check logs")

