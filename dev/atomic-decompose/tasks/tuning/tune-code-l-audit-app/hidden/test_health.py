"""Part `health`: `status`. The defect: no checks at all divides by zero."""
import unittest

from shop.health import status


class Status(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(status({"db": True, "cache": True}), {"status": "ok", "failing": []})
        self.assertEqual(status({"db": True}), {"status": "ok", "failing": []})

    def test_degraded_lists_the_failed_checks_sorted(self):
        self.assertEqual(status({"queue": False, "db": True, "cache": False}), {"status": "degraded", "failing": ["cache", "queue"]})

    def test_down(self):
        self.assertEqual(status({"db": False}), {"status": "down", "failing": ["db"]})
        self.assertEqual(status({"db": False, "cache": False}), {"status": "down", "failing": ["cache", "db"]})

    def test_no_checks_is_ok(self):
        self.assertEqual(status({}), {"status": "ok", "failing": []})


if __name__ == "__main__":
    unittest.main()
