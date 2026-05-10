# Calendar and Notification System - Setup Guide

## Overview

The calendar and notification system has been fully implemented with:
- ✅ Complete CRUD operations for events
- ✅ Recurring events support
- ✅ All-day events and categories
- ✅ Search and filtering
- ✅ Quick-add functionality
- ✅ Notification/reminder system
- ✅ GUI integration (Today's Tasks and Calendar views)
- ✅ React Native sync API

## Setup Steps

### 1. Run Database Migration

First, migrate the database to add new calendar columns:

```bash
cd raspberry_pi
python database/migrate_calendar_schema.py
```

This adds:
- `location` - Event location
- `all_day` - All-day event flag
- `category` - Event category
- `color` - Event color
- `recurrence_end_date` - When recurring events end
- `synced_at` - Last sync timestamp
- `sync_id` - Sync ID for React Native

### 2. Test Calendar Service

Test the calendar service:

```python
from utils.calendar_service import CalendarService
from datetime import datetime, date

# Create service
calendar = CalendarService(user_id='default_user')

# Quick add a medication reminder
event_id = calendar.quick_add_event(
    category='medication',
    date=date.today(),
    time=datetime.now().replace(hour=9, minute=0)
)

# Get today's events
today_events = calendar.get_today_events()
print(f"Today's events: {len(today_events)}")
```

### 3. Run GUI with Calendar

The calendar is automatically integrated into the GUI:

```bash
python run_gui_simulation.py
```

You should see:
- **📋 Today's Tasks** tab - Shows today's schedule
- **📅 Calendar** tab - Monthly calendar view with color-coded events

### 4. Create Events via GUI

1. Click **"➕ Add Event"** button
2. Use **Quick Add** buttons for common categories:
   - 🏥 Medical Appointment
   - 💊 Medication Reminder
   - 👨‍👩‍👧‍👦 Family Event
   - 🍽️ Meal Time
   - 🏃 Exercise
   - 🔧 Maintenance Reminder
   - 📅 Appointment
   - ⏰ General Reminder

3. Or fill out the full form manually

### 5. Test Notifications

Notifications are automatically checked every minute. To test:

```python
from utils.calendar_service import CalendarService
from utils.notification_service import NotificationService
from datetime import datetime, timedelta

calendar = CalendarService()
notification = NotificationService(calendar)

# Create event 2 minutes from now
future_time = datetime.now() + timedelta(minutes=2)
calendar.create_event(
    title="Test Reminder",
    start_time=future_time,
    reminder_minutes=1  # Remind 1 minute before
)

# Start notification service
notification.start()

# Wait 3 minutes - you should hear voice reminder and see GUI popup
```

## Event Categories

### Quick-Add Categories (Elderly-Friendly)

| Category | Icon | Color | Use Case |
|----------|------|-------|----------|
| Medical | 🏥 | Red | Doctor appointments, checkups |
| Medication | 💊 | Orange | Medication reminders |
| Family | 👨‍👩‍👧‍👦 | Green | Family visits, gatherings |
| Meal | 🍽️ | Yellow | Meal times |
| Exercise | 🏃 | Blue | Exercise routines |
| Maintenance | 🔧 | Purple | Home maintenance reminders |
| Appointment | 📅 | Cyan | General appointments |
| Reminder | ⏰ | Grey | General reminders |

## Recurring Events

### Supported Patterns

- **daily** - Every day
- **weekly** - Every week
- **monthly** - Every month
- **yearly** - Every year
- **weekdays** - Monday-Friday only
- **weekends** - Saturday-Sunday only

### Example: Daily Medication

```python
from datetime import datetime, timedelta

calendar.create_event(
    title="Take Morning Medication",
    start_time=datetime.now().replace(hour=9, minute=0),
    category='medication',
    is_recurring=True,
    recurrence_pattern='daily',
    recurrence_end_date=datetime.now() + timedelta(days=365),
    reminder_minutes=15
)
```

## Search and Filtering

### Search by Keyword

```python
events = calendar.search_events(keyword="doctor")
```

### Filter by Category

```python
medical_events = calendar.search_events(category='medical')
```

### Date Range

```python
from datetime import datetime, timedelta

start = datetime.now()
end = start + timedelta(days=7)
week_events = calendar.get_events_by_date_range(start, end)
```

## Notification System

### Automatic Reminders

The notification service:
- Checks every minute for upcoming reminders
- Sends voice announcements via text-to-speech
- Shows GUI popup notifications
- Sends SMS for important events (medical, medication)

### Reminder Timing

Events have a `reminder_minutes` field (default: 15 minutes before).

Example:
- Event at 2:00 PM
- `reminder_minutes = 30`
- Reminder sent at 1:30 PM

## React Native Sync

### MQTT-Based Sync (Recommended)

The system uses MQTT topics for sync:

**Topics:**
- `home/calendar/events/sync` - Events sent to app
- `home/calendar/events/sync/from_app` - Events received from app
- `home/calendar/sync/request` - App requests sync
- `home/calendar/events/create` - Create event from app
- `home/calendar/events/update` - Update event from app
- `home/calendar/events/delete` - Delete event from app

### Sync Flow

1. **App → Pi**: App sends events via MQTT
2. **Pi processes**: Creates/updates events in database
3. **Pi → App**: Pi sends confirmation and any new events

### Example Sync from App

```python
from api.calendar_sync_service import CalendarSyncService
from utils.calendar_service import CalendarService
from mqtt.mqtt_client import MQTTClients

calendar_service = CalendarService()
mqtt_client = MQTTClients()
mqtt_client.connect()

sync_service = CalendarSyncService(calendar_service, mqtt_client)
sync_service.setup_mqtt_sync()
```

### HTTP API Alternative

For HTTP-based sync, see `api/calendar_http_api.py` for Flask integration template.

## GUI Features

### Today's Tasks View

- Shows all events for today
- Sorted by time
- Color-coded by category
- Shows time, title, description, location
- Refresh button to reload

### Calendar Month View

- Full month calendar grid
- Color-coded event indicators
- Click day to see all events
- Previous/Next month navigation
- "Today" button to jump to current month

## Integration with Main System

The calendar is automatically integrated when you run:

```bash
python run_gui_simulation.py
```

Or in `main.py`:

```python
from utils.calendar_service import CalendarService
from utils.notification_service import NotificationService

# Calendar is automatically initialized in GUI
# Notification service starts automatically
```

## Testing

### Test Calendar Service

```bash
python -c "
from utils.calendar_service import CalendarService
from datetime import datetime, date

cal = CalendarService()
# Quick add test event
id = cal.quick_add_event('medication', date.today())
print(f'Created event ID: {id}')

# Get today's events
events = cal.get_today_events()
print(f'Today has {len(events)} events')
"
```

### Test Notifications

Create an event 2 minutes in the future and watch for reminder.

## Troubleshooting

### Calendar not showing in GUI?

1. Check if migration ran: `python database/migrate_calendar_schema.py`
2. Check logs for import errors
3. Verify calendar modules are in path

### Notifications not working?

1. Check notification service started: `notification_service.start()`
2. Verify event has `reminder_minutes` set
3. Check voice engine is initialized

### Sync not working?

1. Verify MQTT broker is running
2. Check MQTT client is connected
3. Verify topics are subscribed

## Next Steps for React Native

1. Install MQTT client in React Native app
2. Subscribe to sync topics
3. Implement event CRUD operations
4. Send events to Pi via MQTT
5. Receive events from Pi and display

See `api/calendar_api.py` for API methods and `api/calendar_sync_service.py` for sync implementation.

