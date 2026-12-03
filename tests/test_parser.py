import unittest

from app.parser import parse_reply


class ParserTests(unittest.TestCase):
    def check(self, cases, expected):
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_reply(text).status, expected)

    def test_safe(self):
        self.check(["SAFE", "safe", " Safe! ", "we're ok", "Evacuated, all good"], "SAFE")

    def test_help(self):
        self.check(["HELP", "help!!", "SOS", "need a ride", "we're stuck", "can't leave", "not safe", "cant get out", "cannot get out", "blocked", "no gas", "wont start", "on fire"], "HELP")

    def test_away(self):
        self.check(["AWAY", "away", "not home", "We're out of town", "safe, we're away"], "AWAY")

    def test_unclear(self):
        # 'out' and 'good' alone are too vague to mean SAFE; the AI reads these.
        self.check(["", "   ", "?", "what is this", "who is this", "maybe",
                    "we are out", "good luck everyone"], "UNCLEAR")

    def test_help_beats_safe(self):
        # A wrong SAFE is the dangerous mistake, so any help signal wins.
        self.check(["safe but neighbour needs help", "ok help"], "HELP")

    def test_curly_apostrophe(self):
        self.assertEqual(parse_reply("can’t leave").status, "HELP")

    def test_confident_only_for_bare_keyword(self):
        self.assertTrue(parse_reply("SAFE").confident)
        self.assertFalse(parse_reply("we're all safe now").confident)


if __name__ == "__main__":
    unittest.main()
