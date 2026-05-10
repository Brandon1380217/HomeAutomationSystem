"""
Emergency Service for Home Automation System

Sends SMS alerts to configured emergency contacts via Twilio when the
on-screen SOS button is pressed. There is no physical SOS button or
buzzer in this build, so the GPIO / buzzer code paths have been removed
- the GUI button is the sole trigger.

Public surface used by the rest of the system:
    EmergencyService(emergency_callback)        # construct
    EmergencyService.trigger_sos_alert(reason)  # called by the GUI
    EmergencyService.test_emergency_system()    # dry-run, no SMS sent
    EmergencyService.add_emergency_contact(...) # in-memory list (unused
                                                # by the live SMS path,
                                                # kept for API compat)
"""

import logging
import re
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

# Optional Twilio import. The service still loads (and degrades) if
# the library isn't installed, e.g. during dev on a workstation.
try:
    from twilio.rest import Client
    from twilio.base.exceptions import TwilioException
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False
    Client = None  # type: ignore[assignment]
    TwilioException = Exception  # type: ignore[assignment]

logger = logging.getLogger(__name__)
if not TWILIO_AVAILABLE:
    logger.warning("Twilio not installed. SMS features will be disabled.")

try:
    from config.config import TWILIO_CONFIG
except ImportError:
    TWILIO_CONFIG = {}
    logger.warning("Config not available. Using empty TWILIO_CONFIG defaults.")


def _to_e164(num: Optional[str]) -> Optional[str]:
    """Normalise a phone string to strict E.164 (e.g. '+85212345678').

    Strips spaces, dashes and parentheses. Returns ``None`` for empty
    strings, missing leading '+', or anything containing non-digit chars
    after the '+'. Twilio's REST API rejects numbers with whitespace, so
    we sanitise here rather than at the call site.
    """
    if not num:
        return None
    cleaned = re.sub(r"[\s\-()]+", "", str(num))
    if not cleaned.startswith("+"):
        return None
    if not cleaned[1:].isdigit() or len(cleaned[1:]) < 6:
        return None
    return cleaned


class EmergencyService:
    """Twilio-backed SOS alerter. Stateless w.r.t. hardware - the only
    way to trigger an alert is via :meth:`trigger_sos_alert` (called by
    the GUI) or :meth:`test_emergency_system` (dry run)."""

    def __init__(self, emergency_callback: Optional[Callable[[Dict[str, Any]], None]] = None):
        """
        Args:
            emergency_callback: Optional function called after each
                alert with a summary dict. Used by the runtime to log
                the event into the database.
        """
        self.emergency_callback = emergency_callback
        self.twilio_client: Optional[Any] = None
        self.emergency_contacts: List[Dict[str, Any]] = []

        self.logger = logging.getLogger(__name__)
        self._initialize_twilio()

    # ---------- setup ----------

    def _initialize_twilio(self) -> None:
        """Initialise the Twilio REST client from TWILIO_CONFIG."""
        if not TWILIO_AVAILABLE:
            self.logger.warning("Twilio not available. SMS features disabled.")
            return

        try:
            sid = TWILIO_CONFIG.get('ACCOUNT_SID')
            token = TWILIO_CONFIG.get('AUTH_TOKEN')
            from_num_raw = TWILIO_CONFIG.get('FROM_NUMBER')
            from_num = _to_e164(from_num_raw)

            if not (sid and token and from_num_raw):
                self.logger.warning("Twilio credentials not configured")
                return
            if from_num is None:
                self.logger.error(
                    "TWILIO_CONFIG['FROM_NUMBER']=%r is not valid E.164 - "
                    "SMS sending will fail", from_num_raw,
                )
                return

            self.twilio_client = Client(sid, token)
            self.logger.info("Twilio client initialized successfully (FROM=%s)", from_num)
        except Exception as e:
            self.logger.error(f"Error initializing Twilio client: {e}")

    # ---------- public entry points ----------

    def trigger_sos_alert(self, reason: str = "GUI SOS button") -> Dict[str, Any]:
        """Public entry point used by the GUI. Dispatches the alert
        through whichever channel(s) ``TWILIO_CONFIG['CHANNEL']``
        selects and fires ``emergency_callback`` with a summary so the
        caller can log the event.

        Returns:
            ``{"type": "sos_alert", "reason": str, "timestamp": iso str,
              "channel": "sms"|"whatsapp"|"both", "sent": int,
              "failed": int, "skipped": int,
              "contacts": [{"to": str, "status": str,
                            "error": Optional[str], "channel": str}, ...],
              "status": "ok"|"partial"|"failed"|"no_recipients"}``

        ``status`` semantics:
            - "ok"             at least one sent and zero failed
            - "partial"        some sent, some failed
            - "failed"         attempts were made and all failed
            - "no_recipients"  no real recipients / channel produced no attempts
        """
        timestamp = datetime.now().isoformat()
        self.logger.warning("SOS alert triggered: %s", reason)

        message = self._build_alert_message(reason, timestamp)

        channel = (TWILIO_CONFIG.get('CHANNEL') or 'sms').strip().lower()
        if channel not in ('sms', 'whatsapp', 'both'):
            self.logger.warning(
                "Unknown EMERGENCY_CHANNEL=%r; falling back to 'sms'", channel,
            )
            channel = 'sms'

        contacts_result: List[Dict[str, Any]] = []
        if channel in ('sms', 'both'):
            contacts_result.extend(self._send_sms_notifications(message))
        if channel in ('whatsapp', 'both'):
            contacts_result.extend(self._send_whatsapp_notifications(message))

        sent = sum(1 for c in contacts_result if c["status"] == "sent")
        failed = sum(1 for c in contacts_result if c["status"] == "failed")
        skipped = sum(1 for c in contacts_result if c["status"] == "skipped")
        attempts = sent + failed

        if attempts == 0:
            status = "no_recipients"
        elif sent and not failed:
            status = "ok"
        elif sent and failed:
            status = "partial"
        else:
            status = "failed"

        summary: Dict[str, Any] = {
            "type": "sos_alert",
            "reason": reason,
            "timestamp": timestamp,
            "channel": channel,
            "sent": sent,
            "failed": failed,
            "skipped": skipped,
            "contacts": contacts_result,
            "status": status,
        }

        if self.emergency_callback:
            try:
                self.emergency_callback(summary)
            except Exception as e:
                self.logger.error(f"emergency_callback raised: {e}")

        self.logger.info(
            "SOS alert dispatch complete: %d sent / %d failed / %d skipped "
            "via %s (status=%s)",
            sent, failed, skipped, channel, status,
        )
        return summary

    def test_emergency_system(self) -> bool:
        """Dry-run: fires the emergency_callback with type='test_alert'
        but does NOT send any SMS. Used by smoke tests."""
        try:
            self.logger.info("Testing emergency system (no SMS sent)...")
            if self.emergency_callback:
                self.emergency_callback({
                    'type': 'test_alert',
                    'timestamp': datetime.now().isoformat(),
                    'message': 'Emergency system test',
                    'sent': 0,
                    'failed': 0,
                    'status': 'test',
                })
            self.logger.info("Emergency system test completed")
            return True
        except Exception as e:
            self.logger.error(f"Error testing emergency system: {e}")
            return False

    # ---------- contacts (in-memory; not used by the live SMS path) ----------

    def add_emergency_contact(self, name: str, phone_number: str, email: Optional[str] = None) -> None:
        """Append an in-memory contact entry. Currently informational
        only - the live SMS path reads from
        ``TWILIO_CONFIG['EMERGENCY_NUMBERS']``."""
        try:
            self.emergency_contacts.append({
                'name': name,
                'phone_number': phone_number,
                'email': email,
                'added_at': datetime.now().isoformat(),
            })
            self.logger.info(f"Emergency contact added: {name}")
        except Exception as e:
            self.logger.error(f"Error adding emergency contact: {e}")

    def get_emergency_contacts(self) -> List[Dict[str, Any]]:
        return list(self.emergency_contacts)

    # ---------- internals ----------

    @staticmethod
    def _build_alert_message(reason: str, timestamp: str) -> str:
        try:
            ts_human = datetime.fromisoformat(timestamp).strftime('%Y-%m-%d %H:%M:%S')
        except Exception:
            ts_human = timestamp
        return (
            "EMERGENCY ALERT\n\n"
            f"{reason} on the elderly home automation system.\n"
            f"Time: {ts_human}\n"
            "Please check on the resident immediately.\n\n"
            "This is an automated alert from the home automation system."
        )

    @staticmethod
    def _real_emergency_numbers() -> List[str]:
        """Return only non-empty configured emergency-contact strings.
        Empty placeholder entries (e.g. EMERGENCY_NUMBER_2='' for users
        with a single guardian) are filtered out silently rather than
        being counted as 'skipped' or producing WARNING logs."""
        raw_numbers = TWILIO_CONFIG.get('EMERGENCY_NUMBERS', []) or []
        return [str(r).strip() for r in raw_numbers if r and str(r).strip()]

    def _send_sms_notifications(self, message: str) -> List[Dict[str, Any]]:
        """Send ``message`` to every configured emergency number via SMS.

        Returns one result dict per attempted contact:
            ``{"to": "+85212345678", "status": "sent"|"skipped"|"failed",
              "error": Optional[str], "channel": "sms"}``
        """
        results: List[Dict[str, Any]] = []

        raw_numbers = self._real_emergency_numbers()
        if not raw_numbers:
            self.logger.warning("No EMERGENCY_NUMBERS configured; SMS path has no recipients")
            return results

        if not TWILIO_AVAILABLE or self.twilio_client is None:
            for raw in raw_numbers:
                results.append({
                    "to": raw, "status": "skipped",
                    "error": "twilio_unavailable", "channel": "sms",
                })
            self.logger.warning(
                "Twilio client not available; %d SMS contact(s) skipped", len(results),
            )
            return results

        from_num = _to_e164(TWILIO_CONFIG.get('FROM_NUMBER'))
        if from_num is None:
            self.logger.error("TWILIO_CONFIG['FROM_NUMBER'] is invalid; SMS path aborted")
            for raw in raw_numbers:
                results.append({
                    "to": raw, "status": "skipped",
                    "error": "invalid_from_number", "channel": "sms",
                })
            return results

        for raw in raw_numbers:
            to_num = _to_e164(raw)
            if to_num is None:
                self.logger.warning("Skipping invalid emergency number: %r", raw)
                results.append({
                    "to": raw, "status": "skipped",
                    "error": "invalid_number", "channel": "sms",
                })
                continue
            try:
                self.twilio_client.messages.create(
                    body=message, from_=from_num, to=to_num,
                )
                self.logger.info("SMS sent to %s", to_num)
                results.append({
                    "to": to_num, "status": "sent",
                    "error": None, "channel": "sms",
                })
            except TwilioException as e:
                self.logger.error("Twilio error sending SMS to %s: %s", to_num, e)
                results.append({
                    "to": to_num, "status": "failed",
                    "error": f"twilio:{e}", "channel": "sms",
                })
            except Exception as e:
                self.logger.error("Unexpected error sending SMS to %s: %s", to_num, e)
                results.append({
                    "to": to_num, "status": "failed",
                    "error": str(e), "channel": "sms",
                })

        return results

    def _send_whatsapp_notifications(self, message: str) -> List[Dict[str, Any]]:
        """Send ``message`` over WhatsApp via Twilio. Mirrors
        :meth:`_send_sms_notifications` but prefixes both From and To
        with ``"whatsapp:"`` (Twilio's required address scheme).

        Each recipient must have opted into the Twilio WhatsApp Sandbox
        first by sending the sandbox join code from their WhatsApp app.
        Until they do, sends to that number return Twilio error 63007
        ("Channel could not find To address") which we surface as a
        normal 'failed' result.
        """
        results: List[Dict[str, Any]] = []

        raw_numbers = self._real_emergency_numbers()
        if not raw_numbers:
            self.logger.warning(
                "No EMERGENCY_NUMBERS configured; WhatsApp path has no recipients"
            )
            return results

        if not TWILIO_AVAILABLE or self.twilio_client is None:
            for raw in raw_numbers:
                results.append({
                    "to": raw, "status": "skipped",
                    "error": "twilio_unavailable", "channel": "whatsapp",
                })
            self.logger.warning(
                "Twilio client not available; %d WhatsApp contact(s) skipped",
                len(results),
            )
            return results

        wa_from_raw = TWILIO_CONFIG.get('WHATSAPP_FROM') or TWILIO_CONFIG.get('FROM_NUMBER')
        wa_from_e164 = _to_e164(wa_from_raw)
        if wa_from_e164 is None:
            self.logger.error(
                "TWILIO_CONFIG['WHATSAPP_FROM']=%r is invalid; "
                "WhatsApp path aborted", wa_from_raw,
            )
            for raw in raw_numbers:
                results.append({
                    "to": raw, "status": "skipped",
                    "error": "invalid_whatsapp_from", "channel": "whatsapp",
                })
            return results
        wa_from_addr = f"whatsapp:{wa_from_e164}"

        for raw in raw_numbers:
            to_e164 = _to_e164(raw)
            if to_e164 is None:
                self.logger.warning("Skipping invalid emergency number: %r", raw)
                results.append({
                    "to": raw, "status": "skipped",
                    "error": "invalid_number", "channel": "whatsapp",
                })
                continue
            wa_to_addr = f"whatsapp:{to_e164}"
            try:
                self.twilio_client.messages.create(
                    body=message, from_=wa_from_addr, to=wa_to_addr,
                )
                self.logger.info("WhatsApp sent to %s", to_e164)
                results.append({
                    "to": to_e164, "status": "sent",
                    "error": None, "channel": "whatsapp",
                })
            except TwilioException as e:
                self.logger.error(
                    "Twilio error sending WhatsApp to %s: %s", to_e164, e,
                )
                results.append({
                    "to": to_e164, "status": "failed",
                    "error": f"twilio:{e}", "channel": "whatsapp",
                })
            except Exception as e:
                self.logger.error(
                    "Unexpected error sending WhatsApp to %s: %s", to_e164, e,
                )
                results.append({
                    "to": to_e164, "status": "failed",
                    "error": str(e), "channel": "whatsapp",
                })

        return results


if __name__ == "__main__":
    # Tiny manual test: instantiate, fire one alert, print the summary.
    # No SMS is actually sent unless TWILIO_CONFIG has real credentials
    # AND EMERGENCY_NUMBERS is non-empty.
    logging.basicConfig(level=logging.INFO)

    def _on_alert(alert):
        print(f"emergency_callback got: {alert}")

    svc = EmergencyService(emergency_callback=_on_alert)
    print("Dry-run test:")
    svc.test_emergency_system()
    print("\nLive trigger (will attempt SMS if Twilio is configured):")
    print(svc.trigger_sos_alert(reason="Manual __main__ trigger"))
