"""
Notification and Reminder Service for Calendar Events
Handles event-based reminders with voice and SMS notifications
"""

import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable

# Configure logging first
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from utils.calendar_service import CalendarService

# Optional EmergencyService import (may not be needed for basic notifications)
try:
    from utils.emergency_service import EmergencyService
    EMERGENCY_SERVICE_AVAILABLE = True
except ImportError:
    EMERGENCY_SERVICE_AVAILABLE = False
    logger.warning("EmergencyService not available. Emergency features disabled.")

class NotificationService:
    """Service for managing event reminders and notifications"""
    
    def __init__(self, calendar_service: CalendarService,
                 voice_callback: Optional[Callable] = None,
                 sms_callback: Optional[Callable] = None,
                 gui_callback: Optional[Callable] = None):
        """
        Initialize notification service
        
        Args:
            calendar_service: CalendarService instance
            voice_callback: Function to call for voice notifications
            sms_callback: Function to call for SMS notifications
            gui_callback: Function to call for GUI notifications
        """
        self.calendar_service = calendar_service
        self.voice_callback = voice_callback
        self.sms_callback = sms_callback
        self.gui_callback = gui_callback
        
        self.running = False
        self.check_thread = None
        self.sent_reminders = set()  # Track sent reminders to avoid duplicates
        
        logger.info("NotificationService initialized")
    
    def start(self):
        """Start the reminder checking service"""
        if not self.running:
            self.running = True
            self.check_thread = threading.Thread(target=self._reminder_check_loop, daemon=True)
            self.check_thread.start()
            logger.info("Notification service started")
    
    def stop(self):
        """Stop the reminder checking service"""
        self.running = False
        if self.check_thread:
            self.check_thread.join(timeout=2)
        logger.info("Notification service stopped")
    
    def _reminder_check_loop(self):
        """Main loop to check for upcoming reminders"""
        while self.running:
            try:
                self._check_and_send_reminders()
                time.sleep(60)  # Check every minute
            except Exception as e:
                logger.error(f"Error in reminder check loop: {e}", exc_info=True)
                time.sleep(60)
    
    def _check_and_send_reminders(self):
        """Check for events that need reminders and send notifications"""
        try:
            # Get events in the next 2 hours
            upcoming_events = self.calendar_service.get_upcoming_events(hours_ahead=2)
            now = datetime.now()
            
            for event in upcoming_events:
                try:
                    start_time = datetime.fromisoformat(event['start_time'])
                    reminder_minutes = event.get('reminder_minutes', 15)
                    reminder_time = start_time - timedelta(minutes=reminder_minutes)
                    
                    # Create unique reminder ID
                    reminder_id = f"{event['id']}_{reminder_time.isoformat()}"
                    
                    # Check if reminder should be sent now
                    time_diff = (now - reminder_time).total_seconds()
                    
                    # Send reminder if within the last minute (60 second window)
                    if 0 <= time_diff <= 60 and reminder_id not in self.sent_reminders:
                        self._send_reminder(event, reminder_time, start_time)
                        self.sent_reminders.add(reminder_id)
                        
                        # Clean up old reminder IDs (older than 1 hour)
                        self._cleanup_old_reminders()
                        
                except Exception as e:
                    logger.error(f"Error processing event reminder: {e}")
                    continue
                    
        except Exception as e:
            logger.error(f"Error checking reminders: {e}", exc_info=True)
    
    def _send_reminder(self, event: Dict, reminder_time: datetime, event_time: datetime):
        """Send reminder notification for an event"""
        try:
            title = event.get('title', 'Event')
            description = event.get('description', '')
            category = event.get('category', 'general')
            category_info = event.get('category_info', {})
            icon = category_info.get('icon', '📅')
            
            # Calculate time until event
            time_until = event_time - reminder_time
            minutes_until = int(time_until.total_seconds() / 60)
            
            # Format reminder message
            if minutes_until == 0:
                time_text = "now"
            elif minutes_until < 60:
                time_text = f"in {minutes_until} minute{'s' if minutes_until != 1 else ''}"
            else:
                hours = minutes_until // 60
                mins = minutes_until % 60
                if mins == 0:
                    time_text = f"in {hours} hour{'s' if hours != 1 else ''}"
                else:
                    time_text = f"in {hours}h {mins}m"
            
            reminder_message = f"{icon} Reminder: {title} {time_text}"
            if description:
                reminder_message += f"\n{description}"
            
            logger.info(f"Sending reminder: {reminder_message}")
            
            # Send voice notification
            if self.voice_callback:
                try:
                    voice_text = f"Reminder: {title} {time_text}"
                    if description:
                        voice_text += f". {description}"
                    self.voice_callback(voice_text)
                except Exception as e:
                    logger.error(f"Error sending voice reminder: {e}")
            
            # Send GUI notification
            if self.gui_callback:
                try:
                    self.gui_callback({
                        'type': 'calendar_reminder',
                        'title': reminder_message,
                        'event': event,
                        'time_until': minutes_until,
                        'category': category,
                        'color': category_info.get('color', '#4285F4')
                    })
                except Exception as e:
                    logger.error(f"Error sending GUI reminder: {e}")
            
            # Send SMS notification (for important events)
            if self.sms_callback and category in ['medical', 'medication']:
                try:
                    sms_text = f"Reminder: {title} {time_text}"
                    if description:
                        sms_text += f" - {description}"
                    self.sms_callback(sms_text, priority='high')
                except Exception as e:
                    logger.error(f"Error sending SMS reminder: {e}")
                    
        except Exception as e:
            logger.error(f"Error sending reminder: {e}", exc_info=True)
    
    def _cleanup_old_reminders(self):
        """Remove old reminder IDs from tracking set"""
        try:
            # Keep only reminders from the last hour
            cutoff_time = datetime.now() - timedelta(hours=1)
            # In a real implementation, we'd filter by time, but for simplicity
            # we'll just limit the set size
            if len(self.sent_reminders) > 1000:
                self.sent_reminders.clear()
        except Exception as e:
            logger.error(f"Error cleaning up reminders: {e}")
    
    def send_immediate_notification(self, message: str, category: str = 'general',
                                   priority: str = 'normal'):
        """
        Send an immediate notification (not event-based)
        
        Args:
            message: Notification message
            category: Notification category
            priority: Priority level ('low', 'normal', 'high')
        """
        try:
            # Voice notification
            if self.voice_callback:
                self.voice_callback(message)
            
            # GUI notification
            if self.gui_callback:
                self.gui_callback({
                    'type': 'notification',
                    'title': message,
                    'category': category,
                    'priority': priority
                })
            
            # SMS for high priority
            if self.sms_callback and priority == 'high':
                self.sms_callback(message, priority=priority)
                
        except Exception as e:
            logger.error(f"Error sending immediate notification: {e}")

