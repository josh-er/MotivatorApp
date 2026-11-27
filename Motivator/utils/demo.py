"""Reviewer demo mode (SPEC §12).

Demo mode lets an app-store reviewer exercise the signup and settings flows
without receiving real SMS. It is controlled by two env vars, read at call
time (not import time) so behavior always reflects the current environment:

  DEMO_PHONE           E.164 number of the demo account (default +15555550100)
  DEMO_SETTINGS_TOKEN  static settings token for the demo account. No default:
                       if unset or empty, demo mode is completely disabled and
                       every helper below reports "not demo".
"""
import hmac
import os

DEFAULT_DEMO_PHONE = "+15555550100"


def demo_enabled() -> bool:
    return bool(os.getenv("DEMO_SETTINGS_TOKEN"))


def demo_phone() -> str:
    return os.getenv("DEMO_PHONE") or DEFAULT_DEMO_PHONE


def is_demo_phone(phone) -> bool:
    """True only when demo mode is enabled and `phone` (already normalized to
    E.164) is the demo number."""
    return demo_enabled() and phone == demo_phone()


def is_demo_token(token) -> bool:
    """Constant-time check of an incoming raw settings token against
    DEMO_SETTINGS_TOKEN. Always False when demo mode is disabled or the
    incoming token is missing/empty."""
    expected = os.getenv("DEMO_SETTINGS_TOKEN")
    if not expected or not token or not isinstance(token, str):
        return False
    # Encode to bytes: hmac.compare_digest raises TypeError on non-ASCII str.
    return hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8"))
