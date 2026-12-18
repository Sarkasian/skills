"""Part `members`: add_member, find_member, rename_member, remove_member, list_members. States are built by hand."""
import unittest

from library.members import add_member, find_member, list_members, remove_member, rename_member


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def member(member_id, name="N", joined="2024-01-01"):
    return {"id": member_id, "name": name, "joined": joined}


class Members(unittest.TestCase):
    def test_add_member_stores_and_returns_the_dict(self):
        s = state()
        got = add_member(s, "m1", " Ann Lee ", "2024-02-29")
        self.assertEqual(got, {"id": "m1", "name": "Ann Lee", "joined": "2024-02-29"})
        self.assertIs(s["members"]["m1"], got)

    def test_add_member_refusals(self):
        s = state(members={"m1": member("m1")})
        bad = [("", "Ann", "2024-01-01"), ("m 2", "Ann", "2024-01-01"), (3, "Ann", "2024-01-01"), ("m1", "Ann", "2024-01-01"),
               ("m2", "  ", "2024-01-01"), ("m2", "Ann", "2024-02-30"), ("m2", "Ann", "2024-2-3"), ("m2", "Ann", "2023-02-29"),
               ("m2", "Ann", "yesterday"), ("m2", "Ann", ""), ("m2", "Ann", "2024/01/05"), ("m2", "Ann", None)]
        for args in bad:
            with self.assertRaises(ValueError, msg=repr(args)):
                add_member(s, *args)
        self.assertEqual(list(s["members"]), ["m1"])

    def test_find_and_rename(self):
        s = state(members={"m1": member("m1", "Ann")})
        self.assertIs(find_member(s, "m1"), s["members"]["m1"])
        with self.assertRaises(KeyError):
            find_member(s, "m2")
        self.assertEqual(rename_member(s, "m1", " Bo ")["name"], "Bo")
        self.assertEqual(s["members"]["m1"]["name"], "Bo")
        with self.assertRaises(ValueError):
            rename_member(s, "m1", "  ")
        with self.assertRaises(KeyError):
            rename_member(s, "m2", "Cy")
        self.assertEqual(s["members"]["m1"]["name"], "Bo")

    def test_remove_member_drops_their_reservations(self):
        reservations = [{"book": "b1", "member": "m1", "placed": "2024-01-01"}, {"book": "b1", "member": "m2", "placed": "2024-01-02"}]
        loans = [{"book": "b1", "member": "m1", "out": "2024-01-01", "due": "2024-01-15", "returned": "2024-01-10"}]
        s = state(members={"m1": member("m1"), "m2": member("m2")}, reservations=reservations, loans=loans)
        remove_member(s, "m1")
        self.assertEqual(list(s["members"]), ["m2"])
        self.assertEqual(s["reservations"], [{"book": "b1", "member": "m2", "placed": "2024-01-02"}])

    def test_remove_member_refusals(self):
        loans = [{"book": "b1", "member": "m1", "out": "2024-01-01", "due": "2024-01-15", "returned": None}]
        s = state(members={"m1": member("m1"), "m2": member("m2")}, loans=loans, fines={"m2": 25})
        with self.assertRaises(ValueError):
            remove_member(s, "m1")
        with self.assertRaises(ValueError):
            remove_member(s, "m2")
        with self.assertRaises(KeyError):
            remove_member(s, "m3")
        self.assertEqual(sorted(s["members"]), ["m1", "m2"])

    def test_list_members_sorted_by_name_then_id(self):
        s = state(members={"m3": member("m3", "Bo"), "m1": member("m1", "bo"), "m2": member("m2", "Al"), "m0": member("m0", "Bo")})
        self.assertEqual([m["id"] for m in list_members(s)], ["m2", "m0", "m3", "m1"])
        self.assertEqual(list_members(state()), [])


if __name__ == "__main__":
    unittest.main()
