"""
Example: Integrating HKO Weather Service with Tkinter GUI
Demonstrates background threading and GUI updates
"""

import tkinter as tk
from tkinter import ttk
import sys
import os

# Add project root to path (same as run_gui_simulation.py)
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(project_root)

# Also add raspberry_pi directory to path for utils import
raspberry_pi_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if raspberry_pi_dir not in sys.path:
    sys.path.insert(0, raspberry_pi_dir)

from utils.weather_service import WeatherService
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class WeatherGUI:
    """
    Example Tkinter GUI showing weather data and health advice
    """
    
    def __init__(self, root):
        self.root = root
        self.root.title("HKO Weather Service - Example")
        self.root.geometry("800x600")
        
        # Initialize weather service with callback
        self.weather_service = WeatherService(
            weather_callback=self._on_weather_update,
            district="Kwun Tong"  # Change to your preferred district
        )
        
        # Create GUI elements
        self._create_gui()
        
        # Fetch initial weather data
        self._update_weather()
        
        # Start background monitoring
        self.weather_service.start_monitoring(update_interval=300)  # Update every 5 minutes
        
        # Schedule periodic GUI updates
        self._schedule_updates()
    
    def _create_gui(self):
        """Create GUI layout"""
        # Main container
        main_frame = ttk.Frame(self.root, padding="20")
        main_frame.pack(fill='both', expand=True)
        
        # Title
        title_label = ttk.Label(
            main_frame,
            text="Hong Kong Observatory Weather",
            font=('Helvetica', 18, 'bold')
        )
        title_label.pack(pady=(0, 20))
        
        # District selection
        district_frame = ttk.Frame(main_frame)
        district_frame.pack(fill='x', pady=(0, 20))
        
        ttk.Label(district_frame, text="District:").pack(side='left', padx=(0, 10))
        self.district_var = tk.StringVar(value="Kwun Tong")
        district_combo = ttk.Combobox(
            district_frame,
            textvariable=self.district_var,
            values=["Kwun Tong", "Central", "Tsim Sha Tsui", "Mong Kok", "Causeway Bay"],
            state='readonly',
            width=20
        )
        district_combo.pack(side='left')
        district_combo.bind('<<ComboboxSelected>>', self._on_district_change)
        
        # Current Temperature Card
        temp_card = ttk.LabelFrame(main_frame, text="Current District Temperature", padding="15")
        temp_card.pack(fill='x', pady=(0, 15))
        
        self.temp_label = ttk.Label(
            temp_card,
            text="--°C",
            font=('Helvetica', 32, 'bold'),
            foreground='#3498DB'
        )
        self.temp_label.pack()
        
        self.condition_label = ttk.Label(
            temp_card,
            text="Loading...",
            font=('Helvetica', 14)
        )
        self.condition_label.pack(pady=(5, 0))
        
        # Weather Details Card
        details_card = ttk.LabelFrame(main_frame, text="Weather Details", padding="15")
        details_card.pack(fill='x', pady=(0, 15))
        
        details_grid = ttk.Frame(details_card)
        details_grid.pack(fill='x')
        
        # Humidity
        ttk.Label(details_grid, text="Humidity:", font=('Helvetica', 12)).grid(
            row=0, column=0, sticky='w', padx=(0, 20), pady=5
        )
        self.humidity_label = ttk.Label(
            details_grid,
            text="--%",
            font=('Helvetica', 12, 'bold')
        )
        self.humidity_label.grid(row=0, column=1, sticky='w', pady=5)
        
        # Wind (description from forecast, e.g. "East force 4 to 5")
        ttk.Label(details_grid, text="Wind:", font=('Helvetica', 12)).grid(
            row=1, column=0, sticky='w', padx=(0, 20), pady=5
        )
        self.wind_label = ttk.Label(
            details_grid,
            text="--",
            font=('Helvetica', 12, 'bold')
        )
        self.wind_label.grid(row=1, column=1, sticky='w', pady=5)
        
        # UV Index
        ttk.Label(details_grid, text="UV Index:", font=('Helvetica', 12)).grid(
            row=2, column=0, sticky='w', padx=(0, 20), pady=5
        )
        self.uv_label = ttk.Label(
            details_grid,
            text="--",
            font=('Helvetica', 12, 'bold')
        )
        self.uv_label.grid(row=2, column=1, sticky='w', pady=5)
        
        # Health Advice Card
        advice_card = ttk.LabelFrame(main_frame, text="Health Advice", padding="15")
        advice_card.pack(fill='both', expand=True, pady=(0, 15))
        
        self.advice_label = ttk.Label(
            advice_card,
            text="Loading health advice...",
            font=('Helvetica', 14),
            foreground='#E74C3C',
            wraplength=700,
            justify='left'
        )
        self.advice_label.pack(anchor='w', fill='both', expand=True)
        
        # Status bar
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill='x')
        
        self.status_label = ttk.Label(
            status_frame,
            text="Status: Initializing...",
            font=('Helvetica', 10),
            foreground='#7F8C8D'
        )
        self.status_label.pack(side='left')
        
        # Refresh button
        refresh_btn = ttk.Button(
            status_frame,
            text="Refresh Now",
            command=self._update_weather
        )
        refresh_btn.pack(side='right')
    
    def _on_district_change(self, event=None):
        """Handle district selection change"""
        new_district = self.district_var.get()
        logger.info(f"Changing district to: {new_district}")
        
        # Stop current monitoring
        self.weather_service.stop_monitoring()
        
        # Create new service with new district
        self.weather_service = WeatherService(
            weather_callback=self._on_weather_update,
            district=new_district
        )
        
        # Fetch new data and restart monitoring
        self._update_weather()
        self.weather_service.start_monitoring(update_interval=300)
    
    def _on_weather_update(self, weather_data):
        """
        Callback function called when weather data is updated
        This runs in the background thread, so we use root.after() for thread-safe GUI updates
        """
        self.root.after(0, self._update_gui, weather_data)
    
    def _update_gui(self, weather_data=None):
        """
        Update GUI elements with weather data
        This method runs in the main thread (called via root.after())
        """
        try:
            if weather_data is None:
                weather_data = self.weather_service.get_current_weather()
            
            if weather_data:
                # Update temperature
                temp = weather_data.get('temperature')
                if temp is not None:
                    self.temp_label.config(text=f"{temp:.1f}°C")
                else:
                    self.temp_label.config(text="N/A")
                
                # Update condition
                condition = weather_data.get('weather_condition', 'Unknown')
                self.condition_label.config(text=condition)
                
                # Update humidity
                humidity = weather_data.get('humidity')
                if humidity is not None:
                    self.humidity_label.config(text=f"{humidity:.0f}%")
                else:
                    self.humidity_label.config(text="N/A")
                
                # Update wind (description from forecast, e.g. "East force 4 to 5")
                wind_desc = weather_data.get('wind_desc') or weather_data.get('wind_speed')
                if wind_desc and isinstance(wind_desc, str):
                    self.wind_label.config(text=wind_desc)
                elif isinstance(wind_desc, (int, float)):
                    self.wind_label.config(text=f"{wind_desc} km/h")
                else:
                    self.wind_label.config(text="N/A")
            
            # Update UV index (always set: 0 / "Low (Night)" at night, or value from King's Park by day)
            uv_data = self.weather_service.get_uv_index()
            if uv_data:
                uv_index = uv_data.get('index', 0)
                uv_level = uv_data.get('level', 'Low (Night)')
                self.uv_label.config(text=f"{uv_index} ({uv_level})")
            else:
                self.uv_label.config(text="0 (Low (Night))")
            
            # Update health advice
            advice = self.weather_service.generate_health_advice()
            self.advice_label.config(text=advice)
            
            # Update status
            if self.weather_service.last_update:
                last_update_str = self.weather_service.last_update.strftime("%H:%M:%S")
                self.status_label.config(
                    text=f"Last updated: {last_update_str} | District: {self.weather_service.district}"
                )
            else:
                self.status_label.config(text="Status: No data available")
                
        except Exception as e:
            logger.error(f"Error updating GUI: {e}", exc_info=True)
            self.status_label.config(text=f"Error: {str(e)}")
    
    def _update_weather(self):
        """Manually trigger weather data update"""
        self.status_label.config(text="Status: Fetching weather data...")
        self.root.after(100, self._fetch_weather_in_thread)
    
    def _fetch_weather_in_thread(self):
        """Fetch weather data in a separate thread to avoid blocking GUI"""
        import threading
        
        def fetch():
            try:
                success = self.weather_service.fetch_all_weather_data()
                if success:
                    self.root.after(0, self._update_gui)
                else:
                    self.root.after(0, lambda: self.status_label.config(
                        text="Status: Failed to fetch weather data (using cache if available)"
                    ))
            except Exception as e:
                logger.error(f"Error fetching weather: {e}")
                self.root.after(0, lambda: self.status_label.config(
                    text=f"Status: Error - {str(e)}"
                ))
        
        thread = threading.Thread(target=fetch, daemon=True)
        thread.start()
    
    def _schedule_updates(self):
        """Schedule periodic GUI updates"""
        self._update_gui()
        # Update GUI every 30 seconds (weather service updates in background)
        self.root.after(30000, self._schedule_updates)
    
    def cleanup(self):
        """Cleanup resources"""
        self.weather_service.stop_monitoring()


def main():
    """Main function to run the example"""
    root = tk.Tk()
    app = WeatherGUI(root)
    
    def on_closing():
        app.cleanup()
        root.destroy()
    
    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()
