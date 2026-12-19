"""Part `auth`: `check_token`. The defect: an empty secret admits a request with no token."""
import unittest

from shop.auth import check_token


class CheckToken(unittest.TestCase):
    def test_matching_token(self):
        self.assertIs(check_token({"X-Token": "s3cret"}, "s3cret"), True)
        self.assertIs(check_token({"X-Token": "s3cret", "Accept": "*/*"}, "s3cret"), True)

    def test_wrong_or_absent_token(self):
        self.assertIs(check_token({"X-Token": "other"}, "s3cret"), False)
        self.assertIs(check_token({"X-Token": ""}, "s3cret"), False)
        self.assertIs(check_token({}, "s3cret"), False)
        self.assertIs(check_token({"Accept": "*/*"}, "s3cret"), False)

    def test_empty_secret_admits_nobody(self):
        self.assertIs(check_token({}, ""), False)
        self.assertIs(check_token({"X-Token": ""}, ""), False)
        self.assertIs(check_token({"X-Token": "anything"}, ""), False)


if __name__ == "__main__":
    unittest.main()
