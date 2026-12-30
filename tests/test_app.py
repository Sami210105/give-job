import os, tempfile, unittest, base64
from unittest.mock import patch, Mock
from email import policy
from email.parser import BytesParser
from pathlib import Path

TEMP = tempfile.TemporaryDirectory()
os.environ["GIVE_JOB_DATA"] = TEMP.name
import main
import services
import pymupdf
from fastapi.testclient import TestClient


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        queued = patch("main.queue_research")
        queued.start()
        self.addCleanup(queued.stop)
        with main.db() as c:
            for table in ["jobs", "resumes", "profile", "templates", "url_cache"]:
                c.execute(f"DELETE FROM {table}")
        main.TOKEN.clear()
        self.client = TestClient(main.app, headers={"X-Give-Job": "local"})
        main.TOKEN_FILE.unlink(missing_ok=True)

    def setup_resume(self):
        self.client.put(
            "/api/profile",
            json={
                "name": "Test Candidate",
                "intro": "I am a computer engineering student.",
            },
        )
        doc = pymupdf.open()
        pg = doc.new_page()
        pg.insert_text(
            (60, 60),
            "Test Candidate\nBuilt Python RAG pipelines for research documents and LLM evaluation.\nWorked with FastAPI, SQL, and embeddings.",
        )
        raw = doc.tobytes()
        doc.close()
        r = self.client.post(
            "/api/resumes",
            data={"label": "AI/ML"},
            files={"file": ("test.pdf", raw, "application/pdf")},
        )
        self.assertEqual(r.status_code, 200, r.text)
        return self.client.get("/api/state").json()["resumes"][0]["id"]

    def add(self, url="https://example.com/job", email="recruiter@example.com"):
        result = self.client.post(
            "/api/jobs",
            json={
                "url": url,
                "email": email,
                "title": "AI Intern",
                "company": "Example",
                "description": "Build Python RAG workflows with LLM and SQL. Evaluate embeddings.",
            },
        )
        self.assertEqual(result.status_code, 200, result.text)
        return self.client.get("/api/state").json()["jobs"][0]["id"]

    def test_full_workflow_mock_send(self):
        rid = self.setup_resume()
        jid = self.add()
        match = self.client.get(f"/api/jobs/{jid}/match").json()
        self.assertEqual(match[0]["id"], rid)
        self.assertIn("rag", match[0]["matched"])
        d = self.client.post(f"/api/jobs/{jid}/draft", json={})
        self.assertEqual(d.status_code, 200, d.text)
        self.assertIn("Test Candidate", d.json()["body"])
        self.assertEqual(
            self.client.post(
                f"/api/jobs/{jid}/send", json={"confirmed": False}
            ).status_code,
            400,
        )
        main.TOKEN.update(access_token="mock-token", expires_at=9999999999)
        reply = Mock(status_code=200)
        reply.json.return_value = {"id": "mock-sent-id"}
        with patch("main.requests.post", return_value=reply) as send:
            r = self.client.post(f"/api/jobs/{jid}/send", json={"confirmed": True})
            self.assertEqual(r.status_code, 200, r.text)
            msg = BytesParser(policy=policy.default).parsebytes(
                base64.urlsafe_b64decode(send.call_args.kwargs["json"]["raw"])
            )
            self.assertEqual(msg["To"], "recruiter@example.com")
            self.assertEqual(next(msg.iter_attachments()).get_filename(), "test.pdf")
            self.assertEqual(
                self.client.post(
                    f"/api/jobs/{jid}/send", json={"confirmed": True}
                ).status_code,
                409,
            )
            self.assertEqual(send.call_count, 1)
        self.assertEqual(
            self.client.post(
                f"/api/jobs/{jid}/status", json={"status": "replied"}
            ).status_code,
            200,
        )

    def test_duplicate_import_and_export(self):
        raw = b"LINKS,EMAIL,Company\nhttps://example.com/a,hr@example.com,Demo\nhttps://example.com/a,hr@example.com,Demo\nhttps://example.com/b,,Demo\n"
        result = self.client.post(
            "/api/import/file", files={"file": ("jobs.csv", raw, "text/csv")}
        )
        self.assertEqual(
            result.json(),
            {
                "added": 1,
                "duplicates": 1,
                "fetched": 0,
                "fetch_failed": 0,
                "skipped": 1,
            },
        )
        job = self.client.get("/api/state").json()["jobs"][0]
        with patch(
            "main.svc.download",
            return_value='<script type="application/ld+json">{"@type":"JobPosting","title":"Intern","description":"Python work"}</script>',
        ):
            main.background_company_research(job["id"], fetch_description=True)
        self.assertIn(
            "Python", self.client.get("/api/state").json()["jobs"][0]["description"]
        )
        self.assertIn("hr@example.com", self.client.get("/api/export").text)

    def test_template_crud_and_draft(self):
        self.setup_resume()
        jid = self.add()
        self.assertEqual(
            self.client.put(
                "/api/profile",
                json={
                    "name": "Test Candidate",
                    "linkedin": "https://linkedin.com/in/test",
                    "best_project": "https://github.com/test/project",
                },
            ).status_code,
            200,
        )
        data = {
            "name": "Direct",
            "body": "Hello {{company}} team,\n{{intro}}\n{{resume_highlights}}\n{{linkedin}}\n{{best_project}}\n{{custom_1}}\n{{name}}",
            "custom_fields": {"custom_1": "Available in June"},
        }
        self.assertEqual(self.client.post("/api/templates", json=data).status_code, 200)
        self.assertEqual(self.client.get("/api/templates").json()[0]["name"], "Direct")
        edited = self.client.put(
            "/api/templates/Direct",
            json={**data, "name": "Referral", "body": "Hi {{name}}"},
        )
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(
            self.client.get("/api/templates").json()[0]["name"], "Referral"
        )
        self.assertEqual(
            self.client.put("/api/templates/Referral", json=data).status_code, 200
        )
        draft = self.client.post(
            f"/api/jobs/{jid}/draft", json={"template_name": "Direct", "use_ai": True}
        )
        self.assertEqual(draft.status_code, 200, draft.text)
        for part in (
            "Example team",
            "linkedin.com/in/test",
            "github.com/test/project",
            "Available in June",
            "Test Candidate",
        ):
            self.assertIn(part, draft.json()["body"])
        self.assertNotIn("{{", draft.json()["body"])
        self.assertEqual(
            self.client.post(
                "/api/templates", json={"name": "Bad", "body": "{{unknown}}"}
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/templates",
                json={"name": "Bad", "body": "{% if name %}hello{% endif %}"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                f"/api/jobs/{jid}/draft", json={"template_name": "missing"}
            ).status_code,
            404,
        )
        self.assertEqual(self.client.delete("/api/templates/Direct").status_code, 200)

    def test_import_fetch_failure_keeps_job(self):
        raw = b"Job URL,Email\nhttps://example.com/blocked,hr@example.com\n"
        response = self.client.post(
            "/api/import/file", files={"file": ("jobs.csv", raw, "text/csv")}
        )
        self.assertEqual(response.json()["added"], 1)
        job = self.client.get("/api/state").json()["jobs"][0]
        with patch("main.svc.download", side_effect=ValueError("Blocked")):
            main.background_company_research(job["id"], fetch_description=True)
        job = self.client.get("/api/state").json()["jobs"][0]
        self.assertEqual(job["status"], "new")
        self.assertIn("Blocked", job["error"])

    def test_invalid_cross_origin_and_description(self):
        r = TestClient(main.app).post("/api/jobs", json={})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/jobs",
                json={"url": "javascript:alert(1)", "email": "hr@example.com"},
            ).status_code,
            400,
        )
        with self.assertRaises(ValueError):
            services.public_url("http://127.0.0.1:8000/")
        self.assertEqual(
            services.sheet_csv_url(
                "https://docs.google.com/spreadsheets/d/abc/edit#gid=5"
            ),
            "https://docs.google.com/spreadsheets/d/abc/export?format=csv&gid=5",
        )

    def test_structured_job_extraction(self):
        html = '<script type="application/ld+json">{"@type":"JobPosting","title":"ML Intern","hiringOrganization":{"name":"Example"},"description":"<p>Python and ML work.</p>"}</script>'
        r = services.extract_job(html)
        self.assertEqual(r["title"], "ML Intern")
        self.assertEqual(r["company"], "Example")
        self.assertIn("Python", r["description"])

    def test_uncertain_send_locks_job(self):
        self.setup_resume()
        jid = self.add()
        self.client.post(f"/api/jobs/{jid}/draft", json={})
        main.TOKEN.update(access_token="mock", expires_at=9999999999)
        with patch("main.requests.post", side_effect=TimeoutError):
            self.assertEqual(
                self.client.post(
                    f"/api/jobs/{jid}/send", json={"confirmed": True}
                ).status_code,
                502,
            )
        self.assertEqual(
            self.client.get("/api/state").json()["jobs"][0]["status"], "uncertain"
        )
        self.assertEqual(
            self.client.post(
                f"/api/jobs/{jid}/send", json={"confirmed": True}
            ).status_code,
            409,
        )


if __name__ == "__main__":
    unittest.main()
