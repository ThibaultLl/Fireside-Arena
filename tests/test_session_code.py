import unittest

from hearthforge.network.session_code import decode_session, encode_session


class SessionCodeTest(unittest.TestCase):
    def test_known_code(self):
        self.assertEqual(encode_session("82.120.45.10", 55432), "HF-52782D0AD888")
        self.assertEqual(decode_session(" hf-52782d0ad888 "), ("82.120.45.10", 55432))

    def test_loopback_roundtrip(self):
        for port in (1, 55432, 65535):
            self.assertEqual(decode_session(encode_session("127.0.0.1", port)), ("127.0.0.1", port))

    def test_rejects_malformed_codes(self):
        for code in ("bad", "HF-7F0000010000", "HF-7F000001ZZZZ"):
            with self.subTest(code=code), self.assertRaises(ValueError):
                decode_session(code)
