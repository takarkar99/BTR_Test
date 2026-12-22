import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from alarm_task import Alarm, AlarmClock, AlarmStore, validate_time


class AlarmClockTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = AlarmStore(Path(self.temp.name) / "alarms.json")
        self.clock = AlarmClock(self.store)

    def tearDown(self):

        self.temp.cleanup()

    def test_add_and_persist(self):

        alarm = self.clock.add("07:05", "Wake up")
        loaded = self.clock.list_alarms()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].id, alarm.id)
        self.assertEqual(loaded[0].label, "Wake up")

    def test_invalid_time(self):

        with self.assertRaises(ValueError):
            validate_time("25:61")

    def test_remove_and_toggle(self):

        alarm = self.clock.add("08:00", "Test")
        self.assertTrue(self.clock.set_enabled(alarm.id, False))
        self.assertFalse(self.clock.list_alarms()[0].enabled)
        self.assertTrue(self.clock.remove(alarm.id))
        self.assertFalse(self.clock.remove(alarm.id))

    def test_recurring_next_occurrence(self):
        
        alarm = Alarm("x", "09:00", days=("tue",))
        now = datetime(2026, 12, 22, 8, 0)  # Tuesday
        self.assertEqual(alarm.next_occurrence(now), datetime(2026, 12, 22, 9, 0))


if __name__ == "__main__":
    unittest.main()
