# Elderly Home Automation System — Final Year Project Interim Report
## Methodology and System Design · Implementation Progress · Preliminary Results · Conclusion and Future Work

---

## 1. Methodology and System Design

This section presents the methodological approach and system design of the Elderly Home Automation System. The design is structured around three pillars: hardware architecture (sensors and actuators on Raspberry Pi), software architecture (modular Python backend, services, and data flow), and UI/UX design with an emphasis on swipe-only navigation for elderly users.

---

### 1.1 Hardware Architecture

The system targets a single-room deployment on a Raspberry Pi 4, with a 7-inch touch display (1024×600) as the primary interface. The hardware stack is organised into sensing, actuation, and display layers, with clear pin allocation and power considerations to ensure reliability and avoid conflicts.

**Sensing layer.** Environmental monitoring is provided by a DHT22 temperature and humidity sensor. The sensor data line is connected to **GPIO 4 (Physical Pin 7)** as defined in the central configuration; this pin was chosen to avoid I2C bus conflicts that can occur when the same GPIO is shared with other subsystems. The DHT22 is powered from 5V (Pin 2) where possible to improve signal stability, with 3.3V (Pin 1) supported. Ground is common at GND (Pin 6). The sensor uses a single-wire protocol with precise timing; the software uses the Adafruit CircuitPython DHT library with `use_pulseio=False` so that the same GPIO is not driven by libgpiod-based pulse capture, avoiding "Unable to set line to input" and GPIO lock issues when the GUI or other RPi.GPIO components are in use.

**Actuation layer.** Two actuator types are supported. (1) **Lighting:** a single LED (or equivalent load) is driven via PWM on **GPIO 18** (LED_RED in config) to allow brightness control (e.g. 10–100%). (2) **Fan:** a DC motor is controlled either by a single PWM pin **GPIO 21** (FAN_MOTOR) or by an L298-style driver using **GPIO 21 (ENA)**, **GPIO 26 (IN1)**, and **GPIO 27 (IN2)**. PWM frequency is set to 1000 Hz in the actuator configuration. Safety limits (minimum/maximum speed and brightness) are enforced in software. In addition, an optional emergency path uses **GPIO 22** for an SOS button and **GPIO 25** for a buzzer; these are configured in the same central GPIO map.

**Display and interaction.** The GUI is designed for a 1024×600 display (e.g. Waveshare 7-inch). Documentation and an HDMI configuration script are provided to set the Raspberry Pi output to this resolution. No physical navigation bar is present on the device; navigation is by swipe only (see UI/UX Design below).

**Design rationale.** Centralising all pin definitions in `config.config` (GPIO_PINS, ACTUATOR_CONFIG) ensures a single source of truth, simplifies wiring documentation, and allows the same codebase to support slight hardware variants (e.g. single-pin fan vs L298) without code duplication. Initialisation order is critical: the DHT22 sensor is initialised before any RPi.GPIO-based components (lighting, fan) so that the Adafruit library takes ownership of its pin first and no subsequent GPIO cleanup disables the sensor prematurely.

[SPACE FOR FIGURE: Hardware architecture block diagram showing Raspberry Pi 4, DHT22 on GPIO 4, LED on GPIO 18, Fan on GPIO 21 (or L298 pins), SOS/Buzzer on GPIO 22/25, and 7-inch 1024×600 display; optional callout for 5V/GND and pin numbers.]

---

### 1.2 Software Architecture

The software is organised as a modular Python application: a thin entry point (`run_gui_simulation.py`) initialises hardware in a defined order, wires callbacks, and starts the GUI; domain logic lives in dedicated modules (sensors, actuators, calendar, weather, emergency) and is accessed via clear interfaces so that simulation or replacement of components (e.g. sensor, GUI framework) remains feasible.

**Entry point and initialisation order.** The main launcher (1) sets a global shutdown flag and optional fullscreen 1024×600; (2) initialises the DHT22 monitor first and registers a data callback; (3) initialises lighting control (RPi.GPIO); (4) initialises fan control (RPi.GPIO); (5) builds the GUI and injects references to these components; (6) starts the DHT22 monitoring thread. On exit, cleanup runs in reverse dependency order: sensor monitoring is stopped first (so callbacks do not fire), then fan cleanup, then lighting cleanup. This order prevents RPi.GPIO cleanup from invalidating the fan’s GPIO state before the fan module has released it.

**Sensors.** The DHT22 monitor runs in a dedicated thread, polling at a configurable interval (e.g. 5 seconds). Each read is wrapped in retry logic: on transient failure (e.g. "full buffer" or checksum error), the thread sleeps briefly and retries once before continuing. Successful readings are passed to a registered callback (e.g. GUI update, database logging). The callback is invoked in a way that is safe for the GUI (e.g. scheduling updates via `root.after()` on the main thread). A shutdown flag is checked so that no further GUI scheduling occurs during teardown.

**Actuators.** Lighting and fan controllers expose a small interface: set state (on/off), set level (brightness or speed), and cleanup. They read GPIO pins and PWM settings from the central config. The fan module can re-apply GPIO mode before cleanup if another component has already called `GPIO.cleanup()`, avoiding teardown errors when both lighting and fan share RPi.GPIO.

**Calendar and notifications.** The calendar service provides CRUD for events stored in SQLite, with support for categories (e.g. Medical, Medication), recurrence, and per-event reminder minutes. A separate notification service runs a background loop that checks for upcoming events and triggers reminders via configurable channels (GUI popup, optional voice, optional SMS). The GUI calendar views (Today’s Tasks, month grid, day view) call into this service and refresh when data change.

**Weather.** A weather service integrates with the Hong Kong Observatory (HKO) Open Data API: it fetches current conditions (e.g. rhrread), forecast (fnd) for wind and multi-day data, and UV (with a safe fallback at night). Results are cached and exposed to the GUI (district selector, conditions, wind, UV, health advice). Room temperature and humidity are not taken from HKO; they are sourced only from the DHT22 to avoid mixing indoor and outdoor data.

**Data and configuration.** SQLite holds user preferences, sensor logs, actuator state, calendar events, and emergency contacts. Schema changes are handled by a migration script that can add columns or indexes in a backward-compatible way. Application and environment-specific settings (GPIO pins, MQTT topics, API keys, GUI dimensions) are centralised in `config.config` and dotenv.

[SPACE FOR FIGURE: Software architecture diagram showing run_gui_simulation (entry), DHT22Monitor, Lighting/Fan controllers, CalendarService, NotificationService, WeatherService, DatabaseManager, and GUI (terminal_gui + calendar_gui); arrows for callbacks, CRUD, and data flow.]

---

### 1.3 UI/UX Design and Swipe-Only Navigation

The interface is designed for elderly users: high contrast, large touch targets, and minimal reliance on fine motor control or memorised menus. A central design decision was to remove the bottom navigation bar entirely and use **swipe-only navigation** between four main views (Home, Controls, Calendar, Weather). This reduces visual clutter, avoids small tap targets for "tabs," and matches a single-swipe mental model: left for "next," right for "previous."

**View structure.** The four views are ordered as a fixed cycle: Home → Controls → Calendar → Weather → Home (and the reverse). Only one view is visible at a time; switching is done exclusively by horizontal swipe. A top status bar shows date and time and is the only persistent chrome besides the main content area.

**Swipe detection logic.** Swipes are implemented using mouse/touch events: `<Button-1>` (pointer down) and `<ButtonRelease-1>` (pointer up) are bound on both the main content frame and the root window so that swipes are recognised even when the pointer is over non-interactive areas. On pointer down, the coordinates (`event.x_root`, `event.y_root`) are stored in `_swipe_start_x` and `_swipe_start_y`. On pointer up, the horizontal and vertical deltas are computed. A swipe is accepted only if (1) the horizontal distance exceeds a minimum threshold (80 pixels) to avoid accidental triggers, and (2) the gesture is more horizontal than vertical (so diagonal or vertical drags do not change views). If the horizontal delta is positive and large enough, the system navigates to the "next" view (`_navigate_view(1)`); if negative, to the "previous" view (`_navigate_view(-1)`). After handling, the start coordinates are cleared. To avoid capturing drags that were intended for buttons or text fields, the down event can be ignored when the target widget is a Button, Entry, Text, Canvas, or Combobox, so that normal interaction with those controls is preserved.

**Navigation implementation.** The current view index is kept in `_current_view_index`; the ordered list of view names is `_view_order = ['home', 'controls', 'calendar', 'weather']`. `_navigate_view(direction)` computes the new index (with wraparound), updates `_current_view_index`, and calls the corresponding `show_*_view()` method to rebuild the content frame for the selected view. There are no on-screen "Home," "Controls," "Calendar," or "Weather" buttons; discovery is by swipe and, if needed, brief onboarding.

**Elderly-friendly choices.** Large buttons (e.g. 50 px height), readable font sizes (scaled for 1024×600), and a clear hierarchy (status bar → content) reduce cognitive load. The Home view surfaces the next reminder and an emergency SOS; the Calendar view uses coloured dots and category colours to support quick scanning. These decisions are consistent with the goal of a simple, predictable, and low-friction interface for elderly users.

[SPACE FOR FIGURE: Wireframe or screenshot of the GUI showing the four-view cycle (Home / Controls / Calendar / Weather) with a single content area and top status bar; optional annotation indicating "Swipe left → next view, Swipe right → previous view" and the 80 px horizontal threshold.]

---

## 2. Implementation Progress

Implementation is reported in three categories: **Completed Work** (core GUI, calendar CRUD, DHT22 on GPIO 4 and reliability, Hong Kong Observatory API and health advice, and related features); **On-going Work** (items in progress or partially integrated); and **Future/Planned Work** (backlog and roadmap).

---

### 2.1 Completed Work

**Core GUI and display.** The main application GUI is implemented in Tkinter (`terminal_gui.py`, `calendar_gui.py`) and targets a 1024×600 touch display. It includes: a top status bar (date and time); a single content area that switches between four views (Home, Controls, Calendar, Weather); swipe-only navigation with an 80 px horizontal threshold and wraparound; and no bottom navigation bar. The window can be run fullscreen at 1024×600; documentation and an HDMI configuration script for the Raspberry Pi are provided for this resolution.

**Home view.** Displays room temperature and humidity from the DHT22 sensor only (no HKO fallback for these values). It shows the next upcoming reminder (event title and date/time range) and hides past events. A prominent EMERGENCY SOS button is provided. Layout uses a grid with consistent spacing and a gap above the SOS section.

**Controls view.** Provides room lights control (Turn On / Turn Off and a brightness slider) and fan control (Turn On / Turn Off and a speed slider). Optional voice controls (Listen / Speak Status) are available when the relevant libraries are installed; they degrade gracefully if not.

**Calendar and events CRUD.** The calendar system is fully implemented: SQLite-backed event storage, categories (e.g. Medical, Medication, Family, Meal, Exercise), start/end date and time, per-event reminder minutes (default 60), and recurrence support. The GUI offers (1) **Today’s Tasks:** list of today’s events with an inline "Add Event" form and click-to-edit; (2) **Calendar (month):** grid with one cell per day, each showing up to 8 coloured dots (one per event, by category) with "+N" for additional events; (3) **Day view:** opened by clicking a date, with the same add/edit/remove behaviour and a "Back to Calendar" return. Event creation and editing are done inline (no separate dialog required for basic use), and the default reminder is 60 minutes before start.

**DHT22 integration and GPIO 4 fix.** The DHT22 is wired to **GPIO 4 (Physical Pin 7)** as specified in `config.config`. The Adafruit DHT22 driver is initialised with `use_pulseio=False` to avoid libgpiod conflicts and GPIO lock on the Raspberry Pi. The sensor polling loop implements retry-on-failure: on a transient read error (e.g. RuntimeError, "full buffer," or checksum), the thread sleeps for one second and retries once before continuing and using the last valid value if needed. This improves reliability without blocking the GUI. The sensor is initialised before any RPi.GPIO-based components in the launcher to prevent pin conflicts.

**Hong Kong Observatory API and health advice.** The weather service integrates with the HKO Open Data API (no API key): current weather (rhrread), 9-day forecast (fnd) for wind and forecast text, and UV index with a safe fallback when data are missing or at night. The Weather view in the GUI includes a district selector, current conditions (temperature, description), wind, UV, and a health advice card (e.g. sun protection, heat stress). Health advice is derived from the same service logic used for recommendations. Room temperature and humidity remain sourced only from the DHT22.

**Shutdown and cleanup.** A global shutdown flag is set in the launcher’s `finally` block. The sensor callback and any periodic GUI updaters check this flag and do not schedule further `root.after()` work. Cleanup order is: stop DHT22 monitoring, then fan cleanup, then lighting cleanup. The fan module re-applies `GPIO.setmode(BCM)` before teardown if necessary so that cleanup succeeds even when RPi.GPIO has been used by lighting.

**Database, configuration, and optional features.** SQLite schema supports calendar events, sensor logs, actuator state, and emergency contacts; migrations allow additive schema updates. Central configuration (`config.config`) and dotenv are used for GPIO pins, MQTT, weather, and Twilio. Optional dependencies (DHT22 libraries, RPi.GPIO, pyttsx3, speech_recognition, Twilio) are imported with graceful degradation: the GUI runs with placeholders or disabled features when libraries are missing.

---

### 2.2 On-going Work

**Emergency services.** The emergency service class and Twilio-based SMS path are implemented with graceful degradation when credentials are missing. On-going work includes: adding an email notification channel for alerts, implementing a GUI for managing multiple emergency contacts (add/edit/remove, test alert), and automated tests for the SOS → SMS/email flow. Optional escalation (e.g. retry or next contact) is under consideration.

**Weather-based automation.** The HKO integration is in place for display and health advice. In progress or planned next: use HKO data to trigger automatic actions (e.g. rain reminders, heat warnings), add a multi-day forecast panel in the GUI, and temperature-based fan automation (e.g. when room plus outdoor temperature exceed a threshold).

**Testing and documentation.** System-level tests and calendar-specific tests exist; expansion of automated tests for the full GUI flow, swipe behaviour, and emergency workflow is on-going. User-facing documentation and deployment notes (e.g. HDMI setup, GPIO wiring) are being refined.

---

### 2.3 Future / Planned Work

**Mobile application.** A React Native mobile app is planned for remote monitoring and control. The calendar API and MQTT sync service are already prepared; the app would consume these for real-time sensor data, lighting/fan control, and calendar management, with an elderly-friendly UI and push notifications for reminders and alerts.

**Medicine package camera recognition.** A future feature will use a camera (Pi or USB) to capture a medicine package label, run OCR to extract dosage instructions (portion per intake, intakes per day, interval between intakes), and automatically create calendar reminder events (Medication category). The flow will include an elderly-friendly confirmation step and optional editing in the Calendar view; fallback to manual event creation if parsing fails.

**Advanced features.** Planned enhancements include: voice assistant integration (e.g. Google Assistant or Alexa) alongside existing pyttsx3/speech; simple behaviour or ML-based patterns for reminders or anomaly detection; time- and sensor-based automation rules; optional energy monitoring for lights and fan; and multi-room support with multiple sensors and room-specific displays.

**Hardware expansion.** Potential additions include PIR motion sensors, air quality (e.g. PM2.5/CO2), door/window contacts, optional cameras for remote monitoring (with privacy-by-design), smart door locks or doorbells, and smart outlets for plug load control.

**Security and authentication.** Planned work includes JWT (or equivalent) for API/mobile access, optional PIN or biometric for the local GUI, role-based access, encryption of sensitive data at rest, TLS and authentication for MQTT, and rate limiting and validation for calendar and control APIs.

---

## 3. Preliminary Results and Discussion

Preliminary results are discussed in terms of **system stability**, **sensor polling reliability** (including retry logic and GUI behaviour under failure), and **interface responsiveness** (swipe and view switching, display refresh).

---

### 3.1 System Stability

The system is designed to run continuously on a Raspberry Pi 4 with a single exit path: closing the GUI triggers a single cleanup sequence. The global shutdown flag ensures that background threads (sensor, notification loop) and deferred GUI updates (`root.after()`) stop scheduling new work once teardown has started. Cleanup order—sensor stop, then fan, then lighting—prevents use-after-free of GPIO and avoids exceptions during shutdown. In testing, repeated start/stop cycles and normal operation over extended runs have not shown resource leaks or GPIO conflicts when the documented initialisation and cleanup order is followed.

Optional dependencies are handled so that missing hardware or libraries (e.g. DHT22, RPi.GPIO, Twilio, pyttsx3) do not crash the application: the GUI starts with placeholders or disabled features and logs clear warnings. This supports development on non-Pi environments and more robust deployment when some components are unavailable.

[SPACE FOR FIGURE: Table or short log excerpt showing successful startup sequence (DHT22 init, lighting, fan, GUI) and clean shutdown (sensor stopped, fan cleaned, lighting cleaned) with no errors.]

---

### 3.2 Sensor Polling Reliability and Retry Logic

The DHT22 is known for occasional read failures (e.g. timing-related "full buffer" or checksum errors). To improve reliability without blocking the UI, the monitor thread uses a **single retry**: on a failed read, the thread sleeps for one second and attempts one more read before continuing. Successful readings are passed to the callback (e.g. GUI update, database); on repeated failure, the last valid value can be retained so the display does not blank. Errors are logged at debug level for transient issues and at warning level when appropriate.

Using **use_pulseio=False** in the Adafruit DHT22 constructor avoids the libgpiod-based pulse capture path that can leave GPIO 4 in a locked state on some Raspberry Pi setups, especially when other code (e.g. RPi.GPIO for lighting or fan) is used. With this setting and the fixed pin (GPIO 4) and initialisation order (DHT22 before RPi.GPIO components), sensor and actuators have been observed to coexist without "Unable to set line to input" or similar errors in testing.

[SPACE FOR FIGURE: Time-series or table of DHT22 read success/failure over a 10–30 minute run, showing retries and success rate; optional comparison with use_pulseio=True vs False if available.]

---

### 3.3 Interface Responsiveness

Swipe navigation is implemented with a low computational footprint: only two events (pointer down and up) and a small amount of arithmetic. The 80 px horizontal threshold reduces accidental view changes from small touches or scroll-like gestures. Binding on both the content frame and the root allows swipes to be detected in empty areas of the screen; excluding Button, Entry, Text, Canvas, and Combobox from starting a swipe prevents conflicts with taps and text input. In use, view switches occur immediately when a valid swipe is detected, with no perceptible delay.

The GUI is updated from the main thread: sensor callbacks do not touch widgets directly but schedule updates via `root.after()`, avoiding threading-related crashes or flicker. Calendar and weather views refresh when the user changes date or district or when data are reloaded; the month grid and event lists are built from the current dataset without blocking the main loop. On a Raspberry Pi 4 at 1024×600, the interface remains responsive during normal operation (sensor updates every few seconds, occasional calendar/weather refreshes).

[SPACE FOR FIGURE: Screenshot or short video stills of the four views (Home, Controls, Calendar, Weather) with annotations on swipe direction and response; optional timing diagram of touch event → view switch.]

---

## 4. Conclusion and Future Work

**Conclusion.** The Elderly Home Automation System has reached a stage where core functionality is in place and suitable for single-room deployment and interim evaluation. The **methodology** is grounded in a clear hardware architecture (DHT22 on GPIO 4, lighting and fan on defined pins, 1024×600 display), a modular software architecture (sensor, actuators, calendar, weather, emergency services, central config and DB), and an elderly-oriented UI/UX with swipe-only navigation and no bottom navigation bar. **Implementation** has delivered a working GUI (Home, Controls, Calendar, Weather), full calendar and events CRUD with coloured dots and inline add/edit, integration with the Hong Kong Observatory API and health advice, DHT22 on GPIO 4 with retry logic and `use_pulseio=False`, and orderly shutdown and cleanup. **Preliminary results** indicate stable operation, improved sensor reliability with the adopted retry and pin strategy, and a responsive touch interface.

**Next-stage milestones.** The following are proposed as concrete milestones for the next phase of the project:

1. **Emergency channel and UI.** Complete the email notification channel for emergency alerts and implement the GUI for managing multiple emergency contacts (add/edit/remove, test alert), followed by automated tests for the SOS workflow.
2. **Weather automation and forecast.** Implement at least one weather-based automatic action (e.g. rain or heat warning) and add a multi-day forecast display in the Weather view; optionally, introduce temperature-based fan automation using room and HKO outdoor data.
3. **Mobile companion app.** Deliver a first version of the React Native mobile app with MQTT-based sync for sensor data and calendar, remote control of lighting and fan, and push notifications for reminders.
4. **Medicine package recognition (pilot).** Implement a minimal pipeline: capture image from camera, run OCR (e.g. Tesseract or cloud API), parse portion and frequency, and create one or more Medication events with user confirmation; document accuracy and failure modes for future refinement.
5. **Security and robustness.** Introduce authentication (e.g. JWT) for the calendar/control API and TLS for MQTT where used; add rate limiting and input validation on external-facing endpoints.

These milestones extend the system’s usefulness (mobile, medication reminders, weather-based automation), strengthen safety and emergency handling, and improve security and maintainability for a potential final deployment or follow-on project.

---

*Document generated for the Elderly Home Automation System Final Year Project Interim Report. Placeholders are provided for figures; insert diagrams, screenshots, or tables as indicated.*
