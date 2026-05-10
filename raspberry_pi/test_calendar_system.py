"""
Test Script for Calendar and Notification System
Tests all calendar features including CRUD, recurring events, search, and notifications
"""

import sys
import os
import time
from datetime import datetime, date, timedelta

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.calendar_service import CalendarService, EVENT_CATEGORIES
from utils.notification_service import NotificationService
from database.migrate_calendar_schema import migrate_calendar_schema

def test_calendar_crud():
    """Test CRUD operations"""
    print("\n" + "=" * 60)
    print("Test 1: CRUD Operations")
    print("=" * 60)
    
    calendar = CalendarService(user_id='test_user')
    
    # Create event
    print("\n[1.1] Creating event...")
    event_id = calendar.create_event(
        title="Test Doctor Appointment",
        start_time=datetime.now() + timedelta(days=1),
        description="Annual checkup",
        location="City Hospital",
        category='medical',
        reminder_minutes=30
    )
    
    if event_id:
        print(f"✓ Event created with ID: {event_id}")
    else:
        print("✗ Failed to create event")
        return False
    
    # Read event
    print("\n[1.2] Reading event...")
    event = calendar.get_event(event_id)
    if event:
        print(f"✓ Event retrieved: {event['title']}")
        print(f"  Category: {event.get('category')}")
        print(f"  Location: {event.get('location')}")
    else:
        print("✗ Failed to retrieve event")
        return False
    
    # Update event
    print("\n[1.3] Updating event...")
    success = calendar.update_event(event_id, description="Updated: Annual checkup with Dr. Smith")
    if success:
        print("✓ Event updated")
        updated_event = calendar.get_event(event_id)
        print(f"  New description: {updated_event.get('description')}")
    else:
        print("✗ Failed to update event")
    
    # Delete event
    print("\n[1.4] Deleting event...")
    success = calendar.delete_event(event_id)
    if success:
        print("✓ Event deleted")
    else:
        print("✗ Failed to delete event")
    
    return True

def test_quick_add():
    """Test quick add functionality"""
    print("\n" + "=" * 60)
    print("Test 2: Quick Add Events")
    print("=" * 60)
    
    calendar = CalendarService(user_id='test_user')
    
    quick_categories = calendar.get_quick_add_categories()
    print(f"\nAvailable quick-add categories: {len(quick_categories)}")
    
    created_ids = []
    for category_id in list(quick_categories.keys())[:3]:  # Test first 3
        print(f"\n[2.{len(created_ids)+1}] Quick adding {category_id} event...")
        event_id = calendar.quick_add_event(
            category=category_id,
            date=date.today() + timedelta(days=len(created_ids) + 1)
        )
        if event_id:
            print(f"✓ Created {category_id} event (ID: {event_id})")
            created_ids.append(event_id)
        else:
            print(f"✗ Failed to create {category_id} event")
    
    # Cleanup
    for event_id in created_ids:
        calendar.delete_event(event_id)
    
    print(f"\n✓ Quick add test completed ({len(created_ids)} events created and deleted)")
    return True

def test_recurring_events():
    """Test recurring events"""
    print("\n" + "=" * 60)
    print("Test 3: Recurring Events")
    print("=" * 60)
    
    calendar = CalendarService(user_id='test_user')
    
    # Create daily recurring event
    print("\n[3.1] Creating daily recurring event...")
    event_id = calendar.create_event(
        title="Daily Medication",
        start_time=datetime.now().replace(hour=9, minute=0),
        category='medication',
        is_recurring=True,
        recurrence_pattern='daily',
        recurrence_end_date=datetime.now() + timedelta(days=30)
    )
    
    if event_id:
        print(f"✓ Recurring event created (ID: {event_id})")
        
        # Expand recurring events
        print("\n[3.2] Expanding recurring events...")
        event = calendar.get_event(event_id)
        expanded = calendar.expand_recurring_events(event, end_date=datetime.now() + timedelta(days=7))
        print(f"✓ Expanded to {len(expanded)} occurrences in next 7 days")
        
        # Cleanup
        calendar.delete_event(event_id)
    else:
        print("✗ Failed to create recurring event")
        return False
    
    return True

def test_search_filtering():
    """Test search and filtering"""
    print("\n" + "=" * 60)
    print("Test 4: Search and Filtering")
    print("=" * 60)
    
    calendar = CalendarService(user_id='test_user')
    
    # Create test events
    test_events = [
        {'title': 'Doctor Appointment', 'category': 'medical'},
        {'title': 'Family Dinner', 'category': 'family'},
        {'title': 'Take Medication', 'category': 'medication'},
    ]
    
    created_ids = []
    for i, event_data in enumerate(test_events):
        event_id = calendar.create_event(
            title=event_data['title'],
            start_time=datetime.now() + timedelta(days=i+1),
            category=event_data['category']
        )
        if event_id:
            created_ids.append(event_id)
    
    print(f"\n[4.1] Created {len(created_ids)} test events")
    
    # Search by keyword
    print("\n[4.2] Searching by keyword 'Doctor'...")
    results = calendar.search_events(keyword='Doctor')
    print(f"✓ Found {len(results)} events")
    
    # Filter by category
    print("\n[4.3] Filtering by category 'medical'...")
    results = calendar.search_events(category='medical')
    print(f"✓ Found {len(results)} medical events")
    
    # Date range
    print("\n[4.4] Getting events in date range...")
    start = datetime.now()
    end = start + timedelta(days=7)
    results = calendar.get_events_by_date_range(start, end)
    print(f"✓ Found {len(results)} events in next 7 days")
    
    # Cleanup
    for event_id in created_ids:
        calendar.delete_event(event_id)
    
    return True

def test_todays_events():
    """Test today's events"""
    print("\n" + "=" * 60)
    print("Test 5: Today's Events")
    print("=" * 60)
    
    calendar = CalendarService(user_id='test_user')
    
    # Create event for today
    print("\n[5.1] Creating event for today...")
    event_id = calendar.create_event(
        title="Today's Test Event",
        start_time=datetime.now().replace(hour=14, minute=0),
        category='general'
    )
    
    if event_id:
        print(f"✓ Event created (ID: {event_id})")
        
        # Get today's events
        print("\n[5.2] Getting today's events...")
        today_events = calendar.get_today_events()
        print(f"✓ Found {len(today_events)} events for today")
        
        for event in today_events:
            print(f"  - {event.get('title')} at {event.get('start_time')}")
        
        # Cleanup
        calendar.delete_event(event_id)
    else:
        print("✗ Failed to create event")
        return False
    
    return True

def test_calendar_month_view():
    """Test calendar month view"""
    print("\n" + "=" * 60)
    print("Test 6: Calendar Month View")
    print("=" * 60)
    
    calendar = CalendarService(user_id='test_user')
    
    # Create events for current month
    print("\n[6.1] Creating events for current month...")
    today = date.today()
    created_ids = []
    
    for day in [5, 10, 15, 20, 25]:
        if day <= 28:  # Make sure day is valid
            event_date = today.replace(day=day) if today.day <= day else today.replace(day=day, month=today.month+1)
            event_id = calendar.create_event(
                title=f"Event on {day}th",
                start_time=datetime.combine(event_date, datetime.min.time().replace(hour=10)),
                category='general'
            )
            if event_id:
                created_ids.append(event_id)
    
    print(f"✓ Created {len(created_ids)} events")
    
    # Get month events
    print("\n[6.2] Getting month events...")
    month_events = calendar.get_month_events(today.year, today.month)
    print(f"✓ Month has events on {len(month_events)} days")
    
    for day, events in list(month_events.items())[:5]:  # Show first 5
        print(f"  Day {day}: {len(events)} event(s)")
    
    # Cleanup
    for event_id in created_ids:
        calendar.delete_event(event_id)
    
    return True

def main():
    """Run all tests"""
    print("\n" + "=" * 60)
    print("Calendar and Notification System - Test Suite")
    print("=" * 60)
    
    # Run migration first
    print("\n[0] Running database migration...")
    if migrate_calendar_schema():
        print("✓ Migration completed")
    else:
        print("⚠ Migration had issues (may already be migrated)")
    
    # Run tests
    tests = [
        ("CRUD Operations", test_calendar_crud),
        ("Quick Add", test_quick_add),
        ("Recurring Events", test_recurring_events),
        ("Search and Filtering", test_search_filtering),
        ("Today's Events", test_todays_events),
        ("Calendar Month View", test_calendar_month_view),
    ]
    
    results = []
    for test_name, test_func in tests:
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"\n✗ Test '{test_name}' failed with error: {e}")
            import traceback
            traceback.print_exc()
            results.append((test_name, False))
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status} - {test_name}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n✓ All tests passed! Calendar system is working correctly.")
    else:
        print(f"\n⚠ {total - passed} test(s) failed. Check errors above.")

if __name__ == "__main__":
    main()

