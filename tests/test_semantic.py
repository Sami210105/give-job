"""Offline unit tests for semantic mode, no model weights needed."""

import os, tempfile, unittest
from unittest.mock import patch
from fastapi import HTTPException

TEMP = tempfile.TemporaryDirectory()
os.environ.setdefault("GIVE_JOB_DATA", TEMP.name)
import main


class SemanticTests(unittest.TestCase):
    def test_selects_only_source_evidence(self):
        job = {
            "title": "Developer",
            "company": "Example",
            "description": "Build web interfaces.",
        }
        a = "Created responsive browser interfaces using React and CSS layouts."
        b = "Built a Python automation pipeline for processing research documents."
        resume = {"text": a + "\n" + b}
        with (
            patch.dict(os.environ, {"AI_PROVIDER": "semantic"}),
            patch("main.local_semantic.dependencies_available", return_value=True),
            patch("main.local_semantic.rank_evidence", return_value=[a, b]) as rank,
        ):
            result = main.ai_draft(job, resume, {"name": "Demo Candidate"})
            self.assertEqual(main.ai_settings()["ai_provider"], "semantic")
            self.assertIn(a, result["body"])
            self.assertIn(b, result["body"])
            self.assertIn("My resume is attached.", result["body"])
            self.assertTrue(result["body"].endswith("Demo Candidate"))
            self.assertEqual(set(rank.call_args.args[1]), {a, b})

    def test_missing_cache_is_actionable(self):
        with (
            patch.dict(os.environ, {"AI_PROVIDER": "semantic"}),
            patch("main.local_semantic.dependencies_available", return_value=True),
            patch("main.local_semantic.rank_evidence", side_effect=OSError("no cache")),
        ):
            with self.assertRaises(HTTPException) as error:
                main.ai_draft(
                    {"description": "job"}, {"text": "resume"}, {"name": "Demo"}
                )
            self.assertEqual(error.exception.status_code, 502)
            self.assertIn("built-in template", error.exception.detail)


if __name__ == "__main__":
    unittest.main()
