import unittest
import importlib.util
from pathlib import Path
from datetime import datetime
spec = importlib.util.spec_from_file_location("schedule_math", Path(__file__).resolve().parents[1] / "custom_components/zkh_center/schedule_math.py")
math = importlib.util.module_from_spec(spec)
spec.loader.exec_module(math)

class ScheduleTests(unittest.TestCase):
    def test_due(self):
        now = datetime(2026, 12, 15, 11, 0, tzinfo=math.MOSCOW)
        self.assertTrue(math.due(now, 15, "11:00:00"))
        self.assertFalse(math.due(now, 15, "11:00:01"))
        self.assertFalse(math.due(now, 16, "11:00:00"))
    def test_year_rollover(self):
        now = datetime(2026, 12, 15, 12, tzinfo=math.MOSCOW)
        self.assertEqual(math.next_slot(now, 15, "11:00:00", "2026-12").month, 1)
        self.assertEqual(math.next_slot(now, 15, "11:00:00", "2026-12").year, 2027)
    def test_pending_today(self):
        now = datetime(2026, 12, 15, 12, tzinfo=math.MOSCOW)
        self.assertEqual(math.next_slot(now, 15, "11:00:00").day, 15)
