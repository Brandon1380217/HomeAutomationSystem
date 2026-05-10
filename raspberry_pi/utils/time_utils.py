"""
Time utility functions for Hong Kong timezone
Provides consistent Hong Kong time across the system
"""

from datetime import datetime, timezone, timedelta
from typing import Optional

# Hong Kong timezone (UTC+8, no DST)
HONG_KONG_OFFSET = timedelta(hours=8)
HONG_KONG_TZ = timezone(HONG_KONG_OFFSET, name='Asia/Hong_Kong')

# Try to use zoneinfo (Python 3.9+) or pytz as fallback
USE_ZONEINFO = False
USE_PYTZ = False

try:
    from zoneinfo import ZoneInfo
    HONG_KONG_TZ = ZoneInfo('Asia/Hong_Kong')
    USE_ZONEINFO = True
except ImportError:
    USE_ZONEINFO = False
    try:
        import pytz
        HONG_KONG_TZ = pytz.timezone('Asia/Hong_Kong')
        USE_PYTZ = True
    except ImportError:
        USE_PYTZ = False
        # Fallback to UTC+8 offset
        HONG_KONG_TZ = timezone(HONG_KONG_OFFSET, name='Asia/Hong_Kong')


def get_hong_kong_time() -> datetime:
    """
    Get current time in Hong Kong timezone
    
    Returns:
        datetime: Current datetime in Hong Kong timezone (timezone-aware)
    """
    if USE_ZONEINFO:
        return datetime.now(ZoneInfo('Asia/Hong_Kong'))
    elif USE_PYTZ:
        return datetime.now(pytz.timezone('Asia/Hong_Kong'))
    else:
        # Fallback: use UTC and add offset
        return datetime.now(timezone.utc).astimezone(HONG_KONG_TZ)


def get_hong_kong_time_naive() -> datetime:
    """
    Get current time in Hong Kong timezone as naive datetime
    (for compatibility with code that expects naive datetime)
    
    Returns:
        datetime: Current datetime in Hong Kong timezone (naive, no timezone info)
    """
    return get_hong_kong_time().replace(tzinfo=None)


def to_hong_kong_time(dt: datetime) -> datetime:
    """
    Convert a datetime to Hong Kong timezone
    
    Args:
        dt: datetime object (naive or timezone-aware)
        
    Returns:
        datetime: datetime in Hong Kong timezone
    """
    if dt.tzinfo is None:
        # Assume naive datetime is in UTC, convert to HK
        if USE_ZONEINFO:
            dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(ZoneInfo('Asia/Hong_Kong'))
        elif USE_PYTZ:
            dt = pytz.utc.localize(dt)
            return dt.astimezone(pytz.timezone('Asia/Hong_Kong'))
        else:
            dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(HONG_KONG_TZ)
    else:
        if USE_ZONEINFO:
            return dt.astimezone(ZoneInfo('Asia/Hong_Kong'))
        elif USE_PYTZ:
            return dt.astimezone(pytz.timezone('Asia/Hong_Kong'))
        else:
            return dt.astimezone(HONG_KONG_TZ)


def format_hong_kong_time(format_string: str = "%Y-%m-%d %H:%M:%S") -> str:
    """
    Get formatted current time in Hong Kong timezone
    
    Args:
        format_string: strftime format string
        
    Returns:
        str: Formatted time string
    """
    return get_hong_kong_time().strftime(format_string)
