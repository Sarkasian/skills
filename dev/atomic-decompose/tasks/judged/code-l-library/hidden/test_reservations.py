"""Part `reservations`: reserve, cancel, queue, next_in_line, expire_reservations. States are built by hand."""
import unittest

from library.reservations import cancel, expire_reservations, next_in_line, queue, reserve


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def book(book_id):
    return {"id": book_id, "title": "T", "author": "A", "year": 2000, "copies": 1}


def member(member_id):
    return {"id": member_id, "name": "N", "joined": "2024-01-01"}


def reservation(book_id, member_id, placed="2024-01-01"):
    return {"book": book_id, "member": member_id, "placed": placed}


class Reservations(unittest.TestCase):
    def setUp(self):
        self.s = state(books={"b1": book("b1"), "b2": book("b2")}, members={"m1": member("m1"), "m2": member("m2"), "m3": member("m3")})

    def test_reserve_appends_and_returns_the_position(self):
        self.assertEqual(reserve(self.s, "b1", "m1", "2024-03-01"), 1)
        self.assertEqual(reserve(self.s, "b2", "m1", "2024-03-01"), 1)
        self.assertEqual(reserve(self.s, "b1", "m2", "2024-03-02"), 2)
        self.assertEqual(reserve(self.s, "b1", "m3", "2024-03-03"), 3)
        self.assertEqual(self.s["reservations"], [reservation("b1", "m1", "2024-03-01"), reservation("b2", "m1", "2024-03-01"),
                                                  reservation("b1", "m2", "2024-03-02"), reservation("b1", "m3", "2024-03-03")])

    def test_reserve_unknown_ids(self):
        with self.assertRaises(KeyError):
            reserve(self.s, "b9", "m1", "2024-03-01")
        with self.assertRaises(KeyError):
            reserve(self.s, "b1", "m9", "2024-03-01")
        self.assertEqual(self.s["reservations"], [])

    def test_reserve_refusals(self):
        self.s["loans"].append({"book": "b1", "member": "m1", "out": "2024-02-01", "due": "2024-02-15", "returned": None})
        self.s["loans"].append({"book": "b2", "member": "m1", "out": "2024-02-01", "due": "2024-02-15", "returned": "2024-02-10"})
        with self.assertRaises(ValueError):
            reserve(self.s, "b1", "m1", "2024-03-01")
        reserve(self.s, "b2", "m1", "2024-03-01")  # a returned loan does not stand in the way
        with self.assertRaises(ValueError):
            reserve(self.s, "b2", "m1", "2024-03-02")
        self.assertEqual(len(self.s["reservations"]), 1)

    def test_queue_and_next_in_line(self):
        self.s["reservations"] = [reservation("b1", "m2"), reservation("b2", "m3"), reservation("b1", "m1")]
        self.assertEqual(queue(self.s, "b1"), ["m2", "m1"])
        self.assertEqual(queue(self.s, "b2"), ["m3"])
        self.assertEqual(queue(self.s, "b9"), [])
        self.assertEqual(next_in_line(self.s, "b1"), "m2")
        self.assertIsNone(next_in_line(self.s, "b9"))

    def test_cancel(self):
        self.s["reservations"] = [reservation("b1", "m2"), reservation("b1", "m1"), reservation("b1", "m3")]
        cancel(self.s, "b1", "m1")
        self.assertEqual(queue(self.s, "b1"), ["m2", "m3"])
        with self.assertRaises(ValueError):
            cancel(self.s, "b1", "m1")
        with self.assertRaises(ValueError):
            cancel(self.s, "b2", "m2")
        self.assertEqual(len(self.s["reservations"]), 2)

    def test_expire_reservations(self):
        self.s["reservations"] = [reservation("b1", "m1", "2024-01-01"), reservation("b1", "m2", "2024-01-31"),
                                  reservation("b2", "m3", "2024-01-30"), reservation("b2", "m1", "2024-02-15")]
        self.assertEqual(expire_reservations(self.s, "2024-03-01"), 2)  # 60 and 31 days ago go; 30 days ago stays
        self.assertEqual(self.s["reservations"], [reservation("b1", "m2", "2024-01-31"), reservation("b2", "m1", "2024-02-15")])
        self.assertEqual(expire_reservations(self.s, "2024-03-02"), 1)
        self.assertEqual(self.s["reservations"], [reservation("b2", "m1", "2024-02-15")])
        self.assertEqual(expire_reservations(self.s, "2024-03-16"), 0)  # exactly 30 days is kept
        self.assertEqual(expire_reservations(self.s, "2024-03-17"), 1)
        self.assertEqual(expire_reservations(self.s, "2024-03-17", keep_days=0), 0)

    def test_expire_with_keep_days(self):
        self.s["reservations"] = [reservation("b1", "m1", "2024-03-01"), reservation("b1", "m2", "2024-03-05")]
        self.assertEqual(expire_reservations(self.s, "2024-03-08", keep_days=3), 1)
        self.assertEqual(queue(self.s, "b1"), ["m2"])


if __name__ == "__main__":
    unittest.main()
