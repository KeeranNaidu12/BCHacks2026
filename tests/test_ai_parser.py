"""The AI reply reader: answer validation, the safety rules, and how the webhook uses it.

Groq is never called: its answers are faked. Database tests need TEST_DATABASE_URL (see tests/conftest.py).
"""
import io
import json
import unittest
from unittest import mock

from flask import Flask
from sqlalchemy import select

from app import ai_parser
from app.ai_parser import AiFlag, AiReading, combine, parse_answer, read_reply
from app.extensions import db
from app.models import CheckIn, Flag, Message
from conftest import DatabaseTestCase

NGUYENS = "we're out but the Nguyens next door have no car and I don't see their lights"


def answer(status="SAFE", flags=()):
    return json.dumps({"status": status, "flags": [{"kind": k, "text": t} for k, t in flags]})


class ParseAnswerTests(unittest.TestCase):
    def test_valid_answer(self):
        reading = parse_answer(answer("SAFE", [("other_household_at_risk", "Nguyens next door, no car")]))
        self.assertEqual(reading, AiReading("SAFE", (AiFlag("other_household_at_risk", "Nguyens next door, no car"),)))

    def test_unknown_status_is_rejected(self):
        for status in ("safe", "EVACUATE", "", None, 3):
            with self.subTest(status=status):
                self.assertIsNone(parse_answer(json.dumps({"status": status})))

    def test_not_an_object_is_rejected(self):
        self.assertIsNone(parse_answer("[1, 2]"))

    def test_bad_json_raises_so_read_reply_falls_back(self):
        with self.assertRaises(ValueError):
            parse_answer("not json")

    def test_unknown_flag_kinds_and_empty_texts_are_dropped(self):
        reading = parse_answer(json.dumps({"status": "SAFE", "flags": [
            {"kind": "delete_everything", "text": "x"}, {"kind": "pet_left_behind", "text": "  "},
            "nonsense", {"kind": "pet_left_behind", "text": "Dog   still inside"},
        ]}))
        self.assertEqual(reading.flags, (AiFlag("pet_left_behind", "Dog still inside"),))

    def test_flags_are_capped_and_trimmed(self):
        reading = parse_answer(answer("HELP", [("other", "x" * 500)] * 5))
        self.assertEqual(len(reading.flags), 3)
        self.assertEqual(len(reading.flags[0].text), 200)

    def test_missing_flags_is_fine(self):
        self.assertEqual(parse_answer('{"status": "AWAY"}'), AiReading("AWAY"))


class CombineTests(unittest.TestCase):
    """The safety rules: settle UNCLEAR, raise to HELP, never lower HELP."""

    def test_no_ai_keeps_keyword_result(self):
        for status in ("SAFE", "HELP", "AWAY", "UNCLEAR"):
            self.assertEqual(combine(status, None), (status, "keyword"))

    def test_ai_settles_unclear(self):
        for status in ("SAFE", "HELP", "AWAY"):
            self.assertEqual(combine("UNCLEAR", AiReading(status)), (status, "ai"))
        self.assertEqual(combine("UNCLEAR", AiReading("UNCLEAR")), ("UNCLEAR", "keyword"))

    def test_ai_never_lowers_help(self):
        for status in ("SAFE", "AWAY", "UNCLEAR"):
            self.assertEqual(combine("HELP", AiReading(status)), ("HELP", "keyword"))

    def test_ai_can_raise_to_help(self):
        self.assertEqual(combine("SAFE", AiReading("HELP")), ("HELP", "ai"))
        self.assertEqual(combine("AWAY", AiReading("HELP")), ("HELP", "ai"))

    def test_ai_cant_switch_between_safe_and_away(self):
        self.assertEqual(combine("SAFE", AiReading("AWAY")), ("SAFE", "keyword"))
        self.assertEqual(combine("AWAY", AiReading("SAFE")), ("AWAY", "keyword"))

    def test_ai_can_doubt_a_keyword_safe(self):
        self.assertEqual(combine("SAFE", AiReading("UNCLEAR")), ("UNCLEAR", "ai"))


class ReadReplyTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(AI_PROVIDER="groq", GROQ_API_KEY="test-key", GROQ_MODEL="")
        context = self.app.app_context()
        context.push()
        self.addCleanup(context.pop)

    def groq_returns(self, content):
        body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        return mock.patch.object(ai_parser, "urlopen", return_value=io.BytesIO(body))

    def test_reads_a_reply(self):
        with self.groq_returns(answer("SAFE", [("other_household_at_risk", "Nguyens, no car")])) as urlopen:
            reading = read_reply(NGUYENS)
        self.assertEqual(reading.status, "SAFE")
        request = urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(request.headers["Authorization"], "Bearer test-key")
        self.assertEqual(payload["model"], "openai/gpt-oss-20b")
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["temperature"], 0)

    def test_only_the_reply_text_is_sent(self):
        with self.groq_returns(answer()) as urlopen:
            read_reply(NGUYENS)
        messages = json.loads(urlopen.call_args.args[0].data)["messages"]
        self.assertEqual(messages[1], {"role": "user", "content": NGUYENS})
        self.assertEqual(len(messages), 2)  # the instructions and the reply, nothing else

    def test_long_replies_are_cut(self):
        with self.groq_returns(answer()) as urlopen:
            read_reply("a" * 5000)
        self.assertEqual(len(json.loads(urlopen.call_args.args[0].data)["messages"][1]["content"]), 1000)

    def test_other_models_dont_get_reasoning_effort(self):
        self.app.config["GROQ_MODEL"] = "some/other-model"
        with self.groq_returns(answer()) as urlopen:
            read_reply("hello")
        payload = json.loads(urlopen.call_args.args[0].data)
        self.assertEqual(payload["model"], "some/other-model")
        self.assertNotIn("reasoning_effort", payload)

    def test_off_by_default_and_never_calls_out(self):
        with mock.patch.object(ai_parser, "urlopen") as urlopen:
            self.app.config["AI_PROVIDER"] = "none"
            self.assertIsNone(read_reply(NGUYENS))
            self.app.config.update(AI_PROVIDER="groq", GROQ_API_KEY="")
            with self.assertLogs("app.ai_parser", "WARNING"):
                self.assertIsNone(read_reply(NGUYENS))
            self.app.config["GROQ_API_KEY"] = "test-key"
            self.assertIsNone(read_reply("   "))
        urlopen.assert_not_called()

    def test_any_failure_falls_back(self):
        for failure in (TimeoutError("slow"), OSError("HTTP Error 429: Too Many Requests")):
            with self.subTest(failure=failure), mock.patch.object(ai_parser, "urlopen", side_effect=failure), \
                    self.assertLogs("app.ai_parser", "WARNING"):
                self.assertIsNone(read_reply(NGUYENS))

    def test_malformed_answers_fall_back(self):
        with self.groq_returns("not json"), self.assertLogs("app.ai_parser", "WARNING"):
            self.assertIsNone(read_reply(NGUYENS))
        with self.groq_returns('{"status": "MAYBE"}'):
            self.assertIsNone(read_reply(NGUYENS))


class WebhookWithAiTests(DatabaseTestCase):
    """B's webhook: keywords first, then the AI for replies the keywords weren't sure about."""

    PHONE = "+12505550200"

    def setUp(self):
        super().setUp()
        self.app.config["SMS_PROVIDER"] = "mock"
        self.signup()
        self.group_id = self.create_group()["id"]
        self.add_household(self.group_id, phone=self.PHONE)
        self.assertEqual(self.client.post(f"/api/groups/{self.group_id}/checkin").status_code, 201)

    def text(self, body, reading=None):
        """Send a reply from the household with the AI's answer faked. Returns (response, AI was asked)."""
        with mock.patch("app.webhooks.routes.read_reply", return_value=reading) as fake:
            response = self.app.test_client().post("/sms/inbound", data={"From": self.PHONE, "Body": body})
        self.assertEqual(response.status_code, 200)
        return response, fake.called

    def checkin(self) -> CheckIn:
        with self.app.app_context():
            return db.session.scalar(select(CheckIn))

    def flags(self) -> list[tuple[str, str]]:
        with self.app.app_context():
            return [(f.kind, f.text) for f in db.session.scalars(select(Flag))]

    def test_ai_settles_an_unclear_reply_and_flags_the_neighbours(self):
        reading = AiReading("SAFE", (AiFlag("other_household_at_risk", "Nguyens next door, no car"),))
        response, asked = self.text("we're at the rec centre. the nguyens' lights were still on", reading)
        self.assertTrue(asked)
        checkin = self.checkin()
        self.assertEqual((checkin.status, checkin.parsed_by), ("SAFE", "ai"))
        self.assertEqual(checkin.ai_flags["flags"][0]["kind"], "other_household_at_risk")
        self.assertEqual(self.flags(), [("other_household_at_risk", "Nguyens next door, no car")])
        self.assertIn(b"marked SAFE", response.data)

    def test_the_nguyens_example_stays_help_with_a_flag(self):
        # "no car" is a keyword HELP phrase, so the AI can't lower it to SAFE. The captain is alerted,
        # sees the flag explaining it's the neighbours, and can mark the sender SAFE with one tap.
        reading = AiReading("SAFE", (AiFlag("other_household_at_risk", "Nguyens next door, no car"),))
        self.text(NGUYENS, reading)
        self.assertEqual((self.checkin().status, self.checkin().parsed_by), ("HELP", "keyword"))
        self.assertEqual(self.flags(), [("other_household_at_risk", "Nguyens next door, no car")])

    def test_confident_keyword_replies_never_reach_the_ai(self):
        _, asked = self.text("SAFE", AiReading("HELP"))
        self.assertFalse(asked)
        self.assertEqual((self.checkin().status, self.checkin().parsed_by), ("SAFE", "keyword"))

    def test_ai_never_lowers_a_keyword_help(self):
        _, asked = self.text("help my neighbour, we're fine", AiReading("SAFE", (AiFlag("other_household_at_risk", "neighbour"),)))
        self.assertTrue(asked)
        self.assertEqual((self.checkin().status, self.checkin().parsed_by), ("HELP", "keyword"))
        self.assertEqual(len(self.flags()), 1)  # the warning is still recorded

    def test_ai_can_raise_to_help_and_the_captain_is_texted(self):
        _, asked = self.text("ok but my leg is broken", AiReading("HELP"))
        self.assertTrue(asked)
        self.assertEqual((self.checkin().status, self.checkin().parsed_by), ("HELP", "ai"))
        with self.app.app_context():
            alerts = db.session.scalars(select(Message).where(Message.contact_id.is_(None))).all()
            self.assertTrue(any("replied HELP" in m.body for m in alerts))

    def test_without_ai_unclear_works_as_before(self):
        response, asked = self.text("is this the fire thing??", None)
        self.assertTrue(asked)
        self.assertEqual(self.checkin().status, "UNCLEAR")
        self.assertEqual(self.flags(), [])
        self.assertIn(b"didn", response.data)  # "sorry, we didn't understand"

    def test_captain_dashboard_shows_the_flags(self):
        self.text("at the rec centre, dog still in the house", AiReading("SAFE", (AiFlag("pet_left_behind", "Dog still inside"),)))
        flags = self.client.get(f"/api/groups/{self.group_id}/map").get_json()["flags"]
        self.assertEqual([(f["kind"], f["text"], f["reportedBy"]) for f in flags],
                         [("pet_left_behind", "Dog still inside", "123 Maple St, Kelowna, BC")])
