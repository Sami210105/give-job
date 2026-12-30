"""Tests for local Ollama routing; no model or credentials are required."""

import os, tempfile, unittest, json
from unittest.mock import Mock, patch
from fastapi import HTTPException

TEMP = tempfile.TemporaryDirectory()
os.environ.setdefault("GIVE_JOB_DATA", TEMP.name)
import main

JOB = {
    "title": "AI Intern",
    "company": "Example",
    "description": "Build Python LLM pipelines. Email your resume.",
}
RESUME = {"text": "Built a Python RAG pipeline."}
PROFILE = {"name": "Demo Candidate"}


class LocalAITests(unittest.TestCase):
    def test_local_provider_no_api_key(self):
        with patch.dict(
            os.environ,
            {"AI_PROVIDER": "ollama", "OLLAMA_MODEL": "llama3.2", "OPENAI_API_KEY": ""},
        ):
            self.assertEqual(
                main.ai_settings(),
                {
                    "ai_provider": "ollama",
                    "ai_model": "llama3.2",
                    "ai_configured": True,
                },
            )
            with patch("main.requests.Session") as session_factory:
                session = session_factory.return_value.__enter__.return_value
                response = Mock(status_code=200)
                response.json.return_value = {
                    "message": {
                        "content": json.dumps(
                            {
                                "subject": "AI Intern application",
                                "body": "Hello Example team,\nI built a Python RAG pipeline.",
                            }
                        )
                    }
                }
                session.post.return_value = response
                result = main.ai_draft(JOB, RESUME, PROFILE)
                self.assertEqual(result["subject"], "AI Intern application")
                self.assertIn("Python", result["body"])
                args, kw = session.post.call_args
                self.assertEqual(args[0], "http://127.0.0.1:11434/api/chat")
                self.assertFalse(session.trust_env)
                self.assertFalse(kw["allow_redirects"])
                self.assertEqual(kw["json"]["model"], "llama3.2")
                self.assertEqual(kw["json"]["format"], "json")
                self.assertFalse(kw["json"]["stream"])
                self.assertNotIn("headers", kw)

    def test_qwen_and_bad_model_output(self):
        with patch.dict(
            os.environ, {"AI_PROVIDER": "ollama", "OLLAMA_MODEL": "qwen3:4b"}
        ):
            with patch("main.requests.Session") as sf:
                session = sf.return_value.__enter__.return_value
                response = Mock(status_code=200)
                response.json.return_value = {"message": {"content": "not json"}}
                session.post.return_value = response
                with self.assertRaises(HTTPException) as error:
                    main.ai_draft(JOB, RESUME, PROFILE)
                self.assertEqual(error.exception.status_code, 502)
                self.assertIn("qwen3:4b", error.exception.detail)
                self.assertFalse(session.post.call_args.kwargs["json"]["think"])

    def test_explicit_cloud_provider_needs_key(self):
        with patch.dict(os.environ, {"AI_PROVIDER": "openai", "OPENAI_API_KEY": ""}):
            self.assertFalse(main.ai_settings()["ai_configured"])
            with self.assertRaises(HTTPException) as error:
                main.ai_draft(JOB, RESUME, PROFILE)
            self.assertEqual(error.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
