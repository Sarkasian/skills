import unittest

from units import length


class LengthTest(unittest.TestCase):
    def test_metres_and_feet_round_trip(self):
        self.assertAlmostEqual(length.feet_to_metres(length.metres_to_feet(2.5)), 2.5)

    def test_one_metre_in_feet(self):
        self.assertAlmostEqual(length.metres_to_feet(1.0), 3.2808, places=4)

    def test_kilometres_and_miles(self):
        self.assertAlmostEqual(length.kilometres_to_miles(10.0), 6.2137, places=4)
        self.assertAlmostEqual(length.miles_to_kilometres(1.0), 1.6093, places=4)


if __name__ == "__main__":
    unittest.main()
