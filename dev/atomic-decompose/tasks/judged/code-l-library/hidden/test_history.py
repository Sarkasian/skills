"""Part `history`: record, member_history, book_history, events_between, counts_by_kind, last_event. States are built by hand."""
import unittest

from library.history import book_history, counts_by_kind, events_between, last_event, member_history, record


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def event(when, kind, book=None, member=None):
    return {"when": when, "kind": kind, "book": book, "member": member}


EVENTS = [event("2024-01-05", "lend", "b1", "m1"), event("2024-01-06", "reserve", "b1", "m2"), event("2024-01-20", "return", "b1", "m1"),
          event("2024-01-20", "fine", "b1", "m1"), event("2024-01-21", "payment", None, "m1"), event("2024-02-01", "lend", "b1", "m2"),
          event("2024-02-02", "cancel", "b2", "m2")]


class History(unittest.TestCase):
    def test_record_appends_and_returns_the_event(self):
        s = state()
        got = record(s, "2024-01-05", "lend", "b1", "m1")
        self.assertEqual(got, event("2024-01-05", "lend", "b1", "m1"))
        self.assertIs(s["history"][0], got)
        self.assertEqual(record(s, "2024-01-06", "payment", member="m1"), event("2024-01-06", "payment", None, "m1"))
        self.assertEqual(record(s, "2024-01-07", "renew"), event("2024-01-07", "renew"))
        self.assertEqual(len(s["history"]), 3)

    def test_every_kind_is_accepted(self):
        s = state()
        for kind in ("lend", "return", "renew", "reserve", "cancel", "fine", "payment"):
            record(s, "2024-01-01", kind, "b1", "m1")
        self.assertEqual([e["kind"] for e in s["history"]], ["lend", "return", "renew", "reserve", "cancel", "fine", "payment"])

    def test_unknown_kind_is_refused(self):
        s = state()
        for kind in ("Lend", "borrow", "", None, "lend "):
            with self.assertRaises(ValueError, msg=repr(kind)):
                record(s, "2024-01-01", kind, "b1", "m1")
        self.assertEqual(s["history"], [])

    def test_member_and_book_history(self):
        s = state(history=list(EVENTS))
        self.assertEqual(member_history(s, "m1"), [EVENTS[0], EVENTS[2], EVENTS[3], EVENTS[4]])
        self.assertEqual(member_history(s, "m9"), [])
        self.assertEqual(book_history(s, "b1"), [EVENTS[0], EVENTS[1], EVENTS[2], EVENTS[3], EVENTS[5]])
        self.assertEqual(book_history(s, "b2"), [EVENTS[6]])

    def test_events_between(self):
        s = state(history=list(EVENTS))
        self.assertEqual(events_between(s, "2024-01-06", "2024-01-20"), EVENTS[1:4])
        self.assertEqual(events_between(s, "2024-01-20", "2024-01-20"), EVENTS[2:4])
        self.assertEqual(events_between(s, "2024-03-01", "2024-03-31"), [])
        self.assertEqual(events_between(s, "2000-01-01", "2100-01-01"), EVENTS)

    def test_counts_by_kind(self):
        s = state(history=list(EVENTS))
        counts = counts_by_kind(s)
        self.assertEqual(counts, {"cancel": 1, "fine": 1, "lend": 2, "payment": 1, "reserve": 1, "return": 1})
        self.assertEqual(list(counts), ["cancel", "fine", "lend", "payment", "reserve", "return"])
        self.assertEqual(counts_by_kind(state()), {})

    def test_last_event(self):
        s = state(history=list(EVENTS))
        self.assertEqual(last_event(s), EVENTS[6])
        self.assertEqual(last_event(s, "lend"), EVENTS[5])
        self.assertEqual(last_event(s, "fine"), EVENTS[3])
        self.assertIsNone(last_event(s, "renew"))
        self.assertIsNone(last_event(state()))


if __name__ == "__main__":
    unittest.main()
