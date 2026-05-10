# Calendar Events Implementation & Status

## Current Status: **Foundation Built, Integration Pending**

The calendar events system has been **fully implemented at the database level** but is **not yet integrated** into the main application GUI or reminder system.

---

## What's Implemented

### 1. Database Table Structure

The `calendar_events` table is fully created in the database:

```sql
CREATE TABLE calendar_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP,
    event_type TEXT NOT NULL,
    reminder_minutes INTEGER DEFAULT 15,
    is_recurring BOOLEAN DEFAULT FALSE,
    recurrence_pattern TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
```

**Fields Explained:**
- `user_id`: Links event to specific user
- `title`: Event name (e.g., "Doctor Appointment")
- `description`: Event details
- `start_time`: When event begins
- `end_time`: When event ends (optional)
- `event_type`: Category (e.g., 'medical', 'reminder', 'appointment', 'general')
- `reminder_minutes`: How many minutes before event to remind (default: 15)
- `is_recurring`: Whether event repeats
- `recurrence_pattern`: How it repeats (e.g., "daily", "weekly", "monthly")

---

### 2. Database Methods Available

#### **Adding an Event**
```python
db = DatabaseManager()

db.add_calendar_event(
    user_id='elderly_user_1',
    title='Doctor Appointment',
    description='Annual checkup at City Hospital',
    start_time=datetime(2024, 1, 20, 14, 30),  # Jan 20, 2024 at 2:30 PM
    end_time=datetime(2024, 1, 20, 15, 30),
    event_type='medical',
    reminder_minutes=30,  # Remind 30 minutes before
    is_recurring=False
)
```

#### **Retrieving Upcoming Events**
```python
# Get events in next 24 hours
events = db.get_upcoming_events(
    user_id='elderly_user_1',
    hours_ahead=24
)

# Returns list of dictionaries:
# [
#     {
#         'id': 1,
#         'title': 'Doctor Appointment',
#         'start_time': '2024-01-20T14:30:00',
#         'reminder_minutes': 30,
#         ...
#     }
# ]
```

---

## What's NOT Yet Implemented

### Missing Components:

1. ❌ **GUI Integration** - No calendar view or event creation interface in `terminal_gui.py`
2. ❌ **Reminder System** - No background service checking for upcoming events
3. ❌ **Notification Triggers** - Reminders aren't sent when events are due
4. ❌ **Voice Integration** - Can't create events via voice commands
5. ❌ **Recurring Event Logic** - Recurrence pattern storage exists but isn't processed

---

## Intended Workflow (Future Implementation)

### How Calendar Events Should Work:

```
┌──────────────────┐
│  User Creates    │
│  Calendar Event  │
│  (via GUI/Voice) │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Database Stores  │
│  Event Data      │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Reminder Service│
│  Checks Events   │
│  Every Minute    │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│  Check if event  │
│  is within       │
│  reminder time   │
└────────┬─────────┘
         │ Yes
         ▼
┌──────────────────┐
│  Display Alert   │
│  - GUI Popup     │
│  - Voice Announce│
│  - Text-to-Speech│
└──────────────────┘
```

---

## Current Usage

### Only Used in Testing

Currently, calendar events are **only used in test scripts**:

**File:** `raspberry_pi/test_system.py`
```python
def test_database(self):
    # Test calendar events
    print("Testing calendar events...")
    db.add_calendar_event(
        'test_user', 
        'Test Event', 
        'This is a test event',
        datetime.now()
    )
    events = db.get_upcoming_events('test_user', 24)
    print(f"✓ Calendar event added and retrieved: {len(events)} events")
```

This verifies that:
- Events can be stored in database ✅
- Events can be retrieved from database ✅
- But no actual reminder functionality exists ❌

---

## Example: How It Would Work (Future)

### Scenario: Doctor Appointment Reminder

```python
# Step 1: Event Creation (via GUI or API)
db.add_calendar_event(
    user_id='elderly_user_1',
    title='Doctor Appointment',
    description='Annual checkup - Dr. Smith',
    start_time=datetime(2024, 1, 20, 14, 30),
    reminder_minutes=30,  # Remind 30 minutes before
    event_type='medical'
)

# Step 2: Background Reminder Service (to be implemented)
# This would run every minute:

def check_upcoming_reminders():
    events = db.get_upcoming_events(user_id='elderly_user_1', hours_ahead=1)
    
    now = datetime.now()
    for event in events:
        event_time = datetime.fromisoformat(event['start_time'])
        reminder_time = event_time - timedelta(minutes=event['reminder_minutes'])
        
        if reminder_time <= now < event_time:
            # Trigger reminder!
            show_reminder_notification(event)

# Step 3: Reminder Display (to be implemented)
def show_reminder_notification(event):
    # Display on GUI
    gui.show_notification(
        title=f"Reminder: {event['title']}",
        message=f"Starts at {event['start_time']}"
    )
    
    # Voice announcement
    voice_engine.say(f"Reminder: {event['title']} in {event['reminder_minutes']} minutes")
```

---

## Integration Points Needed

### 1. GUI Calendar View
```python
# In terminal_gui.py - Add calendar section
def _create_calendar_section(self, parent):
    calendar_frame = ttk.LabelFrame(parent, text="📅 Upcoming Events")
    
    # Display upcoming events
    events = self.db.get_upcoming_events('user1', hours_ahead=24)
    for event in events:
        # Show event card
        ...
```

### 2. Event Creation Dialog
```python
# Add button to create new event
def _create_event_button_clicked(self):
    dialog = EventCreationDialog(self.root)
    if dialog.result:
        db.add_calendar_event(**dialog.result)
```

### 3. Reminder Service
```python
# Background thread checking for reminders
class ReminderService:
    def __init__(self, db, gui):
        self.db = db
        self.gui = gui
        self.running = True
        
    def start(self):
        threading.Thread(target=self._check_reminders_loop).start()
        
    def _check_reminders_loop(self):
        while self.running:
            self._check_upcoming_reminders()
            time.sleep(60)  # Check every minute
```

### 4. Notification System
```python
# In terminal_gui.py
def show_calendar_reminder(self, event):
    # Show popup
    messagebox.showinfo(
        title=f"Reminder: {event['title']}",
        message=event['description']
    )
    
    # Voice announcement
    self._speak_text(f"Reminder: {event['title']}")
```

---

## Use Cases for Elderly Users

1. **Medical Appointments**
   - Doctor visits
   - Medication reminders
   - Health checkups

2. **Daily Reminders**
   - Meal times
   - Exercise schedules
   - Family visits

3. **Recurring Events**
   - Weekly grocery shopping
   - Daily medication
   - Monthly bills

4. **Weather-Based Events**
   - Rain reminder (when event scheduled on rainy day)
   - Temperature-based activity reminders

---

## Summary

| Component | Status | Description |
|-----------|--------|-------------|
| **Database Table** | ✅ Complete | Full table structure with all fields |
| **Add Event Method** | ✅ Complete | `add_calendar_event()` works |
| **Get Events Method** | ✅ Complete | `get_upcoming_events()` works |
| **GUI Integration** | ❌ Not Started | No calendar view in GUI |
| **Reminder Service** | ❌ Not Started | No background reminder checking |
| **Notifications** | ❌ Not Started | No popup/voice reminders |
| **Voice Commands** | ❌ Not Started | Can't create events via voice |
| **Recurring Events** | ❌ Partial | Storage exists but logic missing |

---

## Next Steps to Complete Integration

1. **Add Calendar Section to GUI** - Display upcoming events
2. **Create Event Creation Interface** - Allow users to add events via GUI
3. **Implement Reminder Service** - Background thread checking for due reminders
4. **Add Notification System** - Popup alerts and voice announcements
5. **Integrate with Voice Commands** - "Add calendar event: doctor appointment tomorrow at 2pm"
6. **Add Recurring Event Logic** - Process recurrence patterns
7. **Connect to Weather Service** - Show weather warnings for outdoor events

---

*Status: Database foundation complete, UI and reminder system pending implementation*
*Last Updated: January 2024*

