"""
Terminal GUI for Elderly Home Automation System
Touch-friendly interface with large buttons and voice features
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import time
import logging
import sys
import subprocess
from datetime import datetime
from typing import Dict, Optional, Callable

# Import Hong Kong time utility
try:
    from utils.time_utils import get_hong_kong_time_naive as get_now
except ImportError:
    # Fallback if time_utils not available
    get_now = datetime.now

# Optional voice imports
try:
    import pyttsx3
    PYTTSX3_AVAILABLE = True
except ImportError:
    PYTTSX3_AVAILABLE = False
    pyttsx3 = None

try:
    import speech_recognition as sr
    SPEECH_RECOGNITION_AVAILABLE = True
except ImportError:
    SPEECH_RECOGNITION_AVAILABLE = False
    sr = None

# Configure logging before using logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Warn if voice libraries are not available
if not PYTTSX3_AVAILABLE:
    logger.warning("pyttsx3 not installed. Voice synthesis features will be disabled.")
if not SPEECH_RECOGNITION_AVAILABLE:
    logger.warning("speech_recognition not installed. Voice recognition features will be disabled.")

try:
    from config.config import GUI_CONFIG, VOICE_CONFIG
except ImportError:
    GUI_CONFIG = {'FONT_SIZE_LARGE': 16, 'FONT_SIZE_MEDIUM': 12, 'FONT_SIZE_SMALL': 10,
                  'BUTTON_WIDTH': 20, 'BUTTON_HEIGHT': 3}
    VOICE_CONFIG = {'VOICE_RATE': 150, 'VOICE_VOLUME': 0.8, 'LISTENING_TIMEOUT': 5, 'LANGUAGE': 'en-US'}
    logger.warning("Config not available. Using defaults.")

# Calendar imports
try:
    from utils.calendar_service import CalendarService
    from utils.notification_service import NotificationService
    from gui.calendar_gui import CalendarGUI
    from database.migrate_calendar_schema import migrate_calendar_schema
    CALENDAR_AVAILABLE = True
except ImportError as e:
    CALENDAR_AVAILABLE = False
    logger = logging.getLogger(__name__)
    logger.warning("Calendar modules not available (%s) - calendar features disabled", e)

# Weather (HKO) import
try:
    from utils.weather_service import WeatherService
    WEATHER_AVAILABLE = True
except ImportError:
    WEATHER_AVAILABLE = False
    WeatherService = None

# Virtual on-screen keyboard for the touch display (no physical keyboard).
try:
    from gui.virtual_keyboard import enable_virtual_keyboard
    VIRTUAL_KEYBOARD_AVAILABLE = True
except ImportError as e:
    VIRTUAL_KEYBOARD_AVAILABLE = False
    enable_virtual_keyboard = None  # type: ignore[assignment]
    logger.warning("Virtual keyboard module not available (%s) - "
                   "on-screen keyboard disabled", e)

class TerminalGUI:
    def __init__(self, system_callback: Optional[Callable] = None,
                 calendar_service: Optional[CalendarService] = None,
                 notification_service: Optional[NotificationService] = None):
        """
        Initialize terminal GUI
        
        Args:
            system_callback: Function to call for system operations
            calendar_service: Optional CalendarService instance (will create if not provided and available)
            notification_service: Optional NotificationService instance (will create if not provided and available)
        """
        self.system_callback = system_callback
        self.root = None
        self.current_temperature = 0
        self.current_humidity = 0
        self._sensor_data_received = False
        self.lighting_status = {'main': False}
        self.fan_status = {'enabled': False, 'speed': 0}
        # When True, pause background GUI work (clock, sensor labels, weather refresh) during medication OCR preview.
        self._medication_capture_active = False
        # Swipe gesture tracking for view navigation
        self._swipe_start_x = None
        self._swipe_start_y = None
        self._current_view_index = 0  # 0=Home, 1=Controls, 2=Calendar, 3=Weather
        self._view_order = ['home', 'controls', 'calendar', 'weather']
        
        # Configure logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize calendar components (if available)
        self.calendar_service = calendar_service
        self.calendar_gui = None
        self.notification_service = notification_service
        
        # Use local variable to avoid UnboundLocalError (CALENDAR_AVAILABLE is assigned later in this method)
        calendar_available = CALENDAR_AVAILABLE
        if calendar_available:
            try:
                # Run migration
                migrate_calendar_schema()
                
                # Initialize calendar service if not provided
                if not self.calendar_service:
                    self.calendar_service = CalendarService(user_id='default_user')
                
                # Initialize calendar GUI
                self.calendar_gui = CalendarGUI(
                    self.calendar_service,
                    voice_callback=self._speak_text,
                    medication_capture_pause_callback=self._set_medication_capture_active,
                )
                
                # Initialize notification service if not provided
                if not self.notification_service:
                    self.notification_service = NotificationService(
                        calendar_service=self.calendar_service,
                        voice_callback=self._speak_text,
                        gui_callback=self._handle_calendar_notification
                    )
                    self.notification_service.start()
                
                self.logger.info("Calendar and notification services initialized")
            except Exception as e:
                self.logger.error(f"Failed to initialize calendar: {e}", exc_info=True)
                calendar_available = False
        
        # Initialize weather service (HKO) if available
        self.weather_service = None
        self._weather_view_active = False
        if WEATHER_AVAILABLE and WeatherService:
            try:
                self.weather_service = WeatherService(
                    weather_callback=self._on_weather_update,
                    district=GUI_CONFIG.get('WEATHER_DISTRICT', 'Kwun Tong')
                )
                self.weather_service.start_monitoring(update_interval=300)
                self.logger.info("Weather service (HKO) initialized")
            except Exception as e:
                self.logger.error(f"Failed to initialize weather service: {e}", exc_info=True)
                self.weather_service = None
        
        # Initialize voice engine
        self.voice_engine = None
        self.voice_recognizer = None
        self._initialize_voice()
        
        # Create GUI
        self._create_gui()
    
    def _initialize_voice(self):
        """Initialize voice synthesis and recognition"""
        self.voice_engine = None
        self.voice_recognizer = None
        
        try:
            if PYTTSX3_AVAILABLE:
                self.voice_engine = pyttsx3.init()
                self.voice_engine.setProperty('rate', VOICE_CONFIG['VOICE_RATE'])
                self.voice_engine.setProperty('volume', VOICE_CONFIG['VOICE_VOLUME'])
                self.logger.info("Voice synthesis initialized")
            else:
                self.logger.warning("pyttsx3 not available - voice synthesis disabled")
            
            # Initialize speech recognition
            if SPEECH_RECOGNITION_AVAILABLE:
                self.voice_recognizer = sr.Recognizer()
                self.voice_recognizer.energy_threshold = 300
                self.voice_recognizer.dynamic_energy_threshold = True
                self.logger.info("Voice recognition initialized")
            else:
                self.logger.warning("speech_recognition not available - voice recognition disabled")
            
            if self.voice_engine or self.voice_recognizer:
                self.logger.info("Voice system initialized (partial)")
        except Exception as e:
            self.logger.error(f"Error initializing voice system: {e}")
    
    def _create_gui(self):
        """Create the main GUI with modern tabbed interface"""
        self.root = tk.Tk()
        self.root.title(GUI_CONFIG.get('WINDOW_TITLE', 'Home Automation System'))
        self.root.geometry(GUI_CONFIG.get('WINDOW_SIZE', '1024x600'))

        # Touch display: no physical keyboard. Attach an in-app virtual
        # keyboard so any Entry / Spinbox in the calendar event forms or
        # the medication confirmation dialog automatically opens an
        # on-screen keyboard when tapped.
        if VIRTUAL_KEYBOARD_AVAILABLE and enable_virtual_keyboard is not None:
            try:
                enable_virtual_keyboard(self.root)
            except Exception as e:
                self.logger.warning(
                    "Failed to enable virtual keyboard: %s", e
                )
        
        # Modern dark theme color palette
        self.colors = {
            'bg': '#2C3E50',        # Dark Blue-Grey background
            'card': '#34495E',      # Lighter Blue-Grey for cards
            'text': '#ECF0F1',      # Off-White text
            'accent': '#3498DB',    # Bright Blue
            'danger': '#E74C3C',    # Red for SOS
            'success': '#2ECC71',   # Green
            'warning': '#F1C40F'    # Amber/Yellow
        }
        
        # Configure root background
        self.root.configure(bg=self.colors['bg'])
        
        # Make window fullscreen for touch display
        self.root.attributes('-fullscreen', True)
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        
        # Create main container
        self.main_container = ttk.Frame(self.root)
        self.main_container.pack(fill='both', expand=True)
        
        # Create status bar (top)
        self._create_status_bar()
        
        # Create content area (middle - switchable views)
        self.content_frame = ttk.Frame(self.main_container)
        self.content_frame.pack(fill='both', expand=True, padx=10, pady=10)
        
        # Configure styles
        self._configure_styles()
    
        # Initialize swipe gesture support
        self._setup_swipe_gestures()
        
        # Initialize default view (Home)
        # show_home_view() creates and stores temp_label, humidity_label, next_event_label, next_event_time_label
        self.show_home_view()
    
    def _create_status_bar(self):
        """Create status bar at top with date, time, and a small power
        button on the far right that exits the app and shuts down the
        Pi (with a confirmation dialog)."""
        status_frame = ttk.Frame(self.main_container)
        status_frame.pack(fill='x', side='top', pady=(5, 0))

        # Date display (left)
        self.date_label = ttk.Label(
            status_frame,
            text=get_now().strftime("%A, %b %d"),
            font=('Helvetica', 20, 'bold'),
            style='Status.TLabel'
        )
        self.date_label.pack(side='left', padx=20)

        # Power / Shut Down button (far right). Deliberately small and
        # placed away from any primary interaction to make accidental
        # taps unlikely; the confirmation dialog provides a second line
        # of defence.
        self.shutdown_btn = tk.Button(
            status_frame,
            text="\u23FB  Shut Down",  # U+23FB POWER SYMBOL
            command=self._trigger_shutdown,
            font=('Helvetica', 11, 'bold'),
            bg='#34495E',
            fg='white',
            activebackground='#E74C3C',
            activeforeground='white',
            bd=0,
            padx=12,
            pady=4,
            cursor='hand2',
        )
        self.shutdown_btn.pack(side='right', padx=(0, 12))

        # Time display (right of date, left of shutdown button)
        self.time_label = ttk.Label(
            status_frame,
            text="12:00 PM",
            font=('Helvetica', 20, 'bold'),
            style='Status.TLabel'
        )
        self.time_label.pack(side='right', padx=20)

        # Update time display
        self._update_time()
    
    def clear_content(self):
        """Clear content frame for view switching"""
        for widget in self.content_frame.winfo_children():
            widget.destroy()
    
    def _setup_swipe_gestures(self):
        """Setup swipe gesture handlers for view navigation (swipe left/right to change views)"""
        def on_swipe_start(event):
            # Only track swipe if not clicking on a button or interactive element
            widget = event.widget
            widget_type = widget.winfo_class()
            # Skip if clicking on Button, Entry, Text, Canvas, etc.
            if widget_type in ('Button', 'Entry', 'Text', 'Canvas', 'TCombobox', 'TSpinbox'):
                return
            self._swipe_start_x = event.x_root
            self._swipe_start_y = event.y_root
        
        def on_swipe_end(event):
            if self._swipe_start_x is None:
                return
            
            dx = event.x_root - self._swipe_start_x
            dy = event.y_root - self._swipe_start_y
            
            # Require horizontal swipe (more horizontal than vertical) and minimum distance
            # Minimum 80px horizontal swipe to avoid accidental triggers
            if abs(dx) > abs(dy) and abs(dx) > 80:
                if dx > 0:
                    # Swipe right: go to previous view
                    self._navigate_view(-1)
                else:
                    # Swipe left: go to next view
                    self._navigate_view(1)
            
            self._swipe_start_x = None
            self._swipe_start_y = None
        
        # Bind swipe gestures to content frame (swipe on empty areas to navigate)
        self.content_frame.bind('<Button-1>', on_swipe_start)
        self.content_frame.bind('<ButtonRelease-1>', on_swipe_end)
        # Also bind to root for full-screen swipe support
        self.root.bind('<Button-1>', on_swipe_start)
        self.root.bind('<ButtonRelease-1>', on_swipe_end)
    
    def _navigate_view(self, direction):
        """Navigate to next/previous view based on swipe direction"""
        new_index = self._current_view_index + direction
        if new_index < 0:
            new_index = len(self._view_order) - 1
        elif new_index >= len(self._view_order):
            new_index = 0
        
        self._current_view_index = new_index
        view_name = self._view_order[new_index]
        
        if view_name == 'home':
            self.show_home_view()
        elif view_name == 'controls':
            self.show_controls_view()
        elif view_name == 'calendar':
            self.show_calendar_view()
        elif view_name == 'weather':
            self.show_weather_view()
    
    def show_home_view(self):
        """Show Home dashboard view (Glance view)"""
        self._weather_view_active = False
        self._current_view_index = 0
        self.clear_content()
        
        # Configure grid for 2 columns
        self.content_frame.columnconfigure(0, weight=1)
        self.content_frame.columnconfigure(1, weight=1)
        
        # Card 1: Sensor Data (Temperature/Humidity) - same row height as SOS, fixed card size
        sensor_card = ttk.Frame(self.content_frame, style='Card.TFrame')
        sensor_card.grid(row=0, column=0, sticky='nsew', padx=10, pady=5)
        
        ttk.Label(
            sensor_card, 
            text="Room Temperature", 
            style='Card.TLabel', 
            font=('Helvetica', 20, 'bold')
        ).pack(pady=(8, 3))
        
        self.temp_label = ttk.Label(
            sensor_card, 
            text="--°C", 
            style='Card.TLabel', 
            font=('Helvetica', 20, 'bold'), 
            foreground=self.colors['accent']
        )
        self.temp_label.pack()
        
        self.humidity_label = ttk.Label(
            sensor_card, 
            text="Humidity: --%", 
            style='Card.TLabel', 
            font=('Helvetica', 20, 'bold'),
            foreground=self.colors['accent']
        )
        self.humidity_label.pack(pady=2)
        
        # Restore last sensor values when (re)showing Home so data is visible
        if self._sensor_data_received:
            self.temp_label.config(text=f"{self.current_temperature:.1f}°C")
            self.humidity_label.config(text=f"Humidity: {self.current_humidity:.0f}%")
        
        # Card 2: Next Event - same row height as SOS, fixed card size
        event_card = ttk.Frame(self.content_frame, style='Card.TFrame')
        event_card.grid(row=0, column=1, sticky='nsew', padx=10, pady=5)
        
        ttk.Label(
            event_card, 
            text="Next Reminder", 
            style='Card.TLabel', 
            font=('Helvetica', 20, 'bold')
        ).pack(pady=(8, 3))
        
        self.next_event_label = ttk.Label(
            event_card, 
            text="No upcoming events", 
            style='Card.TLabel', 
            font=('Helvetica', 20, 'bold'), 
            foreground=self.colors['warning']
        )
        self.next_event_label.pack()
        
        self.next_event_time_label = ttk.Label(
            event_card, 
            text="--:--", 
            style='Card.TLabel', 
            font=('Helvetica', 20)
        )
        self.next_event_time_label.pack(pady=2)
        
        # Update next event if calendar available
        self._update_next_event()
        
        # SOS Button (spans both columns, prominent)
        sos_btn = tk.Button(
            self.content_frame, 
            text="EMERGENCY SOS", 
            bg=self.colors['danger'], 
            fg='white', 
            font=('Arial', 40, 'bold'),
            height=2,
            command=self._trigger_sos,
            relief='flat',
            activebackground='#C0392B'
        )
        sos_btn.grid(row=1, column=0, columnspan=2, sticky='nsew', padx=10, pady=(14, 8))
        
        # Row 0 and 1 share space so cards are similar height to SOS; gap between cards and SOS
        self.content_frame.rowconfigure(0, weight=1)
        self.content_frame.rowconfigure(1, weight=1)
    
    def show_controls_view(self):
        """Show Controls view (Lighting and Fan)"""
        self._weather_view_active = False
        self._current_view_index = 1
        self.clear_content()
        
        # Light Control Card
        light_card = ttk.Frame(self.content_frame, style='Card.TFrame')
        light_card.pack(fill='x', pady=5, padx=10)
        
        light_header = ttk.Frame(light_card, style='Card.TFrame')
        light_header.pack(fill='x', padx=20, pady=(10, 6))
        
        ttk.Label(
            light_header, 
            text="Room Lights", 
            style='Card.TLabel', 
            font=('Helvetica', 14, 'bold')
        ).pack(side='left')
        
        # Light control buttons (Turn On / Turn Off)
        light_control_frame = ttk.Frame(light_card, style='Card.TFrame')
        light_control_frame.pack(fill='x', padx=20, pady=(0, 5))
        
        self.light_on_button = tk.Button(
            light_control_frame,
            text="Turn On",
            bg=self.colors['success'],
            fg='white',
            font=('Arial', 11, 'bold'),
            width=10,
            height=1,
            command=self._turn_all_lights_on,
            relief='flat',
            activebackground='#27AE60'
        )
        self.light_on_button.pack(side='left', padx=5)
        
        self.light_off_button = tk.Button(
            light_control_frame,
            text="Turn Off",
            bg=self.colors['danger'],
            fg='white',
            font=('Arial', 11, 'bold'),
            width=10,
            height=1,
            command=self._turn_all_lights_off,
            relief='flat',
            activebackground='#C0392B'
        )
        self.light_off_button.pack(side='left', padx=5)
        self._update_light_buttons()
        
        # Brightness control
        brightness_frame = ttk.Frame(light_card, style='Card.TFrame')
        brightness_frame.pack(fill='x', padx=20, pady=(6, 10))
        
        ttk.Label(
            brightness_frame, 
            text="Brightness:", 
            style='Card.TLabel', 
            font=('Helvetica', 14)
        ).pack(side='left')
        
        self.brightness_var = tk.IntVar(value=50)
        self.brightness_scale = ttk.Scale(
            brightness_frame,
            from_=0,
            to=100,
            orient='horizontal',
            variable=self.brightness_var,
            command=self._change_brightness,
            length=300
        )
        self.brightness_scale.pack(side='right', fill='x', expand=True, padx=10)
        
        # Fan Control Card
        fan_card = ttk.Frame(self.content_frame, style='Card.TFrame')
        fan_card.pack(fill='x', pady=5, padx=10)
        
        fan_header = ttk.Frame(fan_card, style='Card.TFrame')
        fan_header.pack(fill='x', padx=20, pady=(10, 6))
        
        ttk.Label(
            fan_header, 
            text="Fan Speed", 
            style='Card.TLabel', 
            font=('Helvetica', 14, 'bold')
        ).pack(side='left')
        
        # Fan status
        self.fan_status_label = ttk.Label(
            fan_header, 
            text="Off", 
            style='Card.TLabel', 
            font=('Helvetica', 12, 'bold')
        )
        self.fan_status_label.pack(side='right')
        self._update_fan_display()
        
        # Fan control buttons
        fan_control_frame = ttk.Frame(fan_card, style='Card.TFrame')
        fan_control_frame.pack(fill='x', padx=20, pady=(5, 5))
        
        self.fan_on_button = tk.Button(
            fan_control_frame,
            text="Turn On",
            bg=self.colors['success'],
            fg='white',
            font=('Arial', 11, 'bold'),
            width=10,
            height=1,
            command=self._turn_fan_on,
            relief='flat',
            activebackground='#27AE60'
        )
        self.fan_on_button.pack(side='left', padx=5)
        
        self.fan_off_button = tk.Button(
            fan_control_frame,
            text="Turn Off",
            bg=self.colors['danger'],
            fg='white',
            font=('Arial', 11, 'bold'),
            width=10,
            height=1,
            command=self._turn_fan_off,
            relief='flat',
            activebackground='#C0392B'
        )
        self.fan_off_button.pack(side='left', padx=5)
        
        # Speed control
        speed_frame = ttk.Frame(fan_card, style='Card.TFrame')
        speed_frame.pack(fill='x', padx=20, pady=(6, 10))
        
        ttk.Label(
            speed_frame, 
            text="Speed:", 
            style='Card.TLabel', 
            font=('Helvetica', 14)
        ).pack(side='left')
        
        self.speed_var = tk.IntVar(value=50)
        self.speed_scale = ttk.Scale(
            speed_frame,
            from_=0,
            to=100,
            orient='horizontal',
            variable=self.speed_var,
            command=self._change_fan_speed,
            length=300
        )
        self.speed_scale.pack(side='right', fill='x', expand=True, padx=10)
        
        # Voice Control Card (optional, smaller)
        if PYTTSX3_AVAILABLE or SPEECH_RECOGNITION_AVAILABLE:
            voice_card = ttk.Frame(self.content_frame, style='Card.TFrame')
            voice_card.pack(fill='x', pady=5, padx=10)
            
            voice_frame = ttk.Frame(voice_card, style='Card.TFrame')
            voice_frame.pack(fill='x', padx=20, pady=8)
            
            ttk.Label(
                voice_frame, 
                text="Voice Control", 
                style='Card.TLabel', 
                font=('Helvetica', 16, 'bold')
            ).pack(side='left')
            
            voice_buttons = ttk.Frame(voice_card, style='Card.TFrame')
            voice_buttons.pack(fill='x', padx=20, pady=(0, 8))
            
            if SPEECH_RECOGNITION_AVAILABLE:
                self.listen_button = tk.Button(
                    voice_buttons,
                    text="Listen",
                    bg=self.colors['accent'],
                    fg='white',
                    font=('Arial', 11),
                    width=10,
                    height=1,
                    command=self._start_voice_recognition,
                    relief='flat',
                    activebackground='#2980B9'
                )
                self.listen_button.pack(side='left', padx=5)
        
            if PYTTSX3_AVAILABLE:
                self.speak_button = tk.Button(
                    voice_buttons,
                    text="Speak Status",
                    bg=self.colors['warning'],
                    fg='white',
                    font=('Arial', 11),
                    width=12,
                    height=1,
                    command=self._speak_status,
                    relief='flat',
                    activebackground='#D4AC0D'
                )
                self.speak_button.pack(side='left', padx=5)
        
            self.voice_status_label = ttk.Label(
                voice_buttons,
                text="Ready",
                style='Card.TLabel',
                font=('Helvetica', 12)
            )
            self.voice_status_label.pack(side='right', padx=10)
    
    def show_calendar_view(self):
        """Show Calendar view (Today's Tasks and Monthly Calendar)"""
        self._weather_view_active = False
        self._current_view_index = 2
        self.clear_content()
        
        calendar_available = CALENDAR_AVAILABLE
        if calendar_available and self.calendar_gui:
            try:
                # Create notebook for tabs (Today's Tasks and Calendar)
                calendar_notebook = ttk.Notebook(self.content_frame)
                calendar_notebook.pack(fill='both', expand=True, padx=4, pady=4)
                
                # Today's Tasks tab
                today_frame = self.calendar_gui.create_todays_task_view(calendar_notebook)
                calendar_notebook.add(today_frame, text="Today's Tasks")
                
                # Calendar Month view tab
                month_frame = self.calendar_gui.create_calendar_month_view(calendar_notebook)
                calendar_notebook.add(month_frame, text="Calendar")
                
                # Store reference for refresh
                self.calendar_notebook = calendar_notebook
                
            except Exception as e:
                self.logger.error(f"Error creating calendar view: {e}", exc_info=True)
                # Fallback: show message
                error_label = ttk.Label(
                    self.content_frame,
                    text="Calendar not available",
                    style='Card.TLabel',
                    font=('Helvetica', 18)
                )
                error_label.pack(expand=True)
        else:
            # Calendar not available
            no_cal_label = ttk.Label(
                self.content_frame,
                text="Calendar features not available",
                style='Card.TLabel',
                font=('Helvetica', 18)
            )
            no_cal_label.pack(expand=True)
    
    def show_weather_view(self):
        """Show Weather view (HKO current weather, details, health advice)"""
        self.clear_content()
        self._weather_view_active = True
        self._current_view_index = 3
        
        if not WEATHER_AVAILABLE or not self.weather_service:
            no_weather_label = ttk.Label(
                self.content_frame,
                text="Weather (HKO) not available",
                style='Card.TLabel',
                font=('Helvetica', 18)
            )
            no_weather_label.pack(expand=True)
            return
        
        # Top: title and district selector
        header = ttk.Frame(self.content_frame, style='Card.TFrame')
        header.pack(fill='x', pady=(0, 5))
        ttk.Label(
            header,
            text="Hong Kong Observatory Weather",
            style='Card.TLabel',
            font=('Helvetica', 16, 'bold')
        ).pack(pady=(8, 5))
        district_frame = ttk.Frame(header, style='Card.TFrame')
        district_frame.pack(fill='x', pady=(0, 8))
        ttk.Label(
            district_frame,
            text="District:",
            style='Card.TLabel',
            font=('Helvetica', 12)
        ).pack(side='left', padx=(0, 10))
        self.weather_district_var = tk.StringVar(value=self.weather_service.district)
        weather_districts = ["Kwun Tong", "Central", "Tsim Sha Tsui", "Mong Kok", "Causeway Bay"]
        self.weather_district_combo = ttk.Combobox(
            district_frame,
            textvariable=self.weather_district_var,
            values=weather_districts,
            state='readonly',
            width=18,
            font=('Helvetica', 12)
        )
        self.weather_district_combo.pack(side='left')
        self.weather_district_combo.bind('<<ComboboxSelected>>', self._on_weather_district_change)
        
        # Card: Current temperature and condition (description can wrap to full width)
        temp_card = ttk.Frame(self.content_frame, style='Card.TFrame')
        temp_card.pack(fill='x', pady=5, padx=10)
        ttk.Label(
            temp_card,
            text="Current conditions",
            style='Card.TLabel',
            font=('Helvetica', 11)
        ).pack(pady=(10, 4))
        self.weather_temp_label = ttk.Label(
            temp_card,
            text="--°C",
            style='Card.TLabel',
            font=('Helvetica', 28, 'bold'),
            foreground=self.colors['accent']
        )
        self.weather_temp_label.pack()
        self.weather_condition_label = ttk.Label(
            temp_card,
            text="Loading...",
            style='Card.TLabel',
            font=('Helvetica', 12),
            wraplength=750,
            justify='left'
        )
        self.weather_condition_label.pack(pady=(6, 10), fill='x', expand=True)
        
        # Card: Details (Humidity, Wind, UV)
        details_card = ttk.Frame(self.content_frame, style='Card.TFrame')
        details_card.pack(fill='x', pady=5, padx=10)
        ttk.Label(
            details_card,
            text="Details",
            style='Card.TLabel',
            font=('Helvetica', 11)
        ).pack(pady=(8, 5))
        details_grid = ttk.Frame(details_card, style='Card.TFrame')
        details_grid.pack(fill='x', padx=20, pady=(0, 8))
        ttk.Label(details_grid, text="Humidity:", style='Card.TLabel', font=('Helvetica', 12)).grid(row=0, column=0, sticky='w', padx=(0, 20), pady=5)
        self.weather_humidity_label = ttk.Label(details_grid, text="--%", style='Card.TLabel', font=('Helvetica', 12, 'bold'))
        self.weather_humidity_label.grid(row=0, column=1, sticky='w', pady=5)
        ttk.Label(details_grid, text="Wind:", style='Card.TLabel', font=('Helvetica', 12)).grid(row=1, column=0, sticky='w', padx=(0, 20), pady=5)
        self.weather_wind_label = ttk.Label(details_grid, text="--", style='Card.TLabel', font=('Helvetica', 12, 'bold'))
        self.weather_wind_label.grid(row=1, column=1, sticky='w', pady=5)
        ttk.Label(details_grid, text="UV Index:", style='Card.TLabel', font=('Helvetica', 12)).grid(row=2, column=0, sticky='w', padx=(0, 20), pady=5)
        self.weather_uv_label = ttk.Label(details_grid, text="--", style='Card.TLabel', font=('Helvetica', 12, 'bold'))
        self.weather_uv_label.grid(row=2, column=1, sticky='w', pady=5)
        
        # Card: Health advice - height wraps to content
        advice_card = ttk.Frame(self.content_frame, style='Card.TFrame')
        advice_card.pack(fill='x', pady=5, padx=10)
        ttk.Label(
            advice_card,
            text="Health advice",
            style='Card.TLabel',
            font=('Helvetica', 11)
        ).pack(pady=(8, 4))
        self.weather_advice_label = ttk.Label(
            advice_card,
            text="Loading...",
            style='Card.TLabel',
            font=('Helvetica', 12),
            foreground=self.colors['warning'],
            wraplength=700,
            justify='left'
        )
        self.weather_advice_label.pack(anchor='w', fill='both', expand=True, padx=20, pady=(0, 8))
        
        # Bottom: status and refresh
        weather_footer = ttk.Frame(self.content_frame, style='Card.TFrame')
        weather_footer.pack(fill='x', pady=5)
        self.weather_status_label = ttk.Label(
            weather_footer,
            text="Loading...",
            style='Card.TLabel',
            font=('Helvetica', 10)
        )
        self.weather_status_label.pack(side='left', padx=10)
        refresh_btn = tk.Button(
            weather_footer,
            text="Refresh",
            bg=self.colors['accent'],
            fg='white',
            font=('Arial', 11, 'bold'),
            width=12,
            height=1,
            command=self._weather_refresh,
            relief='flat',
            activebackground='#2980B9'
        )
        refresh_btn.pack(side='right', padx=10)
        
        self._update_weather_view()
    
    def _on_weather_update(self, weather_data):
        """Callback from WeatherService (runs in background); schedule GUI update on main thread."""
        if getattr(self, "_medication_capture_active", False):
            return
        if self.root and self._weather_view_active:
            self.root.after(0, self._update_weather_view)
    
    def _update_weather_view(self):
        """Update weather view labels from weather service (main thread)."""
        if getattr(self, "_medication_capture_active", False):
            return
        if not self._weather_view_active or not self.weather_service:
            return
        try:
            weather_data = self.weather_service.get_current_weather()
            if weather_data:
                temp = weather_data.get('temperature')
                if temp is not None:
                    self.weather_temp_label.config(text=f"{temp:.1f}°C")
                else:
                    self.weather_temp_label.config(text="N/A")
                self.weather_condition_label.config(text=weather_data.get('weather_condition', 'Unknown'))
                humidity = weather_data.get('humidity')
                if humidity is not None:
                    self.weather_humidity_label.config(text=f"{humidity:.0f}%")
                else:
                    self.weather_humidity_label.config(text="N/A")
                wind_desc = weather_data.get('wind_desc') or weather_data.get('wind_speed')
                if wind_desc and isinstance(wind_desc, str):
                    self.weather_wind_label.config(text=wind_desc)
                elif isinstance(wind_desc, (int, float)):
                    self.weather_wind_label.config(text=f"{wind_desc} km/h")
                else:
                    self.weather_wind_label.config(text="N/A")
            uv_data = self.weather_service.get_uv_index()
            if uv_data:
                uv_index = uv_data.get('index', 0)
                uv_level = uv_data.get('level', 'Low (Night)')
                self.weather_uv_label.config(text=f"{uv_index} ({uv_level})")
            else:
                self.weather_uv_label.config(text="0 (Low (Night))")
            advice = self.weather_service.generate_health_advice()
            self.weather_advice_label.config(text=advice)
            if self.weather_service.last_update:
                self.weather_status_label.config(
                    text=f"Updated {self.weather_service.last_update.strftime('%H:%M:%S')} | {self.weather_service.district}"
                )
            else:
                self.weather_status_label.config(text="No data yet")
        except Exception as e:
            self.logger.error(f"Error updating weather view: {e}", exc_info=True)
            if hasattr(self, 'weather_status_label') and self.weather_status_label:
                self.weather_status_label.config(text=f"Error: {str(e)}")
    
    def _weather_refresh(self):
        """Trigger weather data refresh in background."""
        if not self.weather_service:
            return
        if hasattr(self, 'weather_status_label') and self.weather_status_label:
            self.weather_status_label.config(text="Refreshing...")
        
        def fetch():
            try:
                self.weather_service.fetch_all_weather_data()
                if self.root and self._weather_view_active:
                    self.root.after(0, self._update_weather_view)
            except Exception as e:
                self.logger.error(f"Weather refresh error: {e}")
                if self.root and hasattr(self, 'weather_status_label') and self.weather_status_label:
                    self.root.after(0, lambda: self.weather_status_label.config(text=f"Error: {str(e)}"))
        
        threading.Thread(target=fetch, daemon=True).start()
    
    def _on_weather_district_change(self, event=None):
        """Handle district selection change: recreate WeatherService and refresh."""
        new_district = self.weather_district_var.get().strip()
        if not new_district or new_district == getattr(self.weather_service, 'district', None):
            return
        if not self.weather_service:
            return
        try:
            if hasattr(self, 'weather_status_label') and self.weather_status_label:
                self.weather_status_label.config(text=f"Changing to {new_district}...")
            self.weather_service.stop_monitoring()
            self.weather_service = WeatherService(
                weather_callback=self._on_weather_update,
                district=new_district
            )
            self.weather_service.start_monitoring(update_interval=300)
            self._weather_refresh()
        except Exception as e:
            self.logger.error(f"Error changing weather district: {e}", exc_info=True)
            if hasattr(self, 'weather_status_label') and self.weather_status_label:
                self.weather_status_label.config(text=f"Error: {str(e)}")
    
    def _update_next_event(self):
        """Update next upcoming event display. Only show events that have not ended; show date, start and end time."""
        if not self.calendar_service:
            return
        
        try:
            now = get_now()
            upcoming = self.calendar_service.get_upcoming_events(hours_ahead=168, limit=20)  # next 7 days, then filter
            # Keep only events that have not ended yet (end_time > now)
            coming = []
            for event in upcoming or []:
                end_raw = event.get('end_time')
                if end_raw:
                    try:
                        end_time = datetime.fromisoformat(str(end_raw).replace('Z', '+00:00'))
                        if hasattr(end_time, 'tzinfo') and end_time.tzinfo:
                            end_time = end_time.replace(tzinfo=None)
                        if end_time <= now:
                            continue
                    except (ValueError, TypeError):
                        pass
                coming.append(event)
            event = coming[0] if coming else None
            
            if event:
                start_time = datetime.fromisoformat(str(event['start_time']).replace('Z', '+00:00'))
                if hasattr(start_time, 'tzinfo') and start_time.tzinfo:
                    start_time = start_time.replace(tzinfo=None)
                end_raw = event.get('end_time')
                all_day = event.get('all_day', False)
                title = event.get('title', 'Event')
                
                if all_day:
                    date_str = "Today" if start_time.date() == now.date() else start_time.strftime("%a, %b %d")
                    time_range = "All day"
                else:
                    date_str = "Today" if start_time.date() == now.date() else start_time.strftime("%a, %b %d")
                    start_str = start_time.strftime("%I:%M %p")
                    if end_raw:
                        try:
                            end_time = datetime.fromisoformat(str(end_raw).replace('Z', '+00:00'))
                            if hasattr(end_time, 'tzinfo') and end_time.tzinfo:
                                end_time = end_time.replace(tzinfo=None)
                            time_range = f"{start_str} – {end_time.strftime('%I:%M %p')}"
                        except (ValueError, TypeError):
                            time_range = start_str
                    else:
                        time_range = start_str
                display_time = f"{date_str}\n{time_range}"
                
                if hasattr(self, 'next_event_time_label') and self.next_event_time_label:
                    self.next_event_time_label.config(text=display_time)
                if hasattr(self, 'next_event_label') and self.next_event_label:
                    self.next_event_label.config(text=title)
            else:
                if hasattr(self, 'next_event_time_label') and self.next_event_time_label:
                    self.next_event_time_label.config(text="--:--")
                if hasattr(self, 'next_event_label') and self.next_event_label:
                    self.next_event_label.config(text="No upcoming events")
        except Exception as e:
            self.logger.error(f"Error updating next event: {e}")
    
    
    def _handle_calendar_notification(self, notification_data):
        """Handle calendar reminder notifications"""
        try:
            notification_type = notification_data.get('type')
            
            if notification_type == 'calendar_reminder':
                event = notification_data.get('event', {})
                title = notification_data.get('title', 'Reminder')
                category = notification_data.get('category', 'general')
                
                # Show popup
                messagebox.showinfo(
                    "Calendar Reminder",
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
    
    # Status messages are now handled via logging and notifications
    # Removed status section to reduce clutter
    
    def _configure_styles(self):
        """Configure GUI styles with modern dark theme"""
        self.style = ttk.Style()
        self.style.theme_use('clam')  # 'clam' allows for better custom coloring
        
        # Configure general styles
        self.style.configure('TFrame', background=self.colors['bg'])
        self.style.configure('Card.TFrame', background=self.colors['card'], relief='flat')
        self.style.configure('TLabel', background=self.colors['bg'], foreground=self.colors['text'], font=('Helvetica', 14))
        self.style.configure('Card.TLabel', background=self.colors['card'], foreground=self.colors['text'])
        self.style.configure('Status.TLabel', background=self.colors['bg'], foreground=self.colors['text'])
        
        # Configure notebook (for calendar tabs) - taller tab buttons
        self.style.configure('TNotebook', background=self.colors['bg'], borderwidth=0)
        self.style.configure('TNotebook.Tab', background=self.colors['card'], foreground=self.colors['text'],
                           padding=[24, 16], font=('Helvetica', 12, 'bold'))
        self.style.map('TNotebook.Tab', background=[('selected', self.colors['accent'])])
        
        # Configure scale/slider
        self.style.configure('TScale', background=self.colors['card'], troughcolor=self.colors['bg'])
    
    def _set_medication_capture_active(self, active: bool):
        """Pause/resume background updates while live medication camera preview is open."""
        self._medication_capture_active = bool(active)
        if not active and getattr(self, "root", None):
            try:
                self._update_time()
            except Exception:
                pass
    
    def _update_time(self):
        """Update time and date display (Hong Kong time)"""
        now = get_now()
        current_time = now.strftime("%I:%M %p")
        current_date = now.strftime("%A, %b %d")
        
        if not getattr(self, "_medication_capture_active", False):
            if hasattr(self, "time_label") and self.time_label:
                self.time_label.config(text=current_time)
            if hasattr(self, "date_label") and self.date_label:
                self.date_label.config(text=current_date)
        if self.root and not getattr(self, "_medication_capture_active", False):
            self.root.after(1000, self._update_time)
    
    def _toggle_light(self, light_name):
        """Toggle main light on/off"""
        try:
            if self.system_callback:
                # Use the system callback to handle the actual toggle
                self.system_callback('lighting', {
                    'action': 'toggle',
                    'light': light_name,
                    'brightness': self.brightness_var.get()
                })
                
                # The system callback will update the GUI status
                # No need to update here as the callback handles it
            
            status = "ON" if self.lighting_status[light_name] else "OFF"
            self._add_status_message(f"Main light turned {status}")
            
        except Exception as e:
            self.logger.error(f"Error toggling main light: {e}")
            self._add_status_message(f"Error toggling main light")
    
    def _change_brightness(self, value):
        """Change light brightness"""
        try:
            brightness = int(value)
            if self.lighting_status['main']:
                # Only change brightness if light is on
                if self.system_callback:
                    self.system_callback('lighting', {
                        'action': 'set_brightness',
                        'light': 'main',
                        'brightness': brightness
                    })
                
                self._add_status_message(f"Brightness changed to {brightness}%")
            
        except Exception as e:
            self.logger.error(f"Error changing brightness: {e}")
    
    def _turn_all_lights_on(self):
        """Turn on main light"""
        try:
            if self.system_callback:
                brightness = self.brightness_var.get()
                self.system_callback('lighting', {
                    'action': 'turn_on',
                    'light': 'main',
                    'brightness': brightness
                })
            
            self.lighting_status['main'] = True
            self._update_light_buttons()
            
            self._add_status_message("Main light turned on")
            
        except Exception as e:
            self.logger.error(f"Error turning on main light: {e}")
            self._add_status_message("Error turning on main light")
    
    def _turn_all_lights_off(self):
        """Turn off main light"""
        try:
            if self.system_callback:
                self.system_callback('lighting', {
                    'action': 'turn_off',
                    'light': 'main'
                })
            
            self.lighting_status['main'] = False
            self._update_light_buttons()
            
            self._add_status_message("Main light turned off")
            
        except Exception as e:
            self.logger.error(f"Error turning off main light: {e}")
            self._add_status_message("Error turning off main light")
    
    def _update_light_buttons(self):
        """Update light button appearance (Turn On / Turn Off buttons)"""
        if hasattr(self, 'light_on_button') and self.light_on_button and self.light_on_button.winfo_exists():
            self.light_on_button.config(state='normal' if not self.lighting_status['main'] else 'disabled')
        if hasattr(self, 'light_off_button') and self.light_off_button and self.light_off_button.winfo_exists():
            self.light_off_button.config(state='normal' if self.lighting_status['main'] else 'disabled')
    
    def _turn_fan_on(self):
        """Turn on fan"""
        try:
            speed = self.speed_var.get()
            if self.system_callback:
                self.system_callback('fan', {
                    'action': 'turn_on',
                    'speed': speed
                })
            
            self.fan_status['enabled'] = True
            self.fan_status['speed'] = speed
            self._update_fan_display()
            
            self._add_status_message(f"Fan turned on at {speed}% speed")
            
        except Exception as e:
            self.logger.error(f"Error turning on fan: {e}")
            self._add_status_message("Error turning on fan")
    
    def _turn_fan_off(self):
        """Turn off fan"""
        try:
            if self.system_callback:
                self.system_callback('fan', {
                    'action': 'turn_off'
                })
            
            self.fan_status['enabled'] = False
            self.fan_status['speed'] = 0
            self._update_fan_display()
            
            self._add_status_message("Fan turned off")
            
        except Exception as e:
            self.logger.error(f"Error turning off fan: {e}")
            self._add_status_message("Error turning off fan")
    
    def _change_fan_speed(self, value):
        """Change fan speed"""
        try:
            speed = int(value)
            if self.fan_status['enabled']:
                if self.system_callback:
                    self.system_callback('fan', {
                        'action': 'set_speed',
                        'speed': speed
                    })
                
                self.fan_status['speed'] = speed
                self._update_fan_display()
                
                self._add_status_message(f"Fan speed changed to {speed}%")
            
        except Exception as e:
            self.logger.error(f"Error changing fan speed: {e}")
    
    def _update_fan_display(self):
        """Update fan status display"""
        if self.fan_status['enabled']:
            self.fan_status_label.config(text=f"On ({self.fan_status['speed']}%)")
        else:
            self.fan_status_label.config(text="Off")
    
    def _start_voice_recognition(self):
        """Start voice recognition"""
        if not SPEECH_RECOGNITION_AVAILABLE or not self.voice_recognizer:
            self.voice_status_label.config(text="Voice recognition not available")
            messagebox.showinfo("Voice Recognition", 
                              "Voice recognition is not available.\n"
                              "Install with: pip install SpeechRecognition")
            return
            
        try:
            self.voice_status_label.config(text="Listening...")
            self.listen_button.config(state='disabled')
            
            def recognize_voice():
                try:
                    with sr.Microphone() as source:
                        self.voice_recognizer.adjust_for_ambient_noise(source)
                        audio = self.voice_recognizer.listen(source, timeout=VOICE_CONFIG['LISTENING_TIMEOUT'])
                    
                    text = self.voice_recognizer.recognize_google(audio, language=VOICE_CONFIG['LANGUAGE'])
                    self._process_voice_command(text)
                    
                except sr.WaitTimeoutError:
                    self.voice_status_label.config(text="No speech detected")
                except sr.UnknownValueError:
                    self.voice_status_label.config(text="Could not understand")
                except Exception as e:
                    self.logger.error(f"Voice recognition error: {e}")
                    self.voice_status_label.config(text="Recognition error")
                finally:
                    self.listen_button.config(state='normal')
                    self.voice_status_label.config(text="Ready")
            
            # Run voice recognition in separate thread
            threading.Thread(target=recognize_voice, daemon=True).start()
            
        except Exception as e:
            self.logger.error(f"Error starting voice recognition: {e}")
            self.voice_status_label.config(text="Error")
            self.listen_button.config(state='normal')
    
    def _process_voice_command(self, text):
        """Process voice command"""
        try:
            text = text.lower()
            self._add_status_message(f"Voice command: {text}")
            
            if 'light' in text or 'lights' in text:
                if 'on' in text:
                    self._turn_all_lights_on()
                elif 'off' in text:
                    self._turn_all_lights_off()
                elif 'toggle' in text:
                    self._toggle_light('main')
            
            elif 'fan' in text:
                if 'on' in text:
                    self._turn_fan_on()
                elif 'off' in text:
                    self._turn_fan_off()
                elif 'speed' in text:
                    # Extract speed number from text
                    import re
                    numbers = re.findall(r'\d+', text)
                    if numbers:
                        speed = int(numbers[0])
                        self.speed_var.set(speed)
                        self._change_fan_speed(speed)
            
            elif 'status' in text or 'status' in text:
                self._speak_status()
            
            else:
                self._add_status_message("Command not recognized")
                
        except Exception as e:
            self.logger.error(f"Error processing voice command: {e}")
    
    def _speak_status(self):
        """Speak current system status"""
        try:
            status_text = f"Current temperature is {self.current_temperature} degrees. "
            status_text += f"Humidity is {self.current_humidity} percent. "
            
            if any(self.lighting_status.values()):
                status_text += "Some lights are on. "
            else:
                status_text += "All lights are off. "
            
            if self.fan_status['enabled']:
                status_text += f"Fan is on at {self.fan_status['speed']} percent speed. "
            else:
                status_text += "Fan is off. "
            
            self._speak_text(status_text)
            self._add_status_message("Status spoken")
            
        except Exception as e:
            self.logger.error(f"Error speaking status: {e}")
    
    def _speak_text(self, text):
        """Speak text using text-to-speech"""
        if not PYTTSX3_AVAILABLE or not self.voice_engine:
            self.logger.warning(f"Voice synthesis not available - cannot speak: {text}")
            return
            
        try:
                self.voice_engine.say(text)
                self.voice_engine.runAndWait()
        except Exception as e:
            self.logger.error(f"Error speaking text: {e}")
    
    def _trigger_sos(self):
        """Trigger SOS emergency alert.

        Shows a confirmation dialog first so an accidental tap on the
        touchscreen doesn't fire SMS to every emergency contact. Only
        proceeds to system_callback when the user explicitly clicks
        Yes.
        """
        try:
            confirmed = False
            try:
                confirmed = messagebox.askyesno(
                    "Confirm Emergency SOS",
                    "This will SMS your emergency contacts immediately.\n\n"
                    "Are you sure?",
                    icon='warning',
                    parent=self.root,
                )
            except Exception as confirm_err:
                self.logger.error(
                    f"SOS confirm dialog failed, aborting: {confirm_err}"
                )
                return

            if not confirmed:
                self.logger.info("SOS cancelled by user")
                return

            if self.system_callback:
                self.system_callback('emergency', {
                    'action': 'sos_alert'
                })

            self._add_status_message("SOS ALERT TRIGGERED!")
            self._speak_text("Emergency alert triggered. Help is on the way.")

        except Exception as e:
            self.logger.error(f"Error triggering SOS: {e}")

    def _trigger_shutdown(self):
        """Confirm with the user, then close the app and power off the
        Raspberry Pi.

        Behaviour:
            1. messagebox.askyesno - bail out on No / dialog error.
            2. On Linux, queue ``sudo shutdown -h now`` in a detached
               subprocess (not blocking on the result). The Pi's init
               gives processes ~5s to clean up, so we have time to tear
               down Tk gracefully.
            3. Destroy the Tk root - this returns control to ``main()``
               in run_gui_simulation.py whose ``finally:`` block stops
               the sensor monitor, fan, lighting (GPIO cleanup), DB.
            4. Python exits, init reaps us, system completes shutdown.

        On non-Linux dev hosts (Windows/macOS), step 2 is skipped with
        a log message - clicking the button still cleanly closes the
        app for testing.
        """
        try:
            try:
                confirmed = messagebox.askyesno(
                    "Shut Down System",
                    "This will close the application and turn off the "
                    "Raspberry Pi.\n\nAre you sure?",
                    icon='warning',
                    parent=self.root,
                )
            except Exception as confirm_err:
                self.logger.error(
                    f"Shutdown confirm dialog failed, aborting: {confirm_err}"
                )
                return

            if not confirmed:
                self.logger.info("Shutdown cancelled by user")
                return

            self.logger.warning("System shutdown requested via GUI button")
            self._add_status_message("Shutting down...")

            # Queue the OS shutdown FIRST so it's running while Tk tears
            # down. On Linux/Pi this requires the user to have
            # passwordless sudo for /sbin/shutdown - the default for
            # the 'pi' / 'fypuser' account on Raspberry Pi OS.
            if sys.platform.startswith('linux'):
                try:
                    subprocess.Popen(
                        ['sudo', 'shutdown', '-h', 'now'],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    self.logger.info("Issued: sudo shutdown -h now")
                except FileNotFoundError:
                    self.logger.error(
                        "'sudo' or 'shutdown' not found - app will exit "
                        "but Pi will not power off"
                    )
                except Exception as sd_err:
                    self.logger.error(
                        f"Failed to invoke shutdown: {sd_err}",
                        exc_info=True,
                    )
            else:
                self.logger.info(
                    "Non-Linux platform (%s); skipping OS shutdown command",
                    sys.platform,
                )

            # Tear down Tk on the next event-loop tick so this handler
            # can return cleanly first. run_gui_simulation.py's main()
            # finally-block will then perform the sensor/GPIO cleanup.
            try:
                self.root.after(100, self._terminate_app)
            except Exception:
                self._terminate_app()

        except Exception as e:
            self.logger.error(f"Error during shutdown: {e}", exc_info=True)

    def _terminate_app(self):
        """Destroy the Tk root and return control to the caller's
        main() so its finally-block can do the real cleanup."""
        try:
            self.root.quit()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass

    def _add_status_message(self, message):
        """Add message to status (now just logs)"""
        try:
            timestamp = get_now().strftime("%H:%M:%S")
            self.logger.info(f"[{timestamp}] {message}")
        except Exception as e:
            self.logger.error(f"Error adding status message: {e}")
    
    def _apply_environment_display(self, temperature, humidity):
        """Apply temperature and humidity to state and labels (sensor data only)."""
        try:
            self.current_temperature = temperature
            self.current_humidity = humidity
            self._sensor_data_received = True
            # Only update labels if they still exist (Home view may have been cleared)
            if hasattr(self, 'temp_label') and self.temp_label and self.temp_label.winfo_exists():
                self.temp_label.config(text=f"{temperature:.1f}°C")
            if hasattr(self, 'humidity_label') and self.humidity_label and self.humidity_label.winfo_exists():
                self.humidity_label.config(text=f"Humidity: {humidity:.0f}%")
        except Exception as e:
            self.logger.error(f"Error applying environment display: {e}")
    
    def update_environment_data(self, temperature, humidity):
        """Update environment data display from sensor. Only updates when both values are present; no HKO fallback."""
        try:
            if getattr(self, "_medication_capture_active", False):
                return
            if temperature is None or humidity is None:
                return
            self._apply_environment_display(float(temperature), float(humidity))
            self.logger.debug(f"Environment updated: {temperature:.1f}°C, {humidity:.0f}%")
        except AttributeError as ae:
            self.logger.error(f"Attribute error updating environment data: {ae}")
        except Exception as e:
            self.logger.error(f"Error updating environment data: {e}", exc_info=True)
    
    def run(self):
        """Run the GUI"""
        try:
            self.root.mainloop()
        except Exception as e:
            self.logger.error(f"Error running GUI: {e}")
        finally:
            # Cleanup notification service
            if self.notification_service:
                self.notification_service.stop()
            # Cleanup weather service
            if self.weather_service:
                try:
                    self.weather_service.stop_monitoring()
                except Exception as e:
                    self.logger.error(f"Error stopping weather service: {e}")

# Example usage
if __name__ == "__main__":
    def system_callback(component, command):
        print(f"System callback: {component} - {command}")
    
    gui = TerminalGUI(system_callback=system_callback)
    gui.run()
