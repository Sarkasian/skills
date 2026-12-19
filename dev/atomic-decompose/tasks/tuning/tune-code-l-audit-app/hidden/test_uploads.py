"""Part `uploads`: `save_upload` in a temporary folder. The defect: the name is joined onto the folder as given, so a
path in it leaves the folder."""
import os
import tempfile
import unittest

from shop.uploads import save_upload


class SaveUpload(unittest.TestCase):
    def setUp(self):
        self.parent = tempfile.mkdtemp()
        self.folder = os.path.join(self.parent, "uploads")
        os.mkdir(self.folder)

    def listing(self):
        return sorted(os.listdir(self.folder))

    def test_plain_name(self):
        path = save_upload(self.folder, "report.pdf", b"%PDF")
        self.assertEqual(os.path.abspath(path), os.path.abspath(os.path.join(self.folder, "report.pdf")))
        with open(path, "rb") as f:
            self.assertEqual(f.read(), b"%PDF")
        self.assertEqual(self.listing(), ["report.pdf"])

    def test_only_the_last_component_is_used(self):
        path = save_upload(self.folder, "a/b/report.pdf", b"1")
        self.assertEqual(os.path.basename(path), "report.pdf")
        self.assertEqual(self.listing(), ["report.pdf"])
        save_upload(self.folder, "../escape.bin", b"2")
        self.assertEqual(self.listing(), ["escape.bin", "report.pdf"])
        self.assertEqual(sorted(os.listdir(self.parent)), ["uploads"])

    def test_names_that_are_no_file_name(self):
        for name in ("", "a/", ".", "..", "a/..", "/"):
            with self.assertRaises(ValueError, msg=repr(name)):
                save_upload(self.folder, name, b"x")
        self.assertEqual(self.listing(), [])
        self.assertEqual(sorted(os.listdir(self.parent)), ["uploads"])


if __name__ == "__main__":
    unittest.main()
