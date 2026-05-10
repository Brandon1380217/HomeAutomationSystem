"""
Integration Example: How to add Calendar to Terminal GUI
This shows how to integrate calendar views into the existing terminal GUI
"""

# This is an example integration file showing how to add calendar to terminal_gui.py
# Copy the relevant parts into terminal_gui.py

"""
STEP 1: Add imports to terminal_gui.py
--------------------------------------
Add these imports at the top:

from utils.calendar_service import CalendarService
from utils.notification_service import NotificationService
from gui.calendar_gui import CalendarGUI
from database.migrate_calendar_schema import migrate_calendar_schema
"""

"""
STEP 2: Initialize calendar components in TerminalGUI.__init__
--------------------------------------
Add to __init__ method:

# Initialize calendar service
self.calendar_service = CalendarService(user_id='default_user')
self.calendar_gui = CalendarGUI(self.calendar_service, voice_callback=self._speak_text)

# Initialize notification service
self.notification_service = NotificationService(
    calendar_service=self.calendar_service,
    voice_callback=self._speak_text,
    gui_callback=self._handle_calendar_notification
)
self.notification_service.start()

# Run migration if needed
try:
    migrate_calendar_schema()
except Exception as e:
    self.logger.warning(f"Calendar migration may have failed: {e}")
"""

"""
STEP 3: Add calendar sections to GUI
--------------------------------------
In _create_gui method, add calendar views:

# Add calendar section (can replace or add to existing sections)
self._create_calendar_section(main_frame)
"""

"""
STEP 4: Create calendar section method
--------------------------------------
Add this method to TerminalGUI class:

def _create_calendar_section(self, parent):
    \"\"\"Create calendar section with Today's Tasks and Calendar view\"\"\"
    # Create notebook for tabs
    calendar_notebook = ttk.Notebook(parent)
    calendar_notebook.grid(row=6, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 8))
    
    # Today's Tasks tab
    today_frame = self.calendar_gui.create_todays_task_view(calendar_notebook)
    calendar_notebook.add(today_frame, text="📋 Today's Tasks")
    
    # Calendar Month view tab
    month_frame = self.calendar_gui.create_calendar_month_view(calendar_notebook)
    calendar_notebook.add(month_frame, text="📅 Calendar")
"""

"""
STEP 5: Add notification handler
--------------------------------------
Add this method to handle calendar notifications:

def _handle_calendar_notification(self, notification_data):
    \"\"\"Handle calendar reminder notifications\"\"\"
    try:
        notification_type = notification_data.get('type')
        
        if notification_type == 'calendar_reminder':
            event = notification_data.get('event', {})
            title = notification_data.get('title', 'Reminder')
            
            # Show popup
            messagebox.showinfo(
                "📅 Calendar Reminder",
                title,
                parent=self.root
            )
            
            # Add to status
            self._add_status_message(f"Calendar reminder: {event.get('title', 'Event')}")
            
        elif notification_type == 'notification':
            message = notification_data.get('title', 'Notification')
            self._add_status_message(message)
            
    except Exception as e:
        self.logger.error(f"Error handling calendar notification: {e}")
"""

"""
STEP 6: Update run_gui_simulation.py to include calendar
--------------------------------------
In run_gui_simulation.py, after creating GUI:

# Initialize calendar service
from utils.calendar_service import CalendarService
from utils.notification_service import NotificationService
from database.migrate_calendar_schema import migrate_calendar_schema

# Run migration
migrate_calendar_schema()

# Create calendar service
calendar_service = CalendarService(user_id='default_user')

# Pass to GUI (modify TerminalGUI to accept calendar_service)
# Or initialize inside GUI
"""

