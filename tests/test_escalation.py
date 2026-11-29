import unittest

from app.jobs import escalation_steps


def steps(minutes, status="NO_REPLY", sent=0):
    return escalation_steps(minutes, status, sent, remind_after=10, alert_after=20)


class EscalationTests(unittest.TestCase):
    def test_nothing_before_ten_minutes(self):
        self.assertEqual(steps(9.9), [])

    def test_reminder_at_ten(self):
        self.assertEqual(steps(10), ["remind"])

    def test_reminder_only_once(self):
        self.assertEqual(steps(15, sent=1), [])

    def test_captain_alert_at_twenty(self):
        self.assertEqual(steps(20, sent=1), ["alert"])

    def test_alert_only_once(self):
        self.assertEqual(steps(45, sent=2), [])

    def test_worker_was_down_does_both(self):
        self.assertEqual(steps(30, sent=0), ["remind", "alert"])

    def test_replied_households_never_escalate(self):
        for status in ("SAFE", "HELP", "AWAY"):
            with self.subTest(status=status):
                self.assertEqual(steps(30, status=status), [])

    def test_unclear_gets_no_reminder_but_captain_is_told(self):
        # They already got a "didn't understand" text, so skip the reminder.
        self.assertEqual(steps(10, status="UNCLEAR"), [])
        self.assertEqual(steps(20, status="UNCLEAR"), ["alert"])


if __name__ == "__main__":
    unittest.main()
