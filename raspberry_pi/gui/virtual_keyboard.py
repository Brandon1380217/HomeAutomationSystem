"""
On-screen virtual keyboard for touch-input dialogs.

This module provides a touch-friendly Tk-only on-screen keyboard for the
Raspberry Pi 7" touch display where there is no physical keyboard. Once
enabled on a Tk root, the keyboard automatically appears whenever an
``Entry``, ``ttk.Entry``, ``Spinbox`` or ``ttk.Spinbox`` gains focus, and
auto-hides when focus leaves all text-input widgets.

The keyboard is implemented purely in Tk (no system keyboard such as
``matchbox-keyboard`` is required), which makes it work reliably even when
the host application is in fullscreen / kiosk mode.

Typical usage (in the main GUI bootstrap):

    from gui.virtual_keyboard import enable_virtual_keyboard

    self.root = tk.Tk()
    ...
    enable_virtual_keyboard(self.root)

After this single call every existing and future text-input widget (in any
dialog, including ``Toplevel`` dialogs created later) automatically gets
the keyboard - no per-widget changes required.
"""

from __future__ import annotations

import logging
import tkinter as tk
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Layouts                                                                      #
# --------------------------------------------------------------------------- #
# Bottom row deliberately includes "-" ":" "/" so users can type dates like
# "2026-04-13" and times like "08:30" without having to switch into the
# symbols layout for every separator.
_LAYOUT_LOWER: List[List[str]] = [
    list("1234567890"),
    list("qwertyuiop"),
    list("asdfghjkl"),
    list("zxcvbnm-:/"),
]
_LAYOUT_UPPER: List[List[str]] = [
    list("1234567890"),
    list("QWERTYUIOP"),
    list("ASDFGHJKL"),
    list("ZXCVBNM-:/"),
]
_LAYOUT_SYMBOLS: List[List[str]] = [
    list("1234567890"),
    list("!@#$%^&*()"),
    list("-_=+[]{}\"'"),
    list(":;,./?<>|\\"),
]

# Widget classes that should trigger the keyboard. Includes both classic Tk
# ("Entry", "Spinbox") and ttk ("TEntry", "TSpinbox") variants.
_TEXT_WIDGET_CLASSES = {"Entry", "TEntry", "Spinbox", "TSpinbox"}

# How long after a FocusOut to wait before actually hiding the keyboard.
# This window lets the focus settle when the user taps a keyboard button -
# the button briefly steals focus on some platforms, so we must not hide
# immediately or we'd flicker.
_HIDE_DELAY_MS = 180


class VirtualKeyboard:
    """A touch-friendly on-screen keyboard backed by a Tk Toplevel.

    One instance is created per Tk root via :func:`enable_virtual_keyboard`.
    Use :meth:`get_for` to look up the existing instance for a given widget.
    """

    _instances: Dict[int, "VirtualKeyboard"] = {}

    # ---- registry ----------------------------------------------------------

    @classmethod
    def get_for(cls, widget: tk.Misc) -> Optional["VirtualKeyboard"]:
        try:
            key = id(widget.winfo_toplevel())
        except Exception:
            return None
        return cls._instances.get(key)

    # ---- construction ------------------------------------------------------

    def __init__(self, root: tk.Misc):
        self.root: tk.Misc = root
        self._target: Optional[tk.Widget] = None
        self._mode: str = "lower"  # "lower" | "upper" | "symbols"
        self._win: Optional[tk.Toplevel] = None
        self._hide_after_id: Optional[str] = None

        try:
            top_id = id(root.winfo_toplevel())
        except Exception:
            top_id = id(root)
        VirtualKeyboard._instances[top_id] = self

    # ---- show / hide -------------------------------------------------------

    def show_for(self, widget: tk.Widget) -> None:
        """Display the keyboard targeting ``widget``.

        After the keyboard is docked at the bottom, the target widget is
        scrolled into view inside its nearest scrollable ``Canvas`` ancestor
        (if any) so that it stays above the keyboard's top edge.
        """
        if not self._is_text_widget(widget):
            return
        self._cancel_pending_hide()
        self._target = widget
        if self._win is None:
            self._build_window()
        else:
            try:
                self._win.deiconify()
                self._win.lift()
            except Exception:
                pass
        self._position_window()
        # Defer the scroll so the keyboard's geometry has time to settle
        # before we read its rooty (otherwise it can be 0 on first show).
        try:
            self.root.after(40, lambda w=widget: self._scroll_focused_above_keyboard(w))
        except Exception:
            pass

    def keyboard_top_y(self) -> Optional[int]:
        """Screen y-coordinate of the keyboard's top edge while shown,
        or ``None`` when the keyboard is hidden / unbuilt."""
        if not self.is_visible() or self._win is None:
            return None
        try:
            return int(self._win.winfo_rooty())
        except Exception:
            return None

    def schedule_hide(self) -> None:
        """Hide the keyboard soon, unless focus returns to a text widget
        or to one of the keyboard's own buttons in the meantime."""
        self._cancel_pending_hide()
        try:
            self._hide_after_id = self.root.after(_HIDE_DELAY_MS, self._hide_if_idle)
        except Exception as e:
            logger.debug("VirtualKeyboard schedule_hide failed: %s", e)

    def _hide_if_idle(self) -> None:
        self._hide_after_id = None
        try:
            focused = self.root.focus_get()
        except Exception:
            focused = None

        if self._is_text_widget(focused):
            return

        # Keep keyboard visible if focus moved into the keyboard itself.
        if self._win is not None and focused is not None:
            try:
                if str(focused).startswith(str(self._win)):
                    return
            except Exception:
                pass

        if self._win is not None:
            try:
                self._win.withdraw()
            except Exception:
                pass

    def _cancel_pending_hide(self) -> None:
        if self._hide_after_id is not None:
            try:
                self.root.after_cancel(self._hide_after_id)
            except Exception:
                pass
            self._hide_after_id = None

    # ---- window construction ----------------------------------------------

    def _build_window(self) -> None:
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.title("Keyboard")

        # Drop the OS title bar - the keyboard already has its own compact
        # top bar with title + Close button. Removing the WM frame frees
        # ~25px of vertical space (important on the Pi 7" 600px panel) and
        # makes the keyboard feel like a docked system keyboard.
        try:
            win.overrideredirect(True)
        except Exception:
            pass
        try:
            win.transient(self.root.winfo_toplevel())
        except Exception:
            pass
        try:
            win.attributes("-topmost", True)
        except Exception:
            pass

        # Closing via WM should just hide it, not destroy.
        win.protocol("WM_DELETE_WINDOW", win.withdraw)
        win.configure(bg="#1f1f1f")

        self._win = win
        self._render_keys()
        try:
            win.deiconify()
            win.lift()
        except Exception:
            pass

    def _render_keys(self) -> None:
        if self._win is None:
            return

        for child in self._win.winfo_children():
            child.destroy()

        layouts = {
            "lower": _LAYOUT_LOWER,
            "upper": _LAYOUT_UPPER,
            "symbols": _LAYOUT_SYMBOLS,
        }
        rows = layouts[self._mode]

        outer = tk.Frame(self._win, bg="#1f1f1f", padx=6, pady=6)
        outer.pack(fill=tk.BOTH, expand=True)

        # Top bar with title + visible close button so users always have a
        # clear way to dismiss the keyboard, regardless of focus state.
        top_bar = tk.Frame(outer, bg="#1f1f1f")
        top_bar.pack(fill=tk.X, pady=(0, 3))
        tk.Label(
            top_bar,
            text="Keyboard",
            font=("Arial", 11, "bold"),
            fg="#cfcfcf",
            bg="#1f1f1f",
        ).pack(side=tk.LEFT, padx=4)
        tk.Button(
            top_bar,
            text="\u2715  Close",
            font=("Arial", 12, "bold"),
            bg="#a32d2d",
            fg="white",
            activebackground="#cc4040",
            activeforeground="white",
            relief=tk.RAISED,
            bd=2,
            takefocus=0,
            command=self.hide,
        ).pack(side=tk.RIGHT, padx=4, ipadx=6, ipady=2)

        for row in rows:
            row_frame = tk.Frame(outer, bg="#1f1f1f")
            row_frame.pack(fill=tk.X, pady=2)
            for ch in row:
                tk.Button(
                    row_frame,
                    text=ch,
                    font=("Arial", 16, "bold"),
                    bg="#3c3c3c",
                    fg="white",
                    activebackground="#5a5a5a",
                    activeforeground="white",
                    relief=tk.RAISED,
                    bd=2,
                    takefocus=0,
                    command=lambda c=ch: self._insert(c),
                ).pack(side=tk.LEFT, padx=2, ipady=7, fill=tk.X, expand=True)

        action = tk.Frame(outer, bg="#1f1f1f")
        action.pack(fill=tk.X, pady=(4, 0))

        def make_btn(parent, text, cmd, color="#3a6ea5", expand=True):
            btn = tk.Button(
                parent,
                text=text,
                font=("Arial", 12, "bold"),
                bg=color,
                fg="white",
                activebackground="#52a0d8",
                activeforeground="white",
                relief=tk.RAISED,
                bd=2,
                takefocus=0,
                command=cmd,
            )
            btn.pack(side=tk.LEFT, padx=2, ipady=7, fill=tk.X, expand=expand)
            return btn

        if self._mode == "symbols":
            make_btn(action, "abc", self._toggle_symbols, expand=False)
        else:
            shift_label = "ABC" if self._mode == "lower" else "abc"
            make_btn(action, shift_label, self._toggle_shift, expand=False)
            make_btn(action, "123/#", self._toggle_symbols, expand=False)

        make_btn(action, "Space", lambda: self._insert(" "), color="#555")
        make_btn(action, "\u232b Back", self._backspace,
                 color="#a0522d", expand=False)
        make_btn(action, "Clear", self._clear_field,
                 color="#666", expand=False)
        make_btn(action, "Done", self._done,
                 color="#2e7d32", expand=False)

    # ---- key actions -------------------------------------------------------

    def _insert(self, ch: str) -> None:
        widget = self._target
        if not self._target_alive():
            return
        try:
            widget.insert(tk.INSERT, ch)
        except Exception as e:
            logger.debug("VirtualKeyboard insert failed: %s", e)
        self._refocus_target()

    def _backspace(self) -> None:
        widget = self._target
        if not self._target_alive():
            return
        try:
            try:
                if widget.selection_present():
                    widget.delete("sel.first", "sel.last")
                    self._refocus_target()
                    return
            except Exception:
                pass
            idx = int(widget.index(tk.INSERT))
            if idx > 0:
                widget.delete(idx - 1, idx)
        except Exception as e:
            logger.debug("VirtualKeyboard backspace failed: %s", e)
        self._refocus_target()

    def _clear_field(self) -> None:
        widget = self._target
        if not self._target_alive():
            return
        try:
            widget.delete(0, tk.END)
        except Exception as e:
            logger.debug("VirtualKeyboard clear failed: %s", e)
        self._refocus_target()

    def _toggle_shift(self) -> None:
        self._mode = "upper" if self._mode == "lower" else "lower"
        self._render_keys()

    def _toggle_symbols(self) -> None:
        self._mode = "symbols" if self._mode != "symbols" else "lower"
        self._render_keys()

    def _done(self) -> None:
        self.hide()

    def hide(self) -> None:
        """Public, idempotent hide. Cancels pending timers and withdraws the
        keyboard window. Safe to call from anywhere (Close button, Esc key,
        tap-outside handler, dialog teardown)."""
        self._cancel_pending_hide()
        if self._win is not None:
            try:
                self._win.withdraw()
            except Exception:
                pass

    def is_visible(self) -> bool:
        if self._win is None:
            return False
        try:
            return bool(self._win.winfo_viewable())
        except Exception:
            return False

    def _click_is_inside_keyboard(self, widget) -> bool:
        if self._win is None or widget is None:
            return False
        try:
            return str(widget).startswith(str(self._win))
        except Exception:
            return False

    def _on_global_click(self, event) -> None:
        """Tap-outside-to-dismiss: if the user taps anywhere that is neither
        a text-input widget nor inside the keyboard itself, hide the keyboard."""
        if not self.is_visible():
            return
        widget = getattr(event, "widget", None)
        if self._click_is_inside_keyboard(widget):
            return
        if self._is_text_widget(widget):
            return
        self.hide()

    def _on_target_destroyed(self, event) -> None:
        """If the currently-targeted Entry/Spinbox is destroyed (e.g. because
        the parent dialog was closed), clear the target and hide the keyboard
        so it doesn't dangle over an empty area."""
        if event.widget is self._target:
            self._target = None
            self.hide()

    def _refocus_target(self) -> None:
        """Return focus to the target Entry/Spinbox after a key tap so
        the FocusOut delayed-hide check sees a valid text widget and the
        keyboard stays visible."""
        widget = self._target
        if widget is None:
            return
        try:
            widget.focus_set()
        except Exception:
            pass

    # ---- positioning -------------------------------------------------------

    @classmethod
    def reserved_band_for(cls, screen_h: int) -> int:
        """The screen-bottom strip that callers should leave free for the
        keyboard when sizing dialogs / forms.

        Targets ~2/5 of the screen (per UX spec). On low-resolution panels
        the natural content is sometimes a bit taller than 40% because we
        keep keys touch-friendly (~36px tall) for elderly users; a small
        ~5% safety pad in this estimate covers that case so dialogs don't
        end up overlapping the keyboard.
        """
        return max(int(screen_h * 0.45), 260)

    def _position_window(self) -> None:
        """Dock the keyboard along the entire bottom edge of the screen.

        Height = ``max(2/5 of screen, natural content height)``. The
        natural-content fallback guarantees no key is ever clipped: if the
        screen is too short for 40% to comfortably hold 4 touch-friendly
        key rows plus the action bar, we expand instead of cropping. Width
        is always full screen.
        """
        if self._win is None:
            return
        try:
            self._win.update_idletasks()
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            req_h = self._win.winfo_reqheight()
        except Exception:
            return

        # Two-fifths of screen as the preferred dock height. We always
        # honour the natural content height, so the bottom row of keys is
        # never clipped even on very small panels (where the keyboard
        # ends up a bit taller than 40% to keep keys touch-friendly).
        target_h = int(sh * 0.40)
        kh = max(target_h, req_h)
        kw = sw
        x = 0
        y = max(0, sh - kh)
        try:
            self._win.geometry(f"{kw}x{kh}+{x}+{y}")
        except Exception:
            pass

    # ---- scroll the focused widget above the keyboard ---------------------

    def _scroll_focused_above_keyboard(self, widget) -> None:
        """Scroll ``widget``'s nearest scrollable ``Canvas`` ancestor so
        ``widget`` stays visible above the keyboard's top edge.

        Silently no-ops when:
          * the keyboard isn't visible,
          * ``widget`` has no scrollable ancestor (form isn't wrapped in a
            Canvas - typical for short, fixed-size dialogs),
          * the widget already fits in the visible area.
        """
        if widget is None or self._win is None:
            return
        try:
            if not bool(widget.winfo_exists()):
                return
        except Exception:
            return

        canvas = self._find_scrollable_ancestor(widget)
        if canvas is None:
            return

        try:
            widget.update_idletasks()
            canvas.update_idletasks()
            self._win.update_idletasks()

            widget_top = widget.winfo_rooty()
            widget_bot = widget_top + widget.winfo_height()
            canvas_top = canvas.winfo_rooty()
            canvas_bot = canvas_top + canvas.winfo_height()
            keyboard_top = self._win.winfo_rooty()
        except Exception as e:
            logger.debug("scroll_focused: geom read failed: %s", e)
            return

        # Visible portion of the canvas is everything between its top and the
        # *smaller* of its own bottom and the keyboard's top.
        visible_bottom = min(canvas_bot, keyboard_top)
        margin = 24

        if widget_bot + margin > visible_bottom:
            # Field is hidden by (or too close to) the keyboard - scroll
            # the canvas content UP by the missing pixels.
            delta = (widget_bot + margin) - visible_bottom
            self._scroll_canvas_by_pixels(canvas, delta)
        elif widget_top - margin < canvas_top:
            # Field is above the visible area (e.g. user scrolled past it
            # and tapped via Tab) - scroll DOWN to bring it back.
            delta = canvas_top - (widget_top - margin)
            self._scroll_canvas_by_pixels(canvas, -delta)

    @staticmethod
    def _find_scrollable_ancestor(widget) -> "Optional[tk.Canvas]":
        """Walk up the widget tree and return the first ``tk.Canvas`` that
        actually has scrollable content (a non-empty bbox or a configured
        ``scrollregion``). Returns ``None`` if the form isn't scrollable."""
        cur = widget
        # Cap the walk at a reasonable depth to avoid pathological cases.
        for _ in range(64):
            if cur is None:
                return None
            try:
                if isinstance(cur, tk.Canvas):
                    if cur.bbox("all") or str(cur.cget("scrollregion")).strip():
                        return cur
            except Exception:
                pass
            try:
                cur = cur.master
            except Exception:
                return None
        return None

    @staticmethod
    def _scroll_canvas_by_pixels(canvas: "tk.Canvas", pixel_delta: int) -> None:
        """Scroll ``canvas`` by ``pixel_delta`` pixels (positive = scroll
        content up; negative = scroll content down)."""
        if pixel_delta == 0:
            return
        try:
            bbox = canvas.bbox("all")
            if not bbox:
                return
            sr_height = bbox[3] - bbox[1]
            if sr_height <= 0:
                return
            current_top = canvas.yview()[0]
            delta_fraction = pixel_delta / sr_height
            new_top = max(0.0, min(1.0, current_top + delta_fraction))
            canvas.yview_moveto(new_top)
        except Exception as e:
            logger.debug("scroll canvas failed: %s", e)

    # ---- helpers -----------------------------------------------------------

    def _target_alive(self) -> bool:
        if self._target is None:
            return False
        try:
            return bool(self._target.winfo_exists())
        except Exception:
            self._target = None
            return False

    @staticmethod
    def _is_text_widget(widget) -> bool:
        if widget is None:
            return False
        try:
            cls = widget.winfo_class()
        except Exception:
            return False
        if cls not in _TEXT_WIDGET_CLASSES:
            return False
        # Respect read-only / disabled fields.
        try:
            state = str(widget.cget("state")) if "state" in widget.keys() else "normal"
            if state in ("disabled", "readonly"):
                return False
        except Exception:
            pass
        return True


def enable_virtual_keyboard(root: tk.Misc) -> VirtualKeyboard:
    """Globally attach an on-screen virtual keyboard to all Entry/Spinbox
    widgets reachable from ``root``.

    The hook uses ``bind_class`` so it covers widgets created later inside
    Toplevel dialogs (e.g. event create/edit forms, MedicationConfirmDialog)
    without per-widget wiring.

    Idempotent: returns the existing keyboard if already enabled for ``root``.
    """
    existing = VirtualKeyboard.get_for(root)
    if existing is not None:
        return existing

    vk = VirtualKeyboard(root)

    def _on_focus_in(event):
        vk.show_for(event.widget)

    def _on_focus_out(_event):
        vk.schedule_hide()

    def _on_button_release(event):
        # Touch fallback: some kiosk drivers don't fire <FocusIn> reliably
        # on first tap. Showing on <ButtonRelease-1> as well is harmless
        # because show_for() is idempotent for an already-shown keyboard.
        vk.show_for(event.widget)

    for cls in ("Entry", "TEntry", "Spinbox", "TSpinbox"):
        try:
            root.bind_class(cls, "<FocusIn>", _on_focus_in, add="+")
            root.bind_class(cls, "<FocusOut>", _on_focus_out, add="+")
            root.bind_class(cls, "<ButtonRelease-1>", _on_button_release, add="+")
            # Clean up if the target widget is destroyed mid-typing
            # (e.g. parent dialog closed via Save / Cancel).
            root.bind_class(cls, "<Destroy>", vk._on_target_destroyed, add="+")
        except Exception as e:
            logger.warning("VirtualKeyboard: failed to bind class %s: %s", cls, e)

    # Tap-outside-to-dismiss: any click in the application that lands
    # neither on a text widget nor inside the keyboard hides the keyboard.
    try:
        root.bind_all("<Button-1>", vk._on_global_click, add="+")
    except Exception as e:
        logger.warning("VirtualKeyboard: failed to bind global click: %s", e)

    # Esc as a quick dismiss (useful in development with a real keyboard,
    # and harmless on a touch-only device since Esc is never produced).
    try:
        root.bind_all("<Escape>", lambda _e: vk.hide(), add="+")
    except Exception as e:
        logger.warning("VirtualKeyboard: failed to bind Escape: %s", e)

    logger.info("Virtual keyboard enabled for Tk root.")
    return vk
