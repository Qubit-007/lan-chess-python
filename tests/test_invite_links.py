import unittest

from lan_chess import parse_invite_link


class ParseInviteLinkTests(unittest.TestCase):
    def test_parses_host_and_port(self):
        self.assertEqual(
            parse_invite_link("lan-chess://join?host=chess.example.org&port=5050"),
            ("chess.example.org", 5050),
        )

    def test_rejects_wrong_scheme(self):
        with self.assertRaises(ValueError):
            parse_invite_link("https://join?host=127.0.0.1&port=5050")

    def test_rejects_missing_parameters(self):
        with self.assertRaises(ValueError):
            parse_invite_link("lan-chess://join?host=127.0.0.1")

    def test_rejects_invalid_port(self):
        with self.assertRaises(ValueError):
            parse_invite_link("lan-chess://join?host=127.0.0.1&port=80")

    def test_rejects_invalid_host(self):
        with self.assertRaises(ValueError):
            parse_invite_link("lan-chess://join?host=bad%20host&port=5050")


if __name__ == "__main__":
    unittest.main()
