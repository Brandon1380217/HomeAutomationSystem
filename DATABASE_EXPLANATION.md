# Database Architecture & Functionality Explanation

## Overview
The database in the Elderly Home Automation System uses **SQLite** to store all system data locally on the Raspberry Pi. It serves as the central data repository for user preferences, sensor readings, actuator status, and system configuration.

---

## Database Capabilities

### What the Database Does

1. **Stores User Preferences** - Saves user settings for lighting, fan speed, and other system configurations
2. **Logs Sensor Data** - Records all temperature and humidity readings from DHT22 sensor
3. **Tracks Actuator Status** - Monitors LED brightness and fan speed states
4. **Manages Calendar Events** - Stores reminders and scheduled events for elderly users
5. **Maintains Emergency Contacts** - Stores contact information for emergency situations
6. **Stores Weather Data** - Caches weather information for display
7. **Manages Notifications** - Tracks system alerts and messages

---

## Database Tables

### 1. **user_preferences**
**Purpose:** Stores user-specific settings

```sql
CREATE TABLE user_preferences (
    id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    preference_type TEXT NOT NULL,  -- e.g., 'lighting', 'fan'
    preference_key TEXT NOT NULL,   -- e.g., 'brightness', 'default_speed'
    preference_value TEXT NOT NULL, -- e.g., '75', 'medium'
    created_at TIMESTAMP,
    updated_at TIMESTAMP
)
```

**Example Data:**
```
user_id: "elderly_user_1"
preference_type: "lighting"
preference_key: "brightness"
preference_value: "75"
```

---

### 2. **sensor_data**
**Purpose:** Logs all sensor readings

```sql
CREATE TABLE sensor_data (
    id INTEGER PRIMARY KEY,
    sensor_type TEXT NOT NULL,  -- 'temperature' or 'humidity'
    sensor_id TEXT NOT NULL,     -- 'DHT22_001'
    value REAL NOT NULL,         -- 25.5 (degrees Celsius)
    unit TEXT NOT NULL,          -- 'C' or '%'
    timestamp TIMESTAMP,
    metadata TEXT                -- JSON with extra info
)
```

**Example Data:**
```
sensor_type: "temperature"
sensor_id: "DHT22_001"
value: 25.5
unit: "C"
timestamp: "2024-01-15 10:30:00"
metadata: {"location": "living_room"}
```

---

### 3. **actuator_status**
**Purpose:** Tracks LED and fan states

```sql
CREATE TABLE actuator_status (
    id INTEGER PRIMARY KEY,
    actuator_type TEXT NOT NULL,  -- 'led' or 'fan'
    actuator_id TEXT NOT NULL,     -- 'main' or 'fan_motor'
    status TEXT NOT NULL,          -- 'enabled' or 'disabled'
    value REAL,                    -- brightness (0-100) or speed (0-100)
    timestamp TIMESTAMP,
    metadata TEXT
)
```

**Example Data:**
```
actuator_type: "led"
actuator_id: "main"
status: "enabled"
value: 50
timestamp: "2024-01-15 10:35:00"
```

---

### 4. **calendar_events**
**Purpose:** Manages reminders and scheduled events

```sql
CREATE TABLE calendar_events (
    id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    start_time TIMESTAMP,
    end_time TIMESTAMP,
    event_type TEXT,
    reminder_minutes INTEGER,
    is_recurring BOOLEAN,
    recurrence_pattern TEXT
)
```

---

### 5. **emergency_contacts**
**Purpose:** Stores emergency contact information

```sql
CREATE TABLE emergency_contacts (
    id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    phone_number TEXT NOT NULL,
    email TEXT,
    relationship TEXT,
    is_primary BOOLEAN
)
```

---

### 6. **notifications**
**Purpose:** Tracks system notifications and alerts

```sql
CREATE TABLE notifications (
    id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    notification_type TEXT,
    title TEXT,
    message TEXT,
    is_read BOOLEAN,
    priority TEXT,
    created_at TIMESTAMP
)
```

---

### 7. **weather_data**
**Purpose:** Caches weather information

```sql
CREATE TABLE weather_data (
    id INTEGER PRIMARY KEY,
    location TEXT,
    temperature REAL,
    humidity REAL,
    pressure REAL,
    weather_condition TEXT,
    rain_probability REAL,
    timestamp TIMESTAMP
)
```

---

## How Data Storage Works in the Architecture

### Architecture Flow

```
┌─────────────────┐
│  DHT22 Sensor   │
│  (5s interval)  │
└────────┬────────┘
         │ Reads temperature/humidity
         ▼
┌─────────────────┐
│  Sensor Monitor │
│   (Threaded)    │
└────────┬────────┘
         │ Calls save_sensor_data()
         ▼
┌─────────────────┐
│ Database Manager│
│   (SQLite)      │
└────────┬────────┘
         │ INSERT INTO sensor_data
         ▼
┌─────────────────┐
│  home_automation│
│      .db        │
└─────────────────┘
```

---

### Data Storage Workflow

#### 1. **Sensor Data Flow**

```python
# Step 1: Sensor reads data (DHT22)
temperature = 25.5
humidity = 60.0

# Step 2: DHT22Monitor calls callback
def _handle_sensor_data(self, data):
    # Step 3: Database save operation
    self.components['database'].save_sensor_data(
        sensor_type='temperature',
        sensor_id='DHT22_001',
        value=25.5,
        unit='C',
        metadata={'location': 'living_room'}
    )
```

**Database Operation:**
```sql
INSERT INTO sensor_data 
(sensor_type, sensor_id, value, unit, metadata)
VALUES ('temperature', 'DHT22_001', 25.5, 'C', '{"location":"living_room"}')
```

---

#### 2. **Actuator Control Flow**

```python
# Step 1: User controls LED via GUI
# Step 2: GUI sends command to lighting_control
lighting.turn_on_light('main', brightness=75)

# Step 3: LightingControl updates status
# Step 4: Callback saves to database
def _handle_actuator_status(self, status):
    self.components['database'].save_actuator_status(
        actuator_type='led',
        actuator_id='main',
        status='enabled',
        value=75
    )
```

**Database Operation:**
```sql
INSERT INTO actuator_status 
(actuator_type, actuator_id, status, value)
VALUES ('led', 'main', 'enabled', 75)
```

---

#### 3. **User Preference Flow**

```python
# Step 1: User changes setting in GUI
# Step 2: System saves preference
db.save_user_preference(
    user_id='elderly_user_1',
    preference_type='lighting',
    preference_key='brightness',
    preference_value=75
)
```

**Database Operation:**
```sql
INSERT OR REPLACE INTO user_preferences 
(user_id, preference_type, preference_key, preference_value)
VALUES ('elderly_user_1', 'lighting', 'brightness', '75')
```

---

## Key Features

### 1. **Thread-Safe Operations**
```python
# Uses lock to prevent database corruption
self.lock = threading.Lock()

def execute_update(self, query, params):
    with self.lock:  # Only one operation at a time
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(query, params)
        conn.commit()
```

---

### 2. **Automatic Timestamps**
```python
# All tables have automatic timestamps
timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
```

---

### 3. **Data Retrieval with Filtering**
```python
# Get temperature data from last minutes
data = db.get_sensor_data(
    sensor_type='temperature',
    start_time=datetime.now() - timedelta(minutes=1),
    limit=100
)
```

---

### 4. **JSON Metadata Support**
```python
# Store extra information as JSON
metadata = {"location": "living_room", "device_id": "DHT22_001"}
db.save_sensor_data(..., metadata=metadata)
```

---

## Data Lifecycle

### 1. **Data Storage**
- Sensor data logged every 5 seconds
- Actuator status updated on every change
- User preferences saved immediately

### 2. **Data Retrieval**
- GUI queries recent sensor data for display
- System loads user preferences on startup
- Notification system checks for unread alerts

### 3. **Data Cleanup**
```python
# Remove old sensor data (>30 days)
db.cleanup_old_data(days_to_keep=30)
```

---

## Performance Optimizations

### 1. **Database Indexes**
```sql
-- Fast timestamp lookups
CREATE INDEX idx_sensor_data_timestamp ON sensor_data(timestamp);

-- Fast user queries
CREATE INDEX idx_calendar_events_user_start ON calendar_events(user_id, start_time);
```

### 2. **Connection Pooling**
- Reuses database connections
- Thread-safe connection management

### 3. **Query Optimization**
- Limits result sets (default: 100 records)
- Filters data at database level, not in Python

---

## Example Usage

### Saving Temperature Reading
```python
db = DatabaseManager()

# Save a temperature reading
db.save_sensor_data(
    sensor_type='temperature',
    sensor_id='DHT22_001',
    value=25.5,
    unit='C',
    metadata={'location': 'living_room'}
)
```

### Retrieving Recent Readings
```python
# Get last 10 temperature readings
readings = db.get_sensor_data(
    sensor_type='temperature',
    limit=10
)

# Print results
for reading in readings:
    print(f"{reading['timestamp']}: {reading['value']}°C")
```

### Updating User Preference
```python
# Save user's preferred brightness
db.save_user_preference(
    user_id='user1',
    preference_type='lighting',
    preference_key='brightness',
    preference_value=75
)

# Retrieve preference later
brightness = db.get_user_preference('user1', 'lighting', 'brightness')
print(f"Preferred brightness: {brightness}%")
```

---

## Benefits of This Architecture

1. **Local Storage** - No cloud dependency, data stays on device
2. **Fast Access** - SQLite provides quick read/write operations
3. **Persistent** - Data survives system restarts
4. **Reliable** - ACID compliance ensures data integrity
5. **Scalable** - Can handle thousands of sensor readings
6. **Thread-Safe** - Supports concurrent sensor and GUI operations
7. **Lightweight** - Minimal resource usage on Raspberry Pi

---

## Database File Location

The database file is stored at:
```
/home/fypuser/elderly-home-automation/home_automation.db
```

**Size:** Typically grows to 1-10 MB depending on sensor data retention

**Backup:** Automatically backed up every hour (configurable in `DATABASE_CONFIG`)

---

*Document created: January 2024*
*System: Elderly Home Automation - Database Architecture*

