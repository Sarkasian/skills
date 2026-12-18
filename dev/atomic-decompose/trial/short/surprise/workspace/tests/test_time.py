import unittest

from units import time as time_units


class TimeTest(unittest.TestCase):
    def test_hours_to_seconds(self):
        self.assertEqual(time_units.hours_to_seconds(1.5), 5400.0)

    def test_round_trip(self):
        self.assertAlmostEqual(time_units.seconds_to_hours(time_units.hours_to_seconds(7.0)), 7.0)

    def test_days(self):
        self.assertEqual(time_units.days_to_hours(2.0), 48.0)
        self.assertEqual(time_units.hours_to_days(-24.0), -1.0)


if __name__ == "__main__":
    unittest.main()
