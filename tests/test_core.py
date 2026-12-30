"""Offline business-logic tests, without binding a network socket."""

import base64, os, tempfile, unittest
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from email import policy
from email.parser import BytesParser
from unittest.mock import Mock, patch

TEMP = tempfile.TemporaryDirectory()
os.environ["GIVE_JOB_DATA"] = TEMP.name
import main
import services
from fastapi import HTTPException
import pymupdf


class CoreTests(unittest.TestCase):
    def setUp(self):
        queued = patch("main.queue_research")
        queued.start()
        self.addCleanup(queued.stop)
        with main.db() as c:
            for table in ["jobs", "profile", "resumes", "templates", "url_cache"]:
                c.execute(f"DELETE FROM {table}")
        main.TOKEN.clear()
        main.TOKEN_FILE.unlink(missing_ok=True)

    def seed(self):
        main.update_profile(
            main.Profile(name="Test Candidate", intro="Computer engineering student.")
        )
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text(
            (50, 50),
            "Built Python RAG pipelines for research documents using LLM evaluation.\nWorked with SQL and FastAPI.",
        )
        raw = doc.tobytes()
        doc.close()
        path = Path(TEMP.name) / "fake.pdf"
        path.write_bytes(raw)
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            parsed = "\n".join(p.get_text() for p in pdf)
        with main.db() as c:
            c.execute(
                "INSERT INTO resumes(label,filename,path,text) VALUES(?,?,?,?)",
                ("AI/ML", "fake.pdf", str(path), parsed),
            )
        main.add_job(
            main.JobInput(
                url="https://example.com/job",
                email="hr@example.com",
                title="AI Intern",
                company="Example",
                description="Build Python RAG workflows with LLM and SQL.",
            )
        )
        return main.state()["jobs"][0]["id"]

    def test_matching_drafting_and_confirmed_send(self):
        jid = self.seed()
        matches = main.matching(jid)
        self.assertIn("rag", matches[0]["matched"])
        self.assertIsInstance(matches[0]["improvement_points"], list)
        d = main.generate(jid, main.DraftInput())
        self.assertIn("Test Candidate", d["body"])
        self.assertIn("Python", d["body"])
        self.assertEqual(main.state()["jobs"][0]["status"], "draft")
        with self.assertRaises(HTTPException):
            main.send(jid, main.ConfirmSend(confirmed=False))
        main.TOKEN.update(access_token="mock", expires_at=9999999999)
        result = Mock(status_code=200)
        result.json.return_value = {"id": "mock-id"}
        with patch("main.requests.post", return_value=result) as mock:
            self.assertEqual(
                main.send(jid, main.ConfirmSend(confirmed=True)), {"id": "mock-id"}
            )
            msg = BytesParser(policy=policy.default).parsebytes(
                base64.urlsafe_b64decode(mock.call_args.kwargs["json"]["raw"])
            )
            self.assertEqual(msg["To"], "hr@example.com")
            self.assertEqual(next(msg.iter_attachments()).get_filename(), "fake.pdf")
            with self.assertRaises(HTTPException):
                main.send(jid, main.ConfirmSend(confirmed=True))
            self.assertEqual(mock.call_count, 1)
        main.set_status(jid, main.StatusInput(status="replied"))
        self.assertEqual(main.state()["jobs"][0]["status"], "replied")

    def test_csv_import_and_duplicate(self):
        rows, skipped = services.parse_rows(
            services.csv_rows(
                "LINKS,EMAIL\nhttps://example.com/a,hr@example.com\nhttps://example.com/a,hr@example.com\nhttps://example.com/b,\n"
            )
        )
        self.assertEqual(skipped, 1)
        self.assertEqual(
            main.save_jobs(rows),
            {"added": 1, "duplicates": 1, "fetched": 0, "fetch_failed": 0},
        )

    def test_template_crud_and_literal_draft(self):
        jid = self.seed()
        main.save_template(
            main.TemplateInput(
                name="Short",
                body="Hi {{name}} at {{company}}.\n- Literal project achievement.",
            )
        )
        draft = main.generate(jid, main.DraftInput(template_name="Short"))
        self.assertIn("- Literal project achievement.", draft["body"])
        main.update_template(
            "Short", main.TemplateInput(name="Renamed", body="Hi {{name}}")
        )
        self.assertEqual(main.get_templates()[0]["name"], "Renamed")
        main.save_template(main.TemplateInput(name="Taken", body="Existing"))
        with self.assertRaises(HTTPException):
            main.update_template(
                "Renamed", main.TemplateInput(name="Taken", body="Overwrite")
            )
        main.delete_template("Renamed")
        with self.assertRaises(HTTPException):
            main.generate(jid, main.DraftInput(template_name="Renamed"))

    def test_company_site_fetch_is_cached(self):
        jid = self.seed()
        with main.db() as c:
            c.execute(
                "UPDATE jobs SET company_url='https://example.com/about' WHERE id=?",
                (jid,),
            )
        html = '<script type="application/ld+json">{"@type":"JobPosting","title":"Intern","description":"Python work"}</script>'
        with patch(
            "main.svc.download",
            side_effect=[html, "<main>Example builds retrieval systems.</main>"],
        ) as download:
            main.fetch_job(jid)
            main.fetch_job(jid)
        self.assertEqual(download.call_count, 2)
        self.assertIn("retrieval", main.state()["jobs"][0]["company_context"])

    def test_obsolete_autofill_overrides_are_rejected(self):
        jid = self.seed()
        with self.assertRaises(HTTPException):
            main.generate(
                jid,
                main.DraftInput(template_fields={"technical_detail": "Invented work"}),
            )

    def test_company_alignment_stays_unfilled(self):
        jid = self.seed()
        main.save_template(
            main.TemplateInput(
                name="Referral",
                body="{{specific_product}} {{technical_detail}} {{alignment}}",
            )
        )
        with patch(
            "main.requests.post", side_effect=AssertionError("Unexpected model request")
        ):
            draft = main.generate(jid, main.DraftInput(template_name="Referral"))
        self.assertIn("[company initiative]", draft["body"])
        self.assertIn("[technical detail]", draft["body"])
        self.assertIn("[write your alignment here]", draft["body"])

    def test_failed_background_fetch_keeps_job(self):
        jid = self.seed()
        with main.db() as c:
            c.execute("UPDATE jobs SET description='' WHERE id=?", (jid,))
        with patch("main.svc.download", side_effect=ValueError("Blocked")):
            main.background_company_research(jid, fetch_description=True)
        job = main.state()["jobs"][0]
        self.assertEqual(job["status"], "ready")
        self.assertIn("Blocked", job["error"])

    def test_background_title_cleanup(self):
        jid = self.seed()
        with main.db() as c:
            c.execute(
                "UPDATE jobs SET title='AI Intern | Careers',company_context='Company evidence',company_summary='[]' WHERE id=?",
                (jid,),
            )
        with patch("main.local_research_json", return_value={"title": "AI Intern"}):
            main.background_company_research(jid, summarize=True)
        self.assertEqual(main.state()["jobs"][0]["title"], "AI Intern")

    def test_template_preserves_literal_bullets(self):
        jid = self.seed()
        text = "Hi {{name}}\n- Shipped a production pipeline.\n- Built an investigation engine."
        main.save_template(main.TemplateInput(name="Literal", body=text))
        draft = main.generate(jid, main.DraftInput(template_name="Literal"))
        self.assertIn("- Shipped a production pipeline.", draft["body"])
        self.assertIn("- Built an investigation engine.", draft["body"])

    def test_template_subject_depends_on_role(self):
        jid = self.seed()
        main.save_template(main.TemplateInput(name="Short", body="Hi {{name}}"))
        self.assertEqual(
            main.generate(jid, main.DraftInput(template_name="Short"))["subject"],
            "A potential addition to your AI Team.",
        )

    def test_structured_extract(self):
        doc = '<script type="application/ld+json">{"@type":"JobPosting","title":"AI Intern","hiringOrganization":{"name":"Example","url":"https://example.com"},"description":"<p>Python and ML.</p>"}</script>'
        result = services.extract_job(doc)
        self.assertEqual(result["title"], "AI Intern")
        self.assertEqual(result["company"], "Example")
        self.assertIn("Python", result["description"])
        self.assertEqual(result["company_url"], "https://example.com")
        self.assertEqual(
            services.company_url_from_email("recruiter@company.ai"),
            "https://company.ai",
        )
        self.assertEqual(services.company_url_from_email("person@gmail.com"), "")

    def test_uncertain_outcome(self):
        jid = self.seed()
        main.generate(jid, main.DraftInput())
        main.TOKEN.update(access_token="mock", expires_at=9999999999)
        with patch("main.requests.post", side_effect=TimeoutError):
            with self.assertRaises(HTTPException):
                main.send(jid, main.ConfirmSend(confirmed=True))
        self.assertEqual(main.state()["jobs"][0]["status"], "uncertain")
        with self.assertRaises(HTTPException):
            main.send(jid, main.ConfirmSend(confirmed=True))

    def test_sheet_link(self):
        self.assertEqual(
            services.sheet_csv_url(
                "https://docs.google.com/spreadsheets/d/abc/edit#gid=5"
            ),
            "https://docs.google.com/spreadsheets/d/abc/export?format=csv&gid=5",
        )

    def test_concurrent_gmail_connect_attempts_keep_pending_states(self):
        main.STATES.clear()
        with patch.dict(
            os.environ, {"GOOGLE_CLIENT_ID": "test", "GOOGLE_CLIENT_SECRET": "test"}
        ):
            first = main.connect()
            main.connect()
            self.assertEqual(len(main.STATES), 2)
            query = parse_qs(urlparse(first.headers["location"]).query)
            self.assertEqual(query["access_type"], ["offline"])
            state = query["state"][0]
            reply = Mock()
            reply.json.return_value = {
                "access_token": "test",
                "refresh_token": "refresh-test",
                "scope": main.SCOPE,
                "expires_in": 3600,
            }
            with patch("main.requests.post", return_value=reply):
                main.callback(state=state, code="test-code")
        self.assertEqual(main.TOKEN["access_token"], "test")
        self.assertTrue(main.TOKEN_FILE.exists())
        main.TOKEN.clear()
        main.STATES.clear()

    def test_persisted_gmail_token_refresh_and_disconnect(self):
        with patch.dict(
            os.environ, {"GOOGLE_CLIENT_ID": "test", "GOOGLE_CLIENT_SECRET": "secret"}
        ):
            main.save_token("refresh-test")
            self.assertEqual(main.TOKEN_FILE.stat().st_mode & 0o777, 0o600)
            main.TOKEN.update(main.load_token())
            self.assertTrue(main.state()["gmail_connected"])
            self.assertNotIn("refresh-test", str(main.state()))
            reply = Mock(status_code=200)
            reply.json.return_value = {
                "access_token": "fresh",
                "expires_in": 3600,
                "scope": main.SCOPE,
            }
            with patch("main.requests.post", return_value=reply) as request:
                self.assertEqual(main.access_token(), "fresh")
                self.assertEqual(
                    request.call_args.kwargs["data"]["grant_type"], "refresh_token"
                )
            main.disconnect()
            self.assertFalse(main.TOKEN_FILE.exists())
            self.assertFalse(main.state()["gmail_connected"])

    def test_revoked_gmail_token_clears_persisted_credentials(self):
        with patch.dict(
            os.environ, {"GOOGLE_CLIENT_ID": "test", "GOOGLE_CLIENT_SECRET": "secret"}
        ):
            main.save_token("revoked")
            main.TOKEN.update(main.load_token())
            reply = Mock(status_code=400)
            reply.json.return_value = {"error": "invalid_grant"}
            with patch("main.requests.post", return_value=reply):
                with self.assertRaises(HTTPException) as error:
                    main.access_token()
            self.assertEqual(error.exception.status_code, 401)
            self.assertFalse(main.TOKEN_FILE.exists())


if __name__ == "__main__":
    unittest.main()
