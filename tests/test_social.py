# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
import json
import os
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openjarvis.jarvis_routing import personal, social, text_skills


class SocialTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"JARVIS_PERSONAL_DB": str(Path(temp) / "test.db")}))
        self.say = personal.handle

    def test_relevant_attributed_correctable_memory(self):
        self.say("/event Garden presentation Friday", "voice")
        self.say("/remember My bicycle is red", "terminal")
        hint = personal.guidance("How should I prepare for the presentation?")
        self.assertIn("Garden presentation", hint)
        self.assertIn("voice", hint)
        self.assertNotIn("bicycle",hint)
        self.assertNotIn("Garden",personal.guidance("Hi!"))
        self.say("/correct 1 Garden presentation Monday","lumadeck")
        record = json.loads(self.say("/export"))["records"][0]
        self.assertEqual(record["source"],"lumadeck")
        self.assertTrue(record["updated"])
        self.assertEqual(record["confidence"],"user-reported")
        self.say("/expire 1 0")
        self.assertNotIn("Monday",personal.guidance("Garden presentation"))
        self.say("/forget 2")
        self.assertEqual(json.loads(self.say("/export"))["records"],[])

    def test_scope_and_topic_controls(self):
        self.say("/remember Garden rosemary")
        self.say("/memory semantic off")
        self.assertNotIn("rosemary",personal.guidance("Garden herbs"))
        self.say("/project elsewhere")
        self.assertIn("Saved",self.say("/remember Garden violet"))
        self.say("/social avoid violet")
        self.assertNotIn("Garden violet",personal.guidance("Garden herbs"))
        self.assertNotIn("rosemary", personal.guidance("Garden herbs"))

    def test_social_guidance(self):
        for cue in social.CUES:
            self.assertIn("Possible expressed",personal.guidance("I feel "+cue))
        self.assertNotIn("Possible expressed",personal.guidance('He said "I am frustrated"'))
        self.assertIn("follow-up only",personal.guidance("Thanks, bye"))

    def test_learning_evidence(self):
        self.assertIn("Start", self.say("/answer 14"))
        self.say("Teach me Python")
        self.assertIn("Try again",self.say("/answer 20"))
        self.assertEqual(json.loads(self.say("/export"))["records"],[])
        self.assertIn("Correct",self.say("/answer 14"))
        self.assertIn("index",self.say("/learn python"))
        self.assertIn("demonstrated",self.say("/export"))

    def test_checkins(self):
        self.say("/task grow herbs")
        now=datetime(2026,12,8,12,tzinfo=timezone.utc)
        def poll(hour, day=8):
            with closing(personal.connect()) as db, db:
                return social.checkin(db,now.replace(hour=hour,day=day))
        self.assertFalse(poll(12))
        self.say("/checkins on")
        self.assertFalse(poll(23))
        self.say("/checkins topic learning")
        self.assertFalse(poll(12))
        self.say("/checkins topic projects")
        self.assertIn("Optional",poll(12))
        self.say("/task label mint")
        self.assertFalse(poll(12,9))
        self.say("/checkins dismiss")
        self.assertFalse(poll(13))
        self.assertTrue(poll(12,9))
        self.say("/checkins pause")
        self.assertFalse(poll(12,10))

    def test_skills_and_permissions(self):
        self.assertIn("Verified",self.say("Create a text skill tidy to trim then uppercase"))
        self.assertEqual(self.say("use my tidy skill on sage"),"SAGE")
        self.assertIn("Available operations",self.say("/create-text tidy run shell"))
        self.assertIn("v2",self.say("/create-text tidy lowercase"))
        spec=json.loads(self.say("/skills-local tidy"))
        self.assertEqual(spec["history"],[1,2])
        self.assertEqual(spec["permissions"],[])
        self.assertEqual(self.say("/use tidy $(WHOAMI)"),"$(whoami)")
        with self.assertRaises(ValueError):
            text_skills.run(["shell"],"ls")

    def test_failed_skill_does_not_publish(self):
        with patch.object(text_skills,"run",return_value="unexpected"):
            self.assertIn("failed",self.say("/create-text broken trim"))
        self.assertIn("Unknown",self.say("/skills-local broken"))

    def test_presentation_followup_only_after_event(self):
        self.say("/event 2026-12-08 presentation")
        self.say("/checkins on")
        self.say("/checkins topic presentations")
        with closing(personal.connect()) as db, db:
            self.assertFalse(social.checkin(db,datetime(2026,12,8,12,tzinfo=timezone.utc)))
            self.assertIn("presentation go",social.checkin(db,datetime(2026,12,9,12,tzinfo=timezone.utc)))
            self.assertFalse(social.checkin(db,datetime(2026,12,10,12,tzinfo=timezone.utc)))

    def test_request_creates_then_reuses_text_skill(self):
        self.assertEqual(self.say("trim then uppercase this text: Mint"),"MINT")
        self.assertEqual(self.say("trim then uppercase this text: Daisy"),"DAISY")
        self.assertEqual(json.loads(self.say("/skills-local auto-trim-uppercase"))["history"],[1])
