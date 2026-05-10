"""
Calendar GUI Components for Elderly Home Automation System
Provides Today's Task view and Calendar month view
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import calendar
import re
from datetime import datetime, date, timedelta, time as dt_time
from typing import Any, Dict, List, Optional, Callable, Union
import logging
from utils.calendar_service import CalendarService, EVENT_CATEGORIES
from utils.medication_ocr_service import (
    MedicationOCRService,
    MedicationOCRUnavailableError,
    MedicationParseError,
    MedicationSchedule,
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CalendarGUI:
    """Calendar GUI components for terminal GUI integration"""
    
    def __init__(
        self,
        calendar_service: CalendarService,
        voice_callback: Optional[Callable] = None,
        medication_capture_pause_callback: Optional[Callable[[bool], None]] = None,
    ):
        """
        Initialize calendar GUI
        
        Args:
            calendar_service: CalendarService instance
            voice_callback: Function for voice announcements
            medication_capture_pause_callback: Optional callable invoked as
                cb(True) when the medicine OCR preview is about to open and
                cb(False) when it closes. The host GUI uses this to suspend
                its own redraws so the OpenCV preview window stays on top.
        """
        self.calendar_service = calendar_service
        self.voice_callback = voice_callback
        self._medication_capture_pause_callback = medication_capture_pause_callback
        self._medication_scan_busy = False
        self.medication_ocr_service = MedicationOCRService(calendar_service)
        logger.info("CalendarGUI initialized")
    
    def create_todays_task_view(self, parent) -> ttk.Frame:
        """
        Create Today's Task dashboard view.
        Add Event opens an inline form in this view; Cancel or Save Event closes it and shows the task list again.
        """
        frame = ttk.LabelFrame(parent, text="Today's Tasks", padding="4")
        frame.pack(fill=tk.BOTH, expand=True)
        
        # Header with date
        header_frame = ttk.Frame(frame)
        header_frame.pack(fill=tk.X, pady=(0, 4))
        
        today = date.today()
        date_label = ttk.Label(
            header_frame,
            text=today.strftime("%A, %B %d, %Y"),
            font=('Arial', 15, 'bold')
        )
        date_label.pack(side=tk.LEFT)
        
        refresh_btn = tk.Button(
            header_frame,
            text="Refresh",
            command=lambda: self._refresh_todays_tasks(frame),
            font=('Arial', 15),
            bg='lightblue',
            width=10,
        )
        refresh_btn.pack(side=tk.RIGHT)

        # Pilot feature: Scan medicine label and auto-suggest Medication events.
        scan_btn = tk.Button(
            header_frame,
            text="Scan Medicine (Pilot)",
            command=lambda: self._scan_medicine_pilot(frame),
            font=('Arial', 11),
            bg='orange',
            width=18,
        )
        scan_btn.pack(side=tk.RIGHT, padx=(8, 0))
        
        # Swappable content: either task list + Add button, or add-event form (fills dashboard)
        content_swap = ttk.Frame(frame)
        content_swap.pack(fill=tk.BOTH, expand=True)
        frame._content_swap = content_swap
        
        self._build_todays_tasks_content(frame, content_swap)
        
        return frame
    
    def _build_todays_tasks_content(self, frame: ttk.Frame, content_swap: ttk.Frame):
        """Build the default Today's Tasks content (events list + Add Event button)."""
        for w in content_swap.winfo_children():
            w.destroy()
        
        list_frame = ttk.Frame(content_swap)
        list_frame.pack(fill=tk.BOTH, expand=True)
        
        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas = tk.Canvas(list_frame, yscrollcommand=scrollbar.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=canvas.yview)
        
        events_container = ttk.Frame(canvas)
        canvas_window = canvas.create_window((0, 0), window=events_container, anchor='nw')
        
        def configure_scroll_region(event):
            canvas.configure(scrollregion=canvas.bbox('all'))
            canvas_width = event.width
            canvas.itemconfig(canvas_window, width=canvas_width)
        events_container.bind('<Configure>', configure_scroll_region)
        canvas.bind('<Configure>', configure_scroll_region)
        
        frame._events_container = events_container
        frame._canvas = canvas
        self._load_todays_tasks(events_container, frame)
        
        add_btn = tk.Button(
            content_swap,
            text="➕ Add Event",
            command=lambda: self._show_add_event_inline(frame),
            font=('Arial', 11, 'bold'),
            bg='lightgreen',
            height=2
        )
        add_btn.pack(fill=tk.X, pady=(5, 0))

    def _scan_medicine_pilot(self, frame: ttk.Frame) -> None:
        """
        Three-step pilot flow (now driven by an INLINE confirmation form
        embedded inside Today's Tasks instead of a Toplevel dialog):
            1. Open the OpenCV preview, run OCR on user request.
            2. After USE RESULT, swap the Today's Tasks content area with
               the editable medication name / dosage / frequency / dates form.
            3. On Save, create one or more Medication events in the calendar
               and restore the Today's Tasks list. Re-scan re-opens the OCR.
        """
        if self._medication_scan_busy:
            return
        self._medication_scan_busy = True
        if self._medication_capture_pause_callback:
            try:
                self._medication_capture_pause_callback(True)
            except Exception:
                logger.debug("medication pause callback (True) failed", exc_info=True)
        # Defer to the next event-loop tick so the click handler returns
        # before cv2 takes over the screen.
        try:
            frame.after(0, lambda: self._run_medicine_capture_step(frame))
        except Exception:
            self._run_medicine_capture_step(frame)

    def _run_medicine_capture_step(self, frame: ttk.Frame) -> None:
        """Run a single OCR capture, then either show the inline confirm
        form or end the session on error."""
        top = frame.winfo_toplevel()
        ocr_text = ""
        schedule = None
        try:
            image_path, ocr_text, schedule = (
                self.medication_ocr_service.scan_label_and_parse()
            )
        except MedicationOCRUnavailableError as e:
            messagebox.showerror(
                "Medication OCR (Pilot)",
                f"Medication recognition is not available on this device.\n\n"
                f"{e}\n\n"
                "To enable this pilot feature, install:\n"
                "- opencv-python (cv2)\n"
                "- Tesseract OCR with 'eng' and 'chi_tra' language packs\n"
                "- pytesseract\n\n"
                "Then restart the application.",
                parent=top,
            )
            self._end_medicine_scan_session(frame)
            return
        except MedicationParseError as e:
            # Recognised some text, just couldn't parse a schedule. Fall
            # through to the inline form so the user can fix it manually.
            ocr_text = getattr(e, "raw_text", "") or ""
            schedule = None
        except Exception as e:
            logger.error(
                "Unexpected error in medication OCR pilot: %s", e, exc_info=True
            )
            messagebox.showerror(
                "Medication OCR (Pilot)",
                "An unexpected error occurred while scanning the medicine label.\n\n"
                f"{e}",
                parent=top,
            )
            self._end_medicine_scan_session(frame)
            return

        self._show_medicine_confirm_inline(frame, ocr_text, schedule)

    def _show_medicine_confirm_inline(
        self,
        frame: ttk.Frame,
        ocr_text: str,
        schedule: Optional[MedicationSchedule],
    ) -> None:
        """Replace Today's Tasks content with the inline medication
        confirmation form. on_done dispatches to save/rescan/cancel."""
        try:
            content_swap = frame._content_swap
        except AttributeError:
            logger.error("Today's Tasks frame has no _content_swap; cannot show inline confirm")
            self._end_medicine_scan_session(frame)
            return

        for w in content_swap.winfo_children():
            w.destroy()

        def on_done(outcome):
            if outcome == "rescan":
                # Tear down the form, then re-run capture on the next tick
                # so the swap repaints before cv2 grabs the screen.
                try:
                    for w in content_swap.winfo_children():
                        w.destroy()
                except Exception:
                    pass
                try:
                    frame.after(0, lambda: self._run_medicine_capture_step(frame))
                except Exception:
                    self._run_medicine_capture_step(frame)
                return
            if outcome is None:
                self._end_medicine_scan_session(frame)
                return
            self._save_medicine_events_and_finish(frame, outcome)

        try:
            MedicationConfirmInlineForm(
                content_swap,
                ocr_text=ocr_text,
                schedule=schedule,
                on_done=on_done,
            )
        except Exception as e:
            top = frame.winfo_toplevel()
            logger.error("Inline confirm form failed to build: %s", e, exc_info=True)
            messagebox.showerror(
                "Medication OCR (Pilot)",
                "Could not show the confirmation form after the scan.\n\n"
                f"{e}\n\n"
                "The scan finished, but the result could not be confirmed.",
                parent=top,
            )
            self._end_medicine_scan_session(frame)

    def _save_medicine_events_and_finish(
        self,
        frame: ttk.Frame,
        outcome: Dict[str, Any],
    ) -> None:
        """Create calendar events from the confirmed schedule, then end
        the scan session and refresh the calendar/today's-tasks views."""
        top = frame.winfo_toplevel()
        try:
            event_ids = self.medication_ocr_service.create_events_from_schedule(
                outcome["schedule"],
                days=outcome["days"],
                start_date=outcome["start_dt"],
                medication_name=outcome["name"],
                reminder_minutes=outcome["reminder_min"],
            )
        except Exception as e:
            logger.error(
                "Failed to create medication events: %s", e, exc_info=True
            )
            messagebox.showerror(
                "Medication OCR (Pilot)",
                f"Failed to create medication events:\n\n{e}",
                parent=top,
            )
            self._end_medicine_scan_session(frame)
            return

        if event_ids:
            messagebox.showinfo(
                "Medication scheduled",
                f"Created {len(event_ids)} Medication reminder event(s) for "
                f"{outcome['name']}.\n\n"
                "You can review and edit them in Today's Tasks or the Calendar view.",
                parent=top,
            )
        else:
            messagebox.showwarning(
                "Medication OCR (Pilot)",
                "No Medication events were created. Please add reminders manually.",
                parent=top,
            )

        # End session FIRST so Today's Tasks is restored before refresh.
        self._end_medicine_scan_session(frame)
        if hasattr(top, "_refresh_calendar"):
            try:
                top._refresh_calendar()
            except Exception:
                pass

    def _end_medicine_scan_session(self, frame: ttk.Frame) -> None:
        """Restore Today's Tasks content, clear scan-busy state, resume
        the live camera. Safe to call multiple times."""
        try:
            content_swap = getattr(frame, "_content_swap", None)
            if content_swap is not None:
                for w in content_swap.winfo_children():
                    w.destroy()
                self._build_todays_tasks_content(frame, content_swap)
        except Exception:
            logger.debug("Failed to restore Today's Tasks content", exc_info=True)
        finally:
            self._medication_scan_busy = False
            if self._medication_capture_pause_callback:
                try:
                    self._medication_capture_pause_callback(False)
                except Exception:
                    logger.debug("medication pause callback (False) failed", exc_info=True)

    def _show_add_event_inline(self, frame: ttk.Frame):
        """Replace Today's Tasks content with the add-event form."""
        content_swap = frame._content_swap
        for w in content_swap.winfo_children():
            w.destroy()
        
        def on_done(success: bool, result=None):
            self._hide_add_event_inline(frame, success, result)
        
        EventCreationInlineForm(
            content_swap,
            self.calendar_service,
            on_done=on_done
        )
    
    def _hide_add_event_inline(self, frame: ttk.Frame, success: bool, result=None):
        """Close add-event form and restore Today's Tasks list; refresh calendar if event was saved."""
        content_swap = frame._content_swap
        for w in content_swap.winfo_children():
            w.destroy()
        self._build_todays_tasks_content(frame, content_swap)
        if success:
            top = frame.winfo_toplevel()
            if hasattr(top, '_refresh_calendar'):
                try:
                    top._refresh_calendar()
                except Exception:
                    pass
    
    def _load_todays_tasks(self, container: ttk.Frame, frame: ttk.Frame = None):
        """Load and display today's events. If frame is given, event cards are clickable to edit/remove."""
        try:
            for widget in container.winfo_children():
                widget.destroy()
            
            events = self.calendar_service.get_today_events()
            
            if not events:
                no_events_label = ttk.Label(
                    container,
                    text="No events scheduled for today",
                    font=('Arial', 12),
                    foreground='gray'
                )
                no_events_label.pack(pady=10)
                return
            
            events.sort(key=lambda x: datetime.fromisoformat(x['start_time']))
            
            for event in events:
                self._create_event_card(container, event, frame)
                
        except Exception as e:
            logger.error(f"Error loading today's tasks: {e}", exc_info=True)
            error_label = ttk.Label(
                container,
                text=f"Error loading events: {e}",
                font=('Arial', 10),
                foreground='red'
            )
            error_label.pack(pady=5)
    
    def _create_event_card(self, parent: ttk.Frame, event: Dict, task_frame: ttk.Frame = None):
        """Create an event card widget. If task_frame is set, card is clickable to open detail/edit."""
        try:
            card_frame = ttk.Frame(parent, relief=tk.RAISED, borderwidth=2)
            card_frame.pack(fill=tk.X, pady=5, padx=4)
            
            if task_frame is not None:
                def _on_click(e, ev=event, f=task_frame):
                    self._show_event_detail_inline(f, ev)
                card_frame.bind('<Button-1>', _on_click)
            
            # Get event details
            start_time = datetime.fromisoformat(event['start_time'])
            category = event.get('category', 'general')
            category_info = event.get('category_info', EVENT_CATEGORIES.get(category, {}))
            color = category_info.get('color', '#4285F4')
            
            # Time display
            time_str = start_time.strftime("%I:%M %p")
            if event.get('all_day'):
                time_str = "All Day"
            
            # Left side: Time and icon (increased padding for taller card)
            left_frame = ttk.Frame(card_frame)
            left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=12)
            
            icon_label = ttk.Label(
                left_frame,
                font=('Arial', 20)
            )
            icon_label.pack()
            
            time_label = ttk.Label(
                left_frame,
                text=time_str,
                font=('Arial', 11, 'bold')
            )
            time_label.pack()
            
            # Right side: Title and description (increased padding for taller card)
            right_frame = ttk.Frame(card_frame)
            right_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=12)
            
            title_label = ttk.Label(
                right_frame,
                text=event.get('title', 'Untitled Event'),
                font=('Arial', 14, 'bold'),
                foreground=color
            )
            title_label.pack(anchor=tk.W)
            
            if event.get('description'):
                desc_label = ttk.Label(
                    right_frame,
                    text=event['description'],
                    font=('Arial', 10),
                    foreground='gray',
                    wraplength=400
                )
                desc_label.pack(anchor=tk.W, pady=(2, 0))
            
            if event.get('location'):
                loc_label = ttk.Label(
                    right_frame,
                    text=f"{event['location']}",
                    font=('Arial', 9),
                    foreground='darkblue'
                )
                loc_label.pack(anchor=tk.W, pady=(2, 0))
            
            # Category badge
            category_label = ttk.Label(
                right_frame,
                text=category_info.get('name', category),
                font=('Arial', 8),
                foreground='white',
                background=color,
                padding=2
            )
            category_label.pack(anchor=tk.W, pady=(5, 0))
            
            if task_frame is not None:
                for w in [left_frame, right_frame, title_label, time_label, icon_label, category_label]:
                    w.bind('<Button-1>', lambda e, ev=event, f=task_frame: self._show_event_detail_inline(f, ev))
                for w in right_frame.winfo_children():
                    w.bind('<Button-1>', lambda e, ev=event, f=task_frame: self._show_event_detail_inline(f, ev))
            
        except Exception as e:
            logger.error(f"Error creating event card: {e}")
    
    def _show_event_detail_inline(self, frame: ttk.Frame, event: Dict):
        """Replace Today's Tasks content with event detail/edit form (Back, Remove, Save Changes)."""
        content_swap = frame._content_swap
        for w in content_swap.winfo_children():
            w.destroy()
        
        def on_done(action: str):
            self._hide_event_detail_inline(frame, action)
        
        EventDetailEditInlineForm(content_swap, self.calendar_service, event, on_done=on_done)
    
    def _hide_event_detail_inline(self, frame: ttk.Frame, action: str):
        """Close event detail form and restore task list (today's or day view); refresh if saved or removed."""
        content_swap = frame._content_swap
        for w in content_swap.winfo_children():
            w.destroy()
        if getattr(frame, '_day_date', None) is not None:
            self._build_day_tasks_content(frame)
        else:
            self._build_todays_tasks_content(frame, content_swap)
        if action in ('saved', 'removed'):
            top = frame.winfo_toplevel()
            if hasattr(top, '_refresh_calendar'):
                try:
                    top._refresh_calendar()
                except Exception:
                    pass
    
    def _refresh_todays_tasks(self, frame: ttk.Frame):
        """Refresh today's tasks display (no-op if add-event form is currently shown)."""
        if hasattr(frame, '_events_container') and frame._events_container.winfo_exists():
            self._load_todays_tasks(frame._events_container, frame)
            if hasattr(frame, '_canvas') and frame._canvas.winfo_exists():
                frame._canvas.update_idletasks()
    
    def create_calendar_month_view(self, parent) -> ttk.Frame:
        """
        Create calendar month view. Clicking a date opens a day view (tasks for that day)
        with add/remove/modify like Today's Tasks; Back returns to the month grid.
        """
        frame = ttk.LabelFrame(parent, text="Calendar", padding="4")
        frame.pack(fill=tk.BOTH, expand=True)
        
        nav_frame = ttk.Frame(frame)
        nav_frame.pack(fill=tk.X, pady=(0, 3))
        
        self.current_date = date.today()
        
        prev_btn = tk.Button(
            nav_frame, text="◀ Previous",
            command=lambda: self._change_month(frame, -1),
            font=('Arial', 10), bg='lightgray', width=10
        )
        prev_btn.pack(side=tk.LEFT)
        
        month_label = ttk.Label(nav_frame, text="", font=('Arial', 12, 'bold'))
        month_label.pack(side=tk.LEFT, expand=True)
        frame._month_label = month_label
        
        next_btn = tk.Button(
            nav_frame, text="Next ▶",
            command=lambda: self._change_month(frame, 1),
            font=('Arial', 10), bg='lightgray', width=10
        )
        next_btn.pack(side=tk.RIGHT)
        
        today_btn = tk.Button(
            nav_frame, text="Today",
            command=lambda: self._go_to_today(frame),
            font=('Arial', 10), bg='lightblue', width=8
        )
        today_btn.pack(side=tk.RIGHT, padx=(0, 10))
        
        # Swappable: either month grid or day view for selected date
        content_swap = ttk.Frame(frame)
        content_swap.pack(fill=tk.BOTH, expand=True)
        frame._content_swap = content_swap
        
        self._build_calendar_month_content(frame)
        
        return frame
    
    def _build_calendar_month_content(self, frame: ttk.Frame):
        """Build month grid inside frame._content_swap. Uses grid with fixed-size cells to fit dashboard."""
        for w in frame._content_swap.winfo_children():
            w.destroy()
        calendar_frame = ttk.Frame(frame._content_swap)
        calendar_frame.pack(fill=tk.BOTH, expand=True)
        # Uniform columns (fixed equal cell width): stretch so Mon touches left, Sun touches right
        for c in range(7):
            calendar_frame.columnconfigure(c, uniform='day', weight=1)
        # Uniform rows (fixed equal cell height)
        for r in range(7):  # header + up to 6 weeks
            calendar_frame.rowconfigure(r, uniform='week', weight=1, minsize=36)
        frame._calendar_frame = calendar_frame
        self._load_calendar_month(frame)
    
    def _change_month(self, frame: ttk.Frame, delta: int):
        """Change displayed month"""
        if delta == -1:
            if self.current_date.month == 1:
                self.current_date = self.current_date.replace(year=self.current_date.year - 1, month=12)
            else:
                self.current_date = self.current_date.replace(month=self.current_date.month - 1)
        else:
            if self.current_date.month == 12:
                self.current_date = self.current_date.replace(year=self.current_date.year + 1, month=1)
            else:
                self.current_date = self.current_date.replace(month=self.current_date.month + 1)
        
        self._load_calendar_month(frame)
    
    def _go_to_today(self, frame: ttk.Frame):
        """Go to current month"""
        self.current_date = date.today()
        self._load_calendar_month(frame)
    
    def _load_calendar_month(self, frame: ttk.Frame):
        """Load and display calendar month"""
        try:
            # Clear existing calendar
            for widget in frame._calendar_frame.winfo_children():
                widget.destroy()
            
            # Update month label
            month_text = self.current_date.strftime("%B %Y")
            frame._month_label.config(text=month_text)
            
            # Get month events
            month_events = self.calendar_service.get_month_events(
                self.current_date.year,
                self.current_date.month
            )
            
            # Create calendar (grid with fixed-size cells so month fits dashboard)
            cal = calendar.monthcalendar(self.current_date.year, self.current_date.month)
            cf = frame._calendar_frame
            today_ref = date.today()
            
            # Day headers in row 0
            headers = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
            for col, header in enumerate(headers):
                label = ttk.Label(cf, text=header, font=('Arial', 15, 'bold'))
                label.grid(row=0, column=col, sticky='nsew', padx=1, pady=1)
            
            # Calendar days: each week is a row, each day is a column
            for week_row, week in enumerate(cal):
                row = week_row + 1
                for col, day in enumerate(week):
                    if day == 0:
                        empty = ttk.Frame(cf)
                        empty.grid(row=row, column=col, sticky='nsew', padx=1, pady=1)
                        continue
                    
                    day_date = date(self.current_date.year, self.current_date.month, day)
                    is_today = (day_date == today_ref)
                    
                    # Same frame style for all days (no white highlight for today)
                    day_frame = ttk.Frame(cf, relief=tk.RAISED, borderwidth=1)
                    content_parent = day_frame
                    if is_today:
                        # Optional: subtle today indicator via border (reuse same frame)
                        pass
                    
                    day_frame.grid(row=row, column=col, sticky='nsew', padx=1, pady=1)
                    
                    # Day number
                    day_label = ttk.Label(
                        content_parent,
                        text=str(day),
                        font=('Arial', 15, 'bold' if is_today else 'normal')
                    )
                    day_label.pack(anchor=tk.NW, padx=2, pady=2)
                    if is_today:
                        ttk.Label(content_parent, text="Today", font=('Arial', 7), foreground='#3498DB').pack(anchor=tk.NW, padx=2)
                    
                    # Show events as colored dots (one dot per event)
                    if day in month_events:
                        events = month_events[day]
                        dots_frame = ttk.Frame(content_parent)
                        dots_frame.pack(anchor=tk.W, padx=2, pady=(2, 0))
                        for ev in events[:8]:  # Show up to 8 dots
                            cat = ev.get('category', 'general')
                            cat_info = EVENT_CATEGORIES.get(cat, {})
                            ev_color = cat_info.get('color', '#4285F4')
                            # Create a colored dot using a small label with a filled circle character
                            dot_label = tk.Label(
                                dots_frame,
                                text="●",
                                font=('Arial', 10),
                                fg=ev_color,
                                bg='white'  # Default background for ttk frames
                            )
                            dot_label.pack(side=tk.LEFT, padx=1)
                        if len(events) > 8:
                            more_label = ttk.Label(
                                dots_frame,
                                text=f"+{len(events) - 8}",
                                font=('Arial', 7),
                                foreground='gray'
                            )
                            more_label.pack(side=tk.LEFT, padx=2)
                    
                    day_frame.bind('<Button-1>', lambda e, d=day_date: self._show_calendar_day_view(frame, d))
                    for widget in day_frame.winfo_children():
                        widget.bind('<Button-1>', lambda e, d=day_date: self._show_calendar_day_view(frame, d))
                        
        except Exception as e:
            logger.error(f"Error loading calendar month: {e}", exc_info=True)
    
    def _show_calendar_day_view(self, frame: ttk.Frame, day_date: date):
        """Replace calendar content with day view (tasks for day_date) with add/remove/modify and Back to Calendar."""
        for w in frame._content_swap.winfo_children():
            w.destroy()
        
        day_container = ttk.Frame(frame._content_swap)
        day_container.pack(fill=tk.BOTH, expand=True)
        day_container._day_date = day_date
        day_container._calendar_frame = frame
        day_container._calendar_gui = self
        
        header_row = ttk.Frame(day_container)
        header_row.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(
            header_row,
            text=f"Tasks for {day_date.strftime('%A, %B %d, %Y')}",
            font=('Arial', 12, 'bold')
        ).pack(side=tk.LEFT)
        back_btn = tk.Button(
            header_row,
            text="← Back to Calendar",
            command=lambda: self._show_calendar_month(frame),
            font=('Arial', 10),
            bg='lightblue',
            width=16
        )
        back_btn.pack(side=tk.RIGHT)
        
        swap_area = ttk.Frame(day_container)
        swap_area.pack(fill=tk.BOTH, expand=True)
        day_container._content_swap = swap_area
        
        self._build_day_tasks_content(day_container)
    
    def _show_calendar_month(self, frame: ttk.Frame):
        """Return from day view to month grid."""
        self._build_calendar_month_content(frame)
    
    def _build_day_tasks_content(self, day_ref):
        """Build event list + Add Event for day_ref._day_date inside day_ref._content_swap."""
        content_swap = day_ref._content_swap
        for w in content_swap.winfo_children():
            w.destroy()
        
        list_frame = ttk.Frame(content_swap)
        list_frame.pack(fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas = tk.Canvas(list_frame, yscrollcommand=scrollbar.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=canvas.yview)
        events_container = ttk.Frame(canvas)
        canvas_window = canvas.create_window((0, 0), window=events_container, anchor='nw')
        def _configure(e):
            canvas.configure(scrollregion=canvas.bbox('all'))
            canvas.itemconfig(canvas_window, width=e.width)
        events_container.bind('<Configure>', _configure)
        canvas.bind('<Configure>', _configure)
        day_ref._events_container = events_container
        day_ref._canvas = canvas
        
        self._load_day_tasks(events_container, day_ref._day_date, day_ref)
        
        add_btn = tk.Button(
            content_swap,
            text="➕ Add Event",
            command=lambda: self._show_add_event_inline_for_day(day_ref),
            font=('Arial', 11, 'bold'),
            bg='lightgreen',
            height=2
        )
        add_btn.pack(fill=tk.X, pady=(5, 0))
    
    def _load_day_tasks(self, container: ttk.Frame, day_date: date, task_frame: ttk.Frame):
        """Load and display events for the given day; event cards are clickable to edit/remove."""
        try:
            for widget in container.winfo_children():
                widget.destroy()
            start_dt = datetime.combine(day_date, datetime.min.time())
            end_dt = start_dt + timedelta(days=1)
            events = self.calendar_service.get_events_by_date_range(start_dt, end_dt)
            if not events:
                ttk.Label(
                    container,
                    text=f"No events scheduled for {day_date.strftime('%B %d, %Y')}",
                    font=('Arial', 12),
                    foreground='gray'
                ).pack(pady=10)
                return
            events.sort(key=lambda x: datetime.fromisoformat(x['start_time']))
            for event in events:
                self._create_event_card(container, event, task_frame)
        except Exception as e:
            logger.error(f"Error loading day tasks: {e}", exc_info=True)
            ttk.Label(container, text=f"Error: {e}", font=('Arial', 10), foreground='red').pack(pady=5)
    
    def _show_add_event_inline_for_day(self, day_ref):
        """Show add-event form in day view with default date = day_ref._day_date; on done refresh day list."""
        content_swap = day_ref._content_swap
        for w in content_swap.winfo_children():
            w.destroy()
        
        def on_done(success: bool, result=None):
            for w in content_swap.winfo_children():
                w.destroy()
            self._build_day_tasks_content(day_ref)
            if success:
                top = day_ref.winfo_toplevel()
                if hasattr(top, '_refresh_calendar'):
                    try:
                        top._refresh_calendar()
                    except Exception:
                        pass
        
        default_date = day_ref._day_date.strftime("%Y-%m-%d")
        form = EventCreationInlineForm(content_swap, self.calendar_service, on_done=on_done)
        form.date_var.set(default_date)
        form.end_date_var.set(default_date)
    
class EventCreationInlineForm:
    """
    Inline form for creating a calendar event, built inside the given parent
    (e.g. Today's Tasks content area). Calls on_done(success, result) when
    Cancel or Save Event is clicked.
    """
    
    def __init__(self, parent: ttk.Frame, calendar_service: CalendarService,
                 on_done: Callable[[bool, Optional[Dict]], None], event: Dict = None):
        self.calendar_service = calendar_service
        self.on_done = on_done
        self.parent = parent
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        
        # Main container: scrollable form + fixed buttons
        canvas = tk.Canvas(parent, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent)
        form_inner = ttk.Frame(canvas)
        form_inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas_window = canvas.create_window((0, 0), window=form_inner, anchor='nw')
        def _on_canvas_configure(event):
            canvas.itemconfig(canvas_window, width=event.width)
        canvas.bind('<Configure>', _on_canvas_configure)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.configure(command=canvas.yview)
        canvas.grid(row=0, column=0, sticky='nsew')
        scrollbar.grid(row=0, column=1, sticky='ns')
        parent.rowconfigure(0, weight=1)
        parent.columnconfigure(0, weight=1)
        
        # Title
        ttk.Label(form_inner, text="Title:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.title_var = tk.StringVar()
        ttk.Entry(form_inner, textvariable=self.title_var, font=('Arial', 11), width=40).pack(fill=tk.X, padx=10, pady=(0, 10))
        
        # Quick Add
        ttk.Label(form_inner, text="Quick Add:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        quick_frame = ttk.Frame(form_inner)
        quick_frame.pack(fill=tk.X, padx=10, pady=(0, 10))
        quick_categories = calendar_service.get_quick_add_categories()
        for i, (cat_id, cat_info) in enumerate(quick_categories.items()):
            btn = tk.Button(
                quick_frame, text=f"{cat_info['icon']} {cat_info['name']}",
                command=lambda c=cat_id: self._quick_select_category(c),
                font=('Arial', 9), bg=cat_info['color'], fg='white', width=12
            )
            btn.grid(row=i // 4, column=i % 4, padx=2, pady=2)
        
        # Category
        ttk.Label(form_inner, text="Category:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.category_var = tk.StringVar(value='general')
        ttk.Combobox(
            form_inner, textvariable=self.category_var,
            values=list(EVENT_CATEGORIES.keys()), state='readonly',
            font=('Arial', 11), width=37
        ).pack(fill=tk.X, padx=10, pady=(0, 10))
        
        # Start date
        ttk.Label(form_inner, text="Start Date:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.date_var = tk.StringVar(value=date.today().strftime("%Y-%m-%d"))
        ttk.Entry(form_inner, textvariable=self.date_var, font=('Arial', 11), width=40).pack(fill=tk.X, padx=10, pady=(0, 4))
        ttk.Label(form_inner, text="Format: YYYY-MM-DD", font=('Arial', 8), foreground='gray').pack(anchor=tk.W, padx=10)
        
        # Start time
        ttk.Label(form_inner, text="Start Time:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.time_var = tk.StringVar(value="09:00")
        time_f = ttk.Frame(form_inner)
        time_f.pack(fill=tk.X, padx=10, pady=(0, 4))
        ttk.Entry(time_f, textvariable=self.time_var, font=('Arial', 11), width=15).pack(side=tk.LEFT)
        ttk.Label(time_f, text="HH:MM (24-hour)", font=('Arial', 8), foreground='gray').pack(side=tk.LEFT, padx=10)
        
        # End date
        ttk.Label(form_inner, text="End Date:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.end_date_var = tk.StringVar(value=date.today().strftime("%Y-%m-%d"))
        ttk.Entry(form_inner, textvariable=self.end_date_var, font=('Arial', 11), width=40).pack(fill=tk.X, padx=10, pady=(0, 4))
        
        # End time
        ttk.Label(form_inner, text="End Time:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.end_time_var = tk.StringVar(value="10:00")
        end_time_f = ttk.Frame(form_inner)
        end_time_f.pack(fill=tk.X, padx=10, pady=(0, 10))
        ttk.Entry(end_time_f, textvariable=self.end_time_var, font=('Arial', 11), width=15).pack(side=tk.LEFT)
        ttk.Label(end_time_f, text="HH:MM (24-hour)", font=('Arial', 8), foreground='gray').pack(side=tk.LEFT, padx=10)
        
        self.all_day_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(form_inner, text="All Day Event", variable=self.all_day_var).pack(anchor=tk.W, padx=10, pady=(0, 10))
        
        # Description
        ttk.Label(form_inner, text="Description:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.desc_text = tk.Text(form_inner, height=4, font=('Arial', 10), width=40)
        self.desc_text.pack(fill=tk.X, padx=10, pady=(0, 10))
        
        # Location
        ttk.Label(form_inner, text="Location:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.location_var = tk.StringVar()
        ttk.Entry(form_inner, textvariable=self.location_var, font=('Arial', 11), width=40).pack(fill=tk.X, padx=10, pady=(0, 10))
        
        # Reminder (default 60 minutes before event)
        ttk.Label(form_inner, text="Reminder (minutes before):", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.reminder_var = tk.IntVar(value=60)
        ttk.Spinbox(form_inner, from_=0, to=1440, textvariable=self.reminder_var, font=('Arial', 11), width=15).pack(anchor=tk.W, padx=10, pady=(0, 16))
        
        # Buttons (fixed at bottom of parent)
        button_frame = ttk.Frame(parent)
        button_frame.grid(row=1, column=0, columnspan=2, sticky='ew', padx=10, pady=(0, 12))
        button_frame.columnconfigure(0, weight=1)
        button_frame.columnconfigure(1, weight=1)
        
        cancel_btn = tk.Button(
            button_frame, text="Cancel",
            command=lambda: on_done(False, None),
            font=('Arial', 11), bg='lightcoral', width=12, height=2
        )
        cancel_btn.grid(row=0, column=0, padx=5)
        save_btn = tk.Button(
            button_frame, text="Save Event",
            command=self._save_event,
            font=('Arial', 11, 'bold'), bg='lightgreen', width=12, height=2
        )
        save_btn.grid(row=0, column=1, padx=5)
        
        if event:
            self._load_event_data(event)
    
    def _quick_select_category(self, category: str):
        self.category_var.set(category)
        cat_info = EVENT_CATEGORIES.get(category, {})
        if not self.title_var.get():
            self.title_var.set(cat_info.get('name', category))
    
    def _load_event_data(self, event: Dict):
        try:
            self.title_var.set(event.get('title', ''))
            self.category_var.set(event.get('category', 'general'))
            self.location_var.set(event.get('location', ''))
            self.desc_text.insert('1.0', event.get('description', ''))
            self.reminder_var.set(event.get('reminder_minutes', 60))
            start_time = datetime.fromisoformat(event['start_time'])
            self.date_var.set(start_time.strftime("%Y-%m-%d"))
            self.time_var.set(start_time.strftime("%H:%M"))
            if event.get('end_time'):
                end_time = datetime.fromisoformat(event['end_time'])
                self.end_date_var.set(end_time.strftime("%Y-%m-%d"))
                self.end_time_var.set(end_time.strftime("%H:%M"))
            self.all_day_var.set(event.get('all_day', False))
        except Exception as e:
            logger.error(f"Error loading event data: {e}")
    
    def _save_event(self):
        try:
            title = self.title_var.get().strip()
            if not title:
                messagebox.showerror("Error", "Title is required")
                return
            
            date_str = self.date_var.get().strip()
            time_str = self.time_var.get().strip()
            end_date_str = self.end_date_var.get().strip()
            end_time_str = self.end_time_var.get().strip()
            
            try:
                event_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except ValueError:
                messagebox.showerror("Error", "Invalid start date. Use YYYY-MM-DD")
                return
            try:
                end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
            except ValueError:
                messagebox.showerror("Error", "Invalid end date. Use YYYY-MM-DD")
                return
            
            if self.all_day_var.get():
                start_time = datetime.combine(event_date, datetime.min.time())
                end_time = datetime.combine(end_date, datetime.max.time().replace(microsecond=0))
            else:
                try:
                    time_obj = datetime.strptime(time_str, "%H:%M").time()
                    start_time = datetime.combine(event_date, time_obj)
                except ValueError:
                    messagebox.showerror("Error", "Invalid start time. Use HH:MM (24-hour)")
                    return
                try:
                    end_time_obj = datetime.strptime(end_time_str, "%H:%M").time()
                    end_time = datetime.combine(end_date, end_time_obj)
                except ValueError:
                    messagebox.showerror("Error", "Invalid end time. Use HH:MM (24-hour)")
                    return
                if end_time <= start_time:
                    messagebox.showerror("Error", "End time must be after start time")
                    return
            
            event_id = self.calendar_service.create_event(
                title=title,
                start_time=start_time,
                end_time=end_time,
                description=self.desc_text.get('1.0', tk.END).strip(),
                location=self.location_var.get().strip(),
                category=self.category_var.get(),
                all_day=self.all_day_var.get(),
                reminder_minutes=self.reminder_var.get()
            )
            if event_id:
                messagebox.showinfo("Success", f"Event '{title}' created successfully!")
                self.on_done(True, {'id': event_id, 'title': title})
            else:
                messagebox.showerror("Error", "Failed to create event")
        except Exception as e:
            logger.error(f"Error saving event: {e}", exc_info=True)
            messagebox.showerror("Error", f"Failed to save event: {e}")


class EventDetailEditInlineForm:
    """
    Inline form for viewing/editing an existing event. Same layout as creation form.
    Buttons: Back, Remove Event, Save Changes.
    """
    
    def __init__(self, parent: ttk.Frame, calendar_service: CalendarService, event: Dict,
                 on_done: Callable[[str], None]):
        self.calendar_service = calendar_service
        self.event = event
        self.event_id = event.get('id')
        self.on_done = on_done
        self.parent = parent
        if not self.event_id:
            logger.error("EventDetailEditInlineForm: event has no id")
            on_done('back')
            return
        
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        
        canvas = tk.Canvas(parent, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent)
        form_inner = ttk.Frame(canvas)
        form_inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas_window = canvas.create_window((0, 0), window=form_inner, anchor='nw')
        def _on_canvas_configure(ev):
            canvas.itemconfig(canvas_window, width=ev.width)
        canvas.bind('<Configure>', _on_canvas_configure)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.configure(command=canvas.yview)
        canvas.grid(row=0, column=0, sticky='nsew')
        scrollbar.grid(row=0, column=1, sticky='ns')
        parent.rowconfigure(0, weight=1)
        parent.columnconfigure(0, weight=1)
        
        ttk.Label(form_inner, text="Title:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.title_var = tk.StringVar()
        ttk.Entry(form_inner, textvariable=self.title_var, font=('Arial', 11), width=40).pack(fill=tk.X, padx=10, pady=(0, 10))
        
        ttk.Label(form_inner, text="Quick Add:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        quick_frame = ttk.Frame(form_inner)
        quick_frame.pack(fill=tk.X, padx=10, pady=(0, 10))
        quick_categories = calendar_service.get_quick_add_categories()
        for i, (cat_id, cat_info) in enumerate(quick_categories.items()):
            btn = tk.Button(
                quick_frame, text=f"{cat_info['icon']} {cat_info['name']}",
                command=lambda c=cat_id: self._quick_select_category(c),
                font=('Arial', 9), bg=cat_info['color'], fg='white', width=12
            )
            btn.grid(row=i // 4, column=i % 4, padx=2, pady=2)
        
        ttk.Label(form_inner, text="Category:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.category_var = tk.StringVar(value='general')
        ttk.Combobox(
            form_inner, textvariable=self.category_var,
            values=list(EVENT_CATEGORIES.keys()), state='readonly',
            font=('Arial', 11), width=37
        ).pack(fill=tk.X, padx=10, pady=(0, 10))
        
        ttk.Label(form_inner, text="Start Date:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.date_var = tk.StringVar(value=date.today().strftime("%Y-%m-%d"))
        ttk.Entry(form_inner, textvariable=self.date_var, font=('Arial', 11), width=40).pack(fill=tk.X, padx=10, pady=(0, 4))
        ttk.Label(form_inner, text="Format: YYYY-MM-DD", font=('Arial', 8), foreground='gray').pack(anchor=tk.W, padx=10)
        
        ttk.Label(form_inner, text="Start Time:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.time_var = tk.StringVar(value="09:00")
        time_f = ttk.Frame(form_inner)
        time_f.pack(fill=tk.X, padx=10, pady=(0, 4))
        ttk.Entry(time_f, textvariable=self.time_var, font=('Arial', 11), width=15).pack(side=tk.LEFT)
        ttk.Label(time_f, text="HH:MM (24-hour)", font=('Arial', 8), foreground='gray').pack(side=tk.LEFT, padx=10)
        
        ttk.Label(form_inner, text="End Date:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.end_date_var = tk.StringVar(value=date.today().strftime("%Y-%m-%d"))
        ttk.Entry(form_inner, textvariable=self.end_date_var, font=('Arial', 11), width=40).pack(fill=tk.X, padx=10, pady=(0, 4))
        
        ttk.Label(form_inner, text="End Time:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.end_time_var = tk.StringVar(value="10:00")
        end_time_f = ttk.Frame(form_inner)
        end_time_f.pack(fill=tk.X, padx=10, pady=(0, 10))
        ttk.Entry(end_time_f, textvariable=self.end_time_var, font=('Arial', 11), width=15).pack(side=tk.LEFT)
        ttk.Label(end_time_f, text="HH:MM (24-hour)", font=('Arial', 8), foreground='gray').pack(side=tk.LEFT, padx=10)
        
        self.all_day_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(form_inner, text="All Day Event", variable=self.all_day_var).pack(anchor=tk.W, padx=10, pady=(0, 10))
        
        ttk.Label(form_inner, text="Description:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.desc_text = tk.Text(form_inner, height=4, font=('Arial', 10), width=40)
        self.desc_text.pack(fill=tk.X, padx=10, pady=(0, 10))
        
        ttk.Label(form_inner, text="Location:", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.location_var = tk.StringVar()
        ttk.Entry(form_inner, textvariable=self.location_var, font=('Arial', 11), width=40).pack(fill=tk.X, padx=10, pady=(0, 10))
        
        ttk.Label(form_inner, text="Reminder (minutes before):", font=('Arial', 11, 'bold')).pack(anchor=tk.W, padx=10, pady=(10, 2))
        self.reminder_var = tk.IntVar(value=60)
        ttk.Spinbox(form_inner, from_=0, to=1440, textvariable=self.reminder_var, font=('Arial', 11), width=15).pack(anchor=tk.W, padx=10, pady=(0, 16))
        
        button_frame = ttk.Frame(parent)
        button_frame.grid(row=1, column=0, columnspan=2, sticky='ew', padx=10, pady=(0, 12))
        button_frame.columnconfigure(0, weight=1)
        button_frame.columnconfigure(1, weight=1)
        button_frame.columnconfigure(2, weight=1)
        
        back_btn = tk.Button(
            button_frame, text="Back",
            command=lambda: on_done('back'),
            font=('Arial', 11), bg='lightgray', width=10, height=2
        )
        back_btn.grid(row=0, column=0, padx=3)
        remove_btn = tk.Button(
            button_frame, text="Remove Event",
            command=self._remove_event,
            font=('Arial', 11), bg='lightcoral', width=12, height=2
        )
        remove_btn.grid(row=0, column=1, padx=3)
        save_btn = tk.Button(
            button_frame, text="Save Changes",
            command=self._save_changes,
            font=('Arial', 11, 'bold'), bg='lightgreen', width=12, height=2
        )
        save_btn.grid(row=0, column=2, padx=3)
        
        self._load_event_data(event)
    
    def _quick_select_category(self, category: str):
        self.category_var.set(category)
        cat_info = EVENT_CATEGORIES.get(category, {})
        if not self.title_var.get():
            self.title_var.set(cat_info.get('name', category))
    
    def _load_event_data(self, event: Dict):
        try:
            self.title_var.set(event.get('title', ''))
            self.category_var.set(event.get('category', 'general'))
            self.location_var.set(event.get('location', ''))
            self.desc_text.insert('1.0', event.get('description', ''))
            self.reminder_var.set(event.get('reminder_minutes', 60))
            start_time = datetime.fromisoformat(event['start_time'])
            self.date_var.set(start_time.strftime("%Y-%m-%d"))
            self.time_var.set(start_time.strftime("%H:%M"))
            if event.get('end_time'):
                end_time = datetime.fromisoformat(event['end_time'])
                self.end_date_var.set(end_time.strftime("%Y-%m-%d"))
                self.end_time_var.set(end_time.strftime("%H:%M"))
            self.all_day_var.set(event.get('all_day', False))
        except Exception as e:
            logger.error(f"Error loading event data: {e}")
    
    def _remove_event(self):
        if not messagebox.askyesno("Remove Event", "Remove this event?", parent=self.parent.winfo_toplevel()):
            return
        try:
            if self.calendar_service.delete_event(self.event_id):
                messagebox.showinfo("Removed", "Event removed.")
                self.on_done('removed')
            else:
                messagebox.showerror("Error", "Failed to remove event")
        except Exception as e:
            logger.error(f"Error removing event: {e}")
            messagebox.showerror("Error", f"Failed to remove event: {e}")
    
    def _save_changes(self):
        try:
            title = self.title_var.get().strip()
            if not title:
                messagebox.showerror("Error", "Title is required")
                return
            date_str = self.date_var.get().strip()
            time_str = self.time_var.get().strip()
            end_date_str = self.end_date_var.get().strip()
            end_time_str = self.end_time_var.get().strip()
            try:
                event_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            except ValueError:
                messagebox.showerror("Error", "Invalid start date. Use YYYY-MM-DD")
                return
            try:
                end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
            except ValueError:
                messagebox.showerror("Error", "Invalid end date. Use YYYY-MM-DD")
                return
            if self.all_day_var.get():
                start_time = datetime.combine(event_date, datetime.min.time())
                end_time = datetime.combine(end_date, datetime.max.time().replace(microsecond=0))
            else:
                try:
                    time_obj = datetime.strptime(time_str, "%H:%M").time()
                    start_time = datetime.combine(event_date, time_obj)
                except ValueError:
                    messagebox.showerror("Error", "Invalid start time. Use HH:MM (24-hour)")
                    return
                try:
                    end_time_obj = datetime.strptime(end_time_str, "%H:%M").time()
                    end_time = datetime.combine(end_date, end_time_obj)
                except ValueError:
                    messagebox.showerror("Error", "Invalid end time. Use HH:MM (24-hour)")
                    return
                if end_time <= start_time:
                    messagebox.showerror("Error", "End time must be after start time")
                    return
            ok = self.calendar_service.update_event(
                self.event_id,
                title=title,
                start_time=start_time,
                end_time=end_time,
                description=self.desc_text.get('1.0', tk.END).strip(),
                location=self.location_var.get().strip(),
                category=self.category_var.get(),
                all_day=self.all_day_var.get(),
                reminder_minutes=self.reminder_var.get()
            )
            if ok:
                messagebox.showinfo("Saved", "Event updated.")
                self.on_done('saved')
            else:
                messagebox.showerror("Error", "Failed to update event")
        except Exception as e:
            logger.error(f"Error saving changes: {e}", exc_info=True)
            messagebox.showerror("Error", f"Failed to save: {e}")


class MedicationConfirmInlineForm:
    """Inline (non-Toplevel) confirmation form for a parsed medication
    schedule. Built inside an existing parent ``ttk.Frame`` (typically the
    Today's Tasks ``_content_swap`` area), so it inherits the parent
    window's geometry / WM behaviour and avoids the Toplevel-positioning
    and keyboard z-order pitfalls of the modal dialog version.

    Calls ``on_done(outcome)`` exactly once when the user finishes:
        - dict   : Save - same shape as MedicationConfirmDialog.show().
        - "rescan": Re-scan was clicked; caller should re-open the OCR.
        - None   : Cancel was clicked.
    """

    LABEL_FONT = ('Arial', 16, 'bold')
    FIELD_FONT = ('Arial', 16)
    BUTTON_FONT = ('Arial', 14, 'bold')

    def __init__(
        self,
        parent: ttk.Frame,
        ocr_text: str = "",
        schedule: Optional[MedicationSchedule] = None,
        on_done: Optional[Callable[[Union[Dict[str, Any], str, None]], None]] = None,
    ):
        self.parent = parent
        self.ocr_text: str = ocr_text or ""
        self.schedule: Optional[MedicationSchedule] = schedule
        self._on_done = on_done
        self._fired = False
        self._build_ui()

    # ---------- defaults (same logic as MedicationConfirmDialog) ----------

    def _default_name(self) -> str:
        for raw_line in (self.ocr_text or "").splitlines():
            cleaned = re.sub(r"[^A-Za-z\u4e00-\u9fff\s\-]+", " ", raw_line).strip()
            cleaned = re.sub(r"\s+", " ", cleaned)
            if len(cleaned) >= 2:
                return cleaned[:60]
        return "Medication"

    def _default_mode_and_value(self) -> tuple:
        sch = self.schedule
        if sch is not None:
            if sch.times_per_day:
                return "times_per_day", int(sch.times_per_day)
            if sch.interval_hours:
                return "interval_hours", int(sch.interval_hours)
        return "times_per_day", 1

    def _default_portion(self) -> str:
        if self.schedule is not None and self.schedule.portion_text:
            return self.schedule.portion_text
        return ""

    # ---------- build ----------

    def _build_ui(self) -> None:
        parent = self.parent
        for w in parent.winfo_children():
            w.destroy()

        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        # Top: scrollable form. Bottom: action buttons (always visible).
        # We use grid on the parent so the button row stays pinned and
        # the scrollable canvas takes the remaining vertical space.
        scroll_holder = ttk.Frame(parent)
        scroll_holder.grid(row=0, column=0, sticky='nsew')
        btn_frame = ttk.Frame(parent, padding=(16, 8, 16, 12))
        btn_frame.grid(row=1, column=0, sticky='ew')

        scroll_holder.columnconfigure(0, weight=1)
        scroll_holder.rowconfigure(0, weight=1)

        canvas = tk.Canvas(scroll_holder, highlightthickness=0)
        vsb = ttk.Scrollbar(scroll_holder, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        canvas.grid(row=0, column=0, sticky='nsew')
        vsb.grid(row=0, column=1, sticky='ns')

        outer = ttk.Frame(canvas, padding=16)
        canvas_window = canvas.create_window((0, 0), window=outer, anchor='nw')

        def _on_outer_configure(_event=None):
            try:
                canvas.configure(scrollregion=canvas.bbox('all'))
            except Exception:
                pass

        def _on_canvas_configure(event):
            try:
                canvas.itemconfigure(canvas_window, width=event.width)
            except Exception:
                pass

        outer.bind('<Configure>', _on_outer_configure)
        canvas.bind('<Configure>', _on_canvas_configure)

        def _on_wheel(event):
            try:
                if hasattr(event, 'delta') and event.delta:
                    canvas.yview_scroll(int(-event.delta / 120), 'units')
                elif getattr(event, 'num', None) == 4:
                    canvas.yview_scroll(-1, 'units')
                elif getattr(event, 'num', None) == 5:
                    canvas.yview_scroll(1, 'units')
            except Exception:
                pass

        canvas.bind('<Enter>',
                    lambda _e: (canvas.bind_all('<MouseWheel>', _on_wheel),
                                canvas.bind_all('<Button-4>', _on_wheel),
                                canvas.bind_all('<Button-5>', _on_wheel)))
        canvas.bind('<Leave>',
                    lambda _e: (canvas.unbind_all('<MouseWheel>'),
                                canvas.unbind_all('<Button-4>'),
                                canvas.unbind_all('<Button-5>')))

        self._scroll_canvas = canvas

        title = ttk.Label(
            outer,
            text="Confirm Medication Schedule",
            font=('Arial', 18, 'bold'),
        )
        title.grid(row=0, column=0, columnspan=2, sticky='w', pady=(0, 12))

        row = 1

        ttk.Label(outer, text="Medication name:", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        self.name_var = tk.StringVar(value=self._default_name())
        tk.Entry(outer, textvariable=self.name_var, font=self.FIELD_FONT, width=32)\
            .grid(row=row, column=1, sticky='ew', pady=6, padx=(8, 0))
        row += 1

        ttk.Label(outer, text="Dosage / portion:", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        self.portion_var = tk.StringVar(value=self._default_portion())
        tk.Entry(outer, textvariable=self.portion_var, font=self.FIELD_FONT, width=32)\
            .grid(row=row, column=1, sticky='ew', pady=6, padx=(8, 0))
        row += 1

        # Frequency
        ttk.Label(outer, text="Frequency:", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='nw', pady=6)
        freq_frame = ttk.Frame(outer)
        freq_frame.grid(row=row, column=1, sticky='ew', pady=6, padx=(8, 0))

        mode_default, _ = self._default_mode_and_value()
        self.mode_var = tk.StringVar(value=mode_default)

        sch = self.schedule
        times_init = int(sch.times_per_day) if (sch and sch.times_per_day) else 1
        hours_init = int(sch.interval_hours) if (sch and sch.interval_hours) else 8
        self.times_value_var = tk.IntVar(value=times_init)
        self.hours_value_var = tk.IntVar(value=hours_init)

        tk.Radiobutton(
            freq_frame, text="Times per day",
            variable=self.mode_var, value="times_per_day",
            font=self.FIELD_FONT, command=self._refresh_freq_state,
        ).grid(row=0, column=0, sticky='w')
        self.times_spin = tk.Spinbox(
            freq_frame, from_=1, to=6, textvariable=self.times_value_var,
            font=self.FIELD_FONT, width=4,
        )
        self.times_spin.grid(row=0, column=1, sticky='w', padx=(8, 24))

        tk.Radiobutton(
            freq_frame, text="Every N hours",
            variable=self.mode_var, value="interval_hours",
            font=self.FIELD_FONT, command=self._refresh_freq_state,
        ).grid(row=0, column=2, sticky='w')
        self.hours_spin = tk.Spinbox(
            freq_frame, from_=1, to=24, textvariable=self.hours_value_var,
            font=self.FIELD_FONT, width=4,
        )
        self.hours_spin.grid(row=0, column=3, sticky='w', padx=(8, 0))

        self._refresh_freq_state()
        row += 1

        # Start date Y/M/D
        ttk.Label(outer, text="Start date (Y/M/D):", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        date_frame = ttk.Frame(outer)
        date_frame.grid(row=row, column=1, sticky='w', pady=6, padx=(8, 0))
        today = date.today()
        self.year_var = tk.IntVar(value=today.year)
        self.month_var = tk.IntVar(value=today.month)
        self.day_var = tk.IntVar(value=today.day)
        tk.Spinbox(date_frame, from_=2024, to=2099, textvariable=self.year_var,
                   font=self.FIELD_FONT, width=6).grid(row=0, column=0)
        tk.Spinbox(date_frame, from_=1, to=12, textvariable=self.month_var,
                   font=self.FIELD_FONT, width=4).grid(row=0, column=1, padx=(6, 0))
        tk.Spinbox(date_frame, from_=1, to=31, textvariable=self.day_var,
                   font=self.FIELD_FONT, width=4).grid(row=0, column=2, padx=(6, 0))
        row += 1

        # First dose time HH:MM (single Entry, accepts "08:00").
        ttk.Label(outer, text="First dose time (HH:MM):", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        time_frame = ttk.Frame(outer)
        time_frame.grid(row=row, column=1, sticky='w', pady=6, padx=(8, 0))
        self.time_var = tk.StringVar(value="08:00")
        ttk.Entry(time_frame, textvariable=self.time_var,
                  font=self.FIELD_FONT, width=10)\
            .grid(row=0, column=0)
        ttk.Label(time_frame, text="  HH:MM (24-hour, e.g. 08:00)",
                  font=('Arial', 9), foreground='gray')\
            .grid(row=0, column=1, padx=(8, 0))
        row += 1

        # Duration
        ttk.Label(outer, text="Duration (days):", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        self.days_var = tk.IntVar(value=7)
        tk.Spinbox(outer, from_=1, to=30, textvariable=self.days_var,
                   font=self.FIELD_FONT, width=6)\
            .grid(row=row, column=1, sticky='w', pady=6, padx=(8, 0))
        row += 1

        # Recognised text preview (read-only)
        ttk.Label(outer, text="Recognised label text:", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='nw', pady=(12, 6))
        text_box = tk.Text(outer, height=4, width=46, font=('Arial', 12), wrap='word')
        text_box.insert('1.0', (self.ocr_text or "(empty)")[:1000])
        text_box.config(state='disabled')
        text_box.grid(row=row, column=1, sticky='ew', pady=(12, 6), padx=(8, 0))
        row += 1

        outer.columnconfigure(1, weight=1)

        # ----- Action buttons (pinned at the bottom of the parent) -----
        btn_frame.columnconfigure(0, weight=1)
        btn_frame.columnconfigure(1, weight=1)
        btn_frame.columnconfigure(2, weight=1)
        tk.Button(
            btn_frame, text="Save to Calendar",
            command=self._on_save,
            font=self.BUTTON_FONT, bg='lightgreen', height=2,
        ).grid(row=0, column=0, sticky='ew', padx=(0, 6))
        tk.Button(
            btn_frame, text="Re-scan",
            command=self._on_rescan,
            font=self.BUTTON_FONT, bg='lightblue', height=2,
        ).grid(row=0, column=1, sticky='ew', padx=6)
        tk.Button(
            btn_frame, text="Cancel",
            command=self._on_cancel,
            font=self.BUTTON_FONT, bg='lightcoral', height=2,
        ).grid(row=0, column=2, sticky='ew', padx=(6, 0))

    # ---------- helpers ----------

    def _refresh_freq_state(self) -> None:
        if self.mode_var.get() == "times_per_day":
            self.times_spin.config(state='normal')
            self.hours_spin.config(state='disabled')
        else:
            self.times_spin.config(state='disabled')
            self.hours_spin.config(state='normal')

    def _fire(self, outcome: Union[Dict[str, Any], str, None]) -> None:
        if self._fired:
            return
        self._fired = True
        try:
            if self._on_done is not None:
                self._on_done(outcome)
        except Exception:
            logger.exception("MedicationConfirmInlineForm on_done callback failed")

    # ---------- handlers ----------

    def _on_save(self) -> None:
        parent_top = self.parent.winfo_toplevel()
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror(
                "Missing name",
                "Please enter a medication name.",
                parent=parent_top,
            )
            return
        portion = self.portion_var.get().strip()

        mode = self.mode_var.get()
        try:
            if mode == "times_per_day":
                value = int(self.times_value_var.get())
                if not (1 <= value <= 6):
                    raise ValueError("times per day must be 1..6")
            else:
                value = int(self.hours_value_var.get())
                if not (1 <= value <= 24):
                    raise ValueError("interval hours must be 1..24")
        except (ValueError, tk.TclError) as e:
            messagebox.showerror(
                "Invalid frequency",
                f"Please pick a valid frequency value.\n\n{e}",
                parent=parent_top,
            )
            return

        try:
            y = int(self.year_var.get())
            m = int(self.month_var.get())
            d = int(self.day_var.get())
            start_date_obj = date(y, m, d)
        except (ValueError, tk.TclError) as e:
            messagebox.showerror(
                "Invalid start date",
                f"Please pick a valid start date.\n\n{e}",
                parent=parent_top,
            )
            return

        try:
            time_str = self.time_var.get().strip()
            if ":" not in time_str:
                raise ValueError("missing ':' separator")
            hh_s, mm_s = time_str.split(":", 1)
            hh = int(hh_s.strip())
            mm = int(mm_s.strip())
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                raise ValueError("hour 0..23, minute 0..59")
            first_dose = dt_time(hour=hh, minute=mm)
        except (ValueError, tk.TclError) as e:
            messagebox.showerror(
                "Invalid time",
                f"Please enter the first-dose time as HH:MM "
                f"(24-hour), e.g. 08:00.\n\n{e}",
                parent=parent_top,
            )
            return

        try:
            days = int(self.days_var.get())
            if not (1 <= days <= 30):
                raise ValueError("duration must be 1..30 days")
        except (ValueError, tk.TclError) as e:
            messagebox.showerror(
                "Invalid duration",
                f"Please pick a valid duration in days.\n\n{e}",
                parent=parent_top,
            )
            return

        schedule = MedicationSchedule(
            portion_text=(portion or None),
            times_per_day=value if mode == "times_per_day" else None,
            interval_hours=value if mode == "interval_hours" else None,
            raw_text=self.ocr_text,
        )
        outcome = {
            "schedule": schedule,
            "name": name,
            "days": days,
            "start_dt": datetime.combine(start_date_obj, first_dose),
            "reminder_min": 60,
        }
        self._fire(outcome)

    def _on_rescan(self) -> None:
        self._fire("rescan")

    def _on_cancel(self) -> None:
        self._fire(None)


class MedicationConfirmDialog:
    """Touch-friendly modal Toplevel that lets the user confirm/edit a parsed
    medication schedule before events are written to the calendar.

    show() returns one of:
        - dict  : {"schedule": MedicationSchedule, "name": str,
                   "days": int, "start_dt": datetime, "reminder_min": int}
        - "rescan": user clicked Re-scan; caller should re-open OCR preview.
        - None  : user clicked Cancel or closed the window.
    """

    LABEL_FONT = ('Arial', 16, 'bold')
    FIELD_FONT = ('Arial', 16)
    BUTTON_FONT = ('Arial', 14, 'bold')

    def __init__(
        self,
        parent: tk.Misc,
        ocr_text: str = "",
        schedule: Optional[MedicationSchedule] = None,
    ):
        self.ocr_text: str = ocr_text or ""
        self.schedule: Optional[MedicationSchedule] = schedule
        self.outcome: Union[Dict[str, Any], str, None] = None

        self.top = tk.Toplevel(parent)
        self.top.title("Confirm Medication Schedule")
        self.top.transient(parent.winfo_toplevel())
        # NOTE: We deliberately DO NOT call self.top.grab_set() here.
        # grab_set() redirects every click in the application to the
        # grabbing window, which would prevent the on-screen virtual
        # keyboard (a sibling Toplevel) from receiving its own clicks.
        self.top.protocol("WM_DELETE_WINDOW", self._on_cancel)

        self._build_ui()

        # Plain WM-managed geometry. We do NOT use:
        #   - attributes('-fullscreen', True)  -> X11 puts fullscreen
        #     windows above all other Toplevels, hiding the keyboard.
        #   - overrideredirect(True) + -topmost -> on the Pi this combo
        #     destabilises the X server / Wayland compositor when
        #     created right after a cv2 window is destroyed, and can
        #     crash the whole desktop session.

        self.top.update_idletasks()

        # *** Method A: use the parent's actual rendered viewport. ***
        # Tk's winfo_screenwidth/height returns the X11 root screen
        # size, which on the Pi can disagree with the actual visible
        # viewport (overscan, virtual root, fullscreen exclusive
        # windows, Wayland scaling). The terminal_gui main window is
        # fullscreen, so its rendered geometry IS the visible
        # viewport - that's the most reliable reference we have.
        sw, sh = 1024, 600
        try:
            parent_top = parent.winfo_toplevel()
            parent_top.update_idletasks()
            pw = int(parent_top.winfo_width())
            ph = int(parent_top.winfo_height())
            # winfo_width returns 1 before the window is mapped; only
            # accept values that look like a real viewport.
            if pw >= 320 and ph >= 240:
                sw, sh = pw, ph
            else:
                sw = max(320, int(self.top.winfo_screenwidth()))
                sh = max(240, int(self.top.winfo_screenheight()))
        except Exception:
            try:
                sw = max(320, int(self.top.winfo_screenwidth()))
                sh = max(240, int(self.top.winfo_screenheight()))
            except Exception:
                pass

        # Capture the parent's on-screen origin so we can position
        # relative to it (the parent may be offset from screen origin
        # if the WM placed it somewhere other than (0, 0)).
        try:
            origin_x = int(parent_top.winfo_rootx())
            origin_y = int(parent_top.winfo_rooty())
            if origin_x < 0:
                origin_x = 0
            if origin_y < 0:
                origin_y = 0
        except Exception:
            origin_x = 0
            origin_y = 0

        # Mirror the OpenCV preview's sizing + positioning. The cv2
        # window uses:
        #     image_w = view_w - 32   (16 px chrome each side)
        #     image_h = view_h - 90   (~45 px chrome top + bottom)
        #     pos     = ((view_w - image_w)//2, (view_h - image_h)//2)
        # which on Pi 1024x600 yields image 992x510 at (16, 45). We use
        # the SAME outer-frame size and position for the Tk dialog so
        # it fills the visible viewport in the same way.
        #
        # Tk's geometry(WxH+X+Y) places the WM OUTER frame at (X, Y)
        # but (W, H) describes only the inner CONTENT area, so we
        # subtract the WM chrome (~31 px title bar + ~8 px border) to
        # get the W/H to request.
        chrome_h = 40   # title bar (~31 px) + bottom border (~8 px).
        chrome_w = 16   # left + right border (~8 px each).
        cv2_chrome_w = 32
        cv2_chrome_h = 90
        outer_w = max(640, sw - cv2_chrome_w)
        outer_h = max(360, sh - cv2_chrome_h)
        w = max(600, outer_w - chrome_w)
        h = max(220, outer_h - chrome_h)
        x = origin_x + max(0, (sw - outer_w) // 2)
        y = origin_y + max(0, (sh - outer_h) // 2)
        logger.info(
            "MedicationConfirmDialog: viewport=%dx%d at (%d,%d), "
            "geom=%dx%d+%d+%d",
            sw, sh, origin_x, origin_y, w, h, x, y,
        )
        try:
            self.top.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass
        try:
            self.top.lift()
        except Exception:
            pass
        try:
            self.top.focus_set()
        except Exception:
            pass

    # ---------- defaults ----------

    def _default_name(self) -> str:
        for raw_line in (self.ocr_text or "").splitlines():
            cleaned = re.sub(r"[^A-Za-z\u4e00-\u9fff\s\-]+", " ", raw_line).strip()
            cleaned = re.sub(r"\s+", " ", cleaned)
            if len(cleaned) >= 2:
                return cleaned[:60]
        return "Medication"

    def _default_mode_and_value(self) -> tuple:
        sch = self.schedule
        if sch is not None:
            if sch.times_per_day:
                return "times_per_day", int(sch.times_per_day)
            if sch.interval_hours:
                return "interval_hours", int(sch.interval_hours)
        return "times_per_day", 1

    def _default_portion(self) -> str:
        if self.schedule is not None and self.schedule.portion_text:
            return self.schedule.portion_text
        return ""

    # ---------- build ----------

    def _build_ui(self) -> None:
        # Layout (top -> bottom inside the dialog Toplevel):
        #   1. scroll_holder: scrollable Canvas with all input fields. The
        #      virtual keyboard's scroll-into-view keeps the focused field
        #      visible if the keyboard's docked position visually overlaps
        #      part of the dialog.
        #   2. btn_frame:     Save / Re-scan / Cancel, pinned at the
        #      bottom of the dialog, just above the keyboard band.
        # The dialog itself is sized so its bottom edge sits where the
        # keyboard begins (see __init__), so we no longer need an
        # internal spacer reserving the keyboard's height.
        root_frame = ttk.Frame(self.top)
        root_frame.pack(fill=tk.BOTH, expand=True)

        # Kept as 0-height stubs so any later code that references these
        # attributes (e.g. older tests / debug helpers) still works.
        self._bottom_spacer = ttk.Frame(root_frame, height=0)
        self._reserved_keyboard_band = 0

        scroll_holder = ttk.Frame(root_frame)
        scroll_holder.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(scroll_holder, highlightthickness=0)
        vsb = ttk.Scrollbar(scroll_holder, orient='vertical',
                            command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        outer = ttk.Frame(canvas, padding=16)
        canvas_window = canvas.create_window((0, 0), window=outer, anchor='nw')

        def _on_outer_configure(_event=None):
            try:
                canvas.configure(scrollregion=canvas.bbox('all'))
            except Exception:
                pass

        def _on_canvas_configure(event):
            try:
                canvas.itemconfigure(canvas_window, width=event.width)
            except Exception:
                pass

        outer.bind('<Configure>', _on_outer_configure)
        canvas.bind('<Configure>', _on_canvas_configure)

        # Touch / wheel scroll support so users can scroll the form even
        # when the keyboard is hidden.
        def _on_wheel(event):
            try:
                if hasattr(event, 'delta') and event.delta:
                    canvas.yview_scroll(int(-event.delta / 120), 'units')
                elif getattr(event, 'num', None) == 4:
                    canvas.yview_scroll(-1, 'units')
                elif getattr(event, 'num', None) == 5:
                    canvas.yview_scroll(1, 'units')
            except Exception:
                pass

        canvas.bind('<Enter>',
                    lambda _e: (canvas.bind_all('<MouseWheel>', _on_wheel),
                                canvas.bind_all('<Button-4>', _on_wheel),
                                canvas.bind_all('<Button-5>', _on_wheel)))
        canvas.bind('<Leave>',
                    lambda _e: (canvas.unbind_all('<MouseWheel>'),
                                canvas.unbind_all('<Button-4>'),
                                canvas.unbind_all('<Button-5>')))

        # Save references for scroll-into-view debugging if needed.
        self._scroll_canvas = canvas

        title = ttk.Label(
            outer,
            text="Confirm Medication Schedule",
            font=('Arial', 18, 'bold'),
        )
        title.grid(row=0, column=0, columnspan=2, sticky='w', pady=(0, 12))

        row = 1

        ttk.Label(outer, text="Medication name:", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        self.name_var = tk.StringVar(value=self._default_name())
        tk.Entry(outer, textvariable=self.name_var, font=self.FIELD_FONT, width=32)\
            .grid(row=row, column=1, sticky='ew', pady=6, padx=(8, 0))
        row += 1

        ttk.Label(outer, text="Dosage / portion:", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        self.portion_var = tk.StringVar(value=self._default_portion())
        tk.Entry(outer, textvariable=self.portion_var, font=self.FIELD_FONT, width=32)\
            .grid(row=row, column=1, sticky='ew', pady=6, padx=(8, 0))
        row += 1

        # Frequency: mode + value
        ttk.Label(outer, text="Frequency:", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='nw', pady=6)
        freq_frame = ttk.Frame(outer)
        freq_frame.grid(row=row, column=1, sticky='ew', pady=6, padx=(8, 0))

        mode_default, _ = self._default_mode_and_value()
        self.mode_var = tk.StringVar(value=mode_default)

        # Pre-fill both spinboxes from the parsed schedule when each value is
        # present, so toggling the radio after OCR keeps the recognised values
        # instead of resetting to generic defaults.
        sch = self.schedule
        times_init = int(sch.times_per_day) if (sch and sch.times_per_day) else 1
        hours_init = int(sch.interval_hours) if (sch and sch.interval_hours) else 8
        self.times_value_var = tk.IntVar(value=times_init)
        self.hours_value_var = tk.IntVar(value=hours_init)

        tk.Radiobutton(
            freq_frame, text="Times per day",
            variable=self.mode_var, value="times_per_day",
            font=self.FIELD_FONT, command=self._refresh_freq_state,
        ).grid(row=0, column=0, sticky='w')
        self.times_spin = tk.Spinbox(
            freq_frame, from_=1, to=6, textvariable=self.times_value_var,
            font=self.FIELD_FONT, width=4,
        )
        self.times_spin.grid(row=0, column=1, sticky='w', padx=(8, 24))

        tk.Radiobutton(
            freq_frame, text="Every N hours",
            variable=self.mode_var, value="interval_hours",
            font=self.FIELD_FONT, command=self._refresh_freq_state,
        ).grid(row=0, column=2, sticky='w')
        self.hours_spin = tk.Spinbox(
            freq_frame, from_=1, to=24, textvariable=self.hours_value_var,
            font=self.FIELD_FONT, width=4,
        )
        self.hours_spin.grid(row=0, column=3, sticky='w', padx=(8, 0))

        self._refresh_freq_state()
        row += 1

        # Start date Y/M/D
        ttk.Label(outer, text="Start date (Y/M/D):", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        date_frame = ttk.Frame(outer)
        date_frame.grid(row=row, column=1, sticky='w', pady=6, padx=(8, 0))
        today = date.today()
        self.year_var = tk.IntVar(value=today.year)
        self.month_var = tk.IntVar(value=today.month)
        self.day_var = tk.IntVar(value=today.day)
        tk.Spinbox(date_frame, from_=2024, to=2099, textvariable=self.year_var,
                   font=self.FIELD_FONT, width=6).grid(row=0, column=0)
        tk.Spinbox(date_frame, from_=1, to=12, textvariable=self.month_var,
                   font=self.FIELD_FONT, width=4).grid(row=0, column=1, padx=(6, 0))
        tk.Spinbox(date_frame, from_=1, to=31, textvariable=self.day_var,
                   font=self.FIELD_FONT, width=4).grid(row=0, column=2, padx=(6, 0))
        row += 1

        # First dose time (HH:MM). A single text Entry backed by a
        # StringVar - same UX pattern as the event-creation /
        # event-update dialogs above. The previous Spinbox+Spinbox
        # split rejected ":" in the input because each spinbox was
        # bound to an IntVar with a float format ("%02.0f"), so users
        # who tried to type "08:00" had their keystrokes silently
        # dropped. Validation happens on Save (see _on_save).
        ttk.Label(outer, text="First dose time (HH:MM):", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        time_frame = ttk.Frame(outer)
        time_frame.grid(row=row, column=1, sticky='w', pady=6, padx=(8, 0))
        self.time_var = tk.StringVar(value="08:00")
        ttk.Entry(time_frame, textvariable=self.time_var,
                  font=self.FIELD_FONT, width=10)\
            .grid(row=0, column=0)
        ttk.Label(time_frame, text="  HH:MM (24-hour, e.g. 08:00)",
                  font=('Arial', 9), foreground='gray')\
            .grid(row=0, column=1, padx=(8, 0))
        row += 1

        # Duration days
        ttk.Label(outer, text="Duration (days):", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='w', pady=6)
        self.days_var = tk.IntVar(value=7)
        tk.Spinbox(outer, from_=1, to=30, textvariable=self.days_var,
                   font=self.FIELD_FONT, width=6)\
            .grid(row=row, column=1, sticky='w', pady=6, padx=(8, 0))
        row += 1

        # Recognised text preview (read-only)
        ttk.Label(outer, text="Recognised label text:", font=self.LABEL_FONT)\
            .grid(row=row, column=0, sticky='nw', pady=(12, 6))
        text_box = tk.Text(outer, height=4, width=46, font=('Arial', 12), wrap='word')
        text_box.insert('1.0', (self.ocr_text or "(empty)")[:1000])
        text_box.config(state='disabled')
        text_box.grid(row=row, column=1, sticky='ew', pady=(12, 6), padx=(8, 0))
        row += 1

        outer.columnconfigure(1, weight=1)

        # Action buttons live OUTSIDE the scrollable canvas - they sit
        # at the bottom of the dialog so Save / Re-scan / Cancel are
        # always reachable. Because the dialog itself ends where the
        # keyboard begins, "bottom of dialog" is also "just above the
        # keyboard" - no internal spacer required.
        btn_frame = ttk.Frame(root_frame, padding=(16, 8, 16, 12))
        btn_frame.pack(side=tk.BOTTOM, fill=tk.X)
        btn_frame.columnconfigure(0, weight=1)
        btn_frame.columnconfigure(1, weight=1)
        btn_frame.columnconfigure(2, weight=1)

        save_btn = tk.Button(
            btn_frame, text="Save to Calendar",
            command=self._on_save,
            font=self.BUTTON_FONT, bg='lightgreen', height=2,
        )
        save_btn.grid(row=0, column=0, sticky='ew', padx=(0, 6))

        rescan_btn = tk.Button(
            btn_frame, text="Re-scan",
            command=self._on_rescan,
            font=self.BUTTON_FONT, bg='lightblue', height=2,
        )
        rescan_btn.grid(row=0, column=1, sticky='ew', padx=6)

        cancel_btn = tk.Button(
            btn_frame, text="Cancel",
            command=self._on_cancel,
            font=self.BUTTON_FONT, bg='lightcoral', height=2,
        )
        cancel_btn.grid(row=0, column=2, sticky='ew', padx=(6, 0))

    # ---------- helpers ----------

    def _refresh_freq_state(self) -> None:
        if self.mode_var.get() == "times_per_day":
            self.times_spin.config(state='normal')
            self.hours_spin.config(state='disabled')
        else:
            self.times_spin.config(state='disabled')
            self.hours_spin.config(state='normal')

    # ---------- handlers ----------

    def _on_save(self) -> None:
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror(
                "Missing name",
                "Please enter a medication name.",
                parent=self.top,
            )
            return
        portion = self.portion_var.get().strip()

        mode = self.mode_var.get()
        try:
            if mode == "times_per_day":
                value = int(self.times_value_var.get())
                if not (1 <= value <= 6):
                    raise ValueError("times per day must be 1..6")
            else:
                value = int(self.hours_value_var.get())
                if not (1 <= value <= 24):
                    raise ValueError("interval hours must be 1..24")
        except (ValueError, tk.TclError) as e:
            messagebox.showerror(
                "Invalid frequency",
                f"Please pick a valid frequency value.\n\n{e}",
                parent=self.top,
            )
            return

        try:
            y = int(self.year_var.get())
            m = int(self.month_var.get())
            d = int(self.day_var.get())
            start_date_obj = date(y, m, d)
        except (ValueError, tk.TclError) as e:
            messagebox.showerror(
                "Invalid start date",
                f"Please pick a valid start date.\n\n{e}",
                parent=self.top,
            )
            return

        # Parse "HH:MM" - tolerate single-digit components (e.g. "8:0")
        # and surrounding whitespace, but reject anything that doesn't
        # cleanly fit hour 0..23 / minute 0..59.
        try:
            time_str = self.time_var.get().strip()
            if ":" not in time_str:
                raise ValueError("missing ':' separator")
            hh_s, mm_s = time_str.split(":", 1)
            hh = int(hh_s.strip())
            mm = int(mm_s.strip())
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                raise ValueError("hour 0..23, minute 0..59")
            first_dose = dt_time(hour=hh, minute=mm)
        except (ValueError, tk.TclError) as e:
            messagebox.showerror(
                "Invalid time",
                f"Please enter the first-dose time as HH:MM "
                f"(24-hour), e.g. 08:00.\n\n{e}",
                parent=self.top,
            )
            return

        try:
            days = int(self.days_var.get())
            if not (1 <= days <= 30):
                raise ValueError("duration must be 1..30 days")
        except (ValueError, tk.TclError) as e:
            messagebox.showerror(
                "Invalid duration",
                f"Please pick a valid duration in days.\n\n{e}",
                parent=self.top,
            )
            return

        schedule = MedicationSchedule(
            portion_text=(portion or None),
            times_per_day=value if mode == "times_per_day" else None,
            interval_hours=value if mode == "interval_hours" else None,
            raw_text=self.ocr_text,
        )
        start_dt = datetime.combine(start_date_obj, first_dose)

        self.outcome = {
            "schedule": schedule,
            "name": name,
            "days": days,
            "start_dt": start_dt,
            "reminder_min": 60,
        }
        self.top.destroy()

    def _on_rescan(self) -> None:
        self.outcome = "rescan"
        self.top.destroy()

    def _on_cancel(self) -> None:
        self.outcome = None
        self.top.destroy()

    # ---------- public ----------

    def show(self) -> Union[Dict[str, Any], str, None]:
        self.top.wait_window()
        return self.outcome
