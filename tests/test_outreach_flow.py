"""Regression checks for manual company alignment and asynchronous research."""

import os, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch

scratch = tempfile.TemporaryDirectory()
os.environ["GIVE_JOB_DATA"] = scratch.name
import main
import services


class OutreachFlow(unittest.TestCase):
    def test_research_endpoint_cannot_send_to_remote_host(self):
        with (
            patch.dict(
                os.environ,
                {"RESEARCH_ENDPOINT": "https://example.com/v1/chat/completions"},
            ),
            patch("research.requests.Session") as session,
        ):
            with self.assertRaises(ValueError):
                main.local_research_json("Prompt", {"company": "Example"})
        session.assert_not_called()

    def test_alignment_research_uses_site_and_role_needs(self):
        with patch(
            "research.local_research_json",
            return_value={
                "points": [
                    "Company site: Builds document search.",
                    "JD: Own retrieval evaluation.",
                    "Alignment angle: Mention a retrieval evaluation project.",
                ]
            },
        ) as model:
            result = main.company_summary(
                "Builds document search.",
                "Example",
                "Own retrieval evaluation.",
                "AI Intern",
            )
        prompt, data = model.call_args.args
        self.assertEqual(data["job_description"], "Own retrieval evaluation.")
        self.assertEqual(data["company_site"], "Builds document search.")
        self.assertIn("never company implementations", prompt)
        self.assertIn("retrieval evaluation", result)

    def test_role_subject(self):
        for role, team in [
            ("AI Intern | Careers at Outmarket", "AI"),
            ("Machine Learning Engineer", "AI"),
            ("Software Engineering Intern", "SDE"),
            ("Backend Engineer", "SDE"),
        ]:
            self.assertEqual(
                services.attention_subject({"title": role}, {}, {}),
                f"A potential addition to your {team} Team.",
            )

    def test_url_cache_survives_reads_and_is_invalidated_on_successful_send(self):
        url = "https://cache.example/job"
        company_url = "https://cache.example"
        with main.db() as c:
            c.execute("DELETE FROM url_cache")
        with patch("main.svc.download", return_value="cached html") as download:
            self.assertEqual(main.cached_download(url), "cached html")
            self.assertEqual(main.cached_download(url), "cached html")
            download.assert_called_once_with(url)
            main.cached_download(company_url)
        attachment = Path(scratch.name) / "attachment.pdf"
        attachment.write_bytes(b"pdf")
        with main.db() as c:
            c.execute("DELETE FROM jobs")
            c.execute("DELETE FROM resumes")
            rid = c.execute(
                "INSERT INTO resumes(label,filename,path,text) VALUES(?,?,?,?)",
                ("Test", "test.pdf", str(attachment), "Python"),
            ).lastrowid
            jid = c.execute(
                "INSERT INTO jobs(url,email,title,company_url,status,resume_id,subject,body,company_context,company_summary) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    url,
                    "unique@cache.example",
                    "AI Intern",
                    company_url,
                    "draft",
                    rid,
                    "Subject",
                    "Complete message",
                    "context",
                    '["point"]',
                ),
            ).lastrowid
        response = Mock(status_code=200)
        response.json.return_value = {"id": "sent-test"}
        with (
            patch("main.access_token", return_value="test"),
            patch("main.requests.post", return_value=response),
        ):
            main.send(jid, main.ConfirmSend(confirmed=True))
        with main.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM url_cache").fetchone()[0], 0
            )
            self.assertEqual(
                c.execute(
                    "SELECT company_context,company_summary FROM jobs WHERE id=?",
                    (jid,),
                ).fetchone()[:],
                ("", ""),
            )

    def test_drafts_never_call_model_or_fill_company_alignment(self):
        for company, title, email in [
            ("GoStudio.ai", "Product Engineering Intern", "hiring@email.gostudio.ai"),
            (
                "Outmarket",
                "AI Intern | Careers at Outmarket",
                "recruiting@outmarket.ai",
            ),
            ("Soket AI", "Backend Engineer", "careers@soket.ai"),
        ]:
            with self.subTest(company=company), main.db() as c:
                c.execute("DELETE FROM jobs")
                c.execute("DELETE FROM resumes")
                c.execute(
                    "INSERT INTO resumes(label,filename,path,text) VALUES('Resume','resume.pdf','unused','Built production Python pipelines.')"
                )
                c.execute(
                    "INSERT INTO jobs(url,email,title,company,description) VALUES(?,?,?,?,?)",
                    (
                        "https://example.com/job",
                        email,
                        title,
                        company,
                        "Build Python software.",
                    ),
                )
                jid = c.execute("SELECT id FROM jobs").fetchone()[0]
            main.update_profile(main.Profile(name="Sample Candidate"))
            body = "Hi {{recipient_name}},\n{{company}} {{role}}\n{{specific_product}} {{technical_detail}} {{alignment}}\n- At Example Labs, I shipped the pipeline.\n- I am building an investigation tool."
            main.save_template(main.TemplateInput(name="Manual referral", body=body))
            with patch(
                "main.requests.post", side_effect=AssertionError("Draft called model")
            ):
                draft = main.generate(
                    jid, main.DraftInput(template_name="Manual referral")
                )
            self.assertIn("[company initiative]", draft["body"])
            self.assertIn("[write your alignment here]", draft["body"])
            self.assertIn("- At Example Labs, I shipped the pipeline.", draft["body"])
            self.assertIn("- I am building an investigation tool.", draft["body"])
            self.assertIn(company, draft["body"])

    def test_email_subdomain_is_root_company_domain(self):
        self.assertEqual(
            services.company_url_from_email("hr@email.gostudio.ai"),
            "https://gostudio.ai",
        )
        self.assertEqual(services.company_url_from_email("hr@gmail.com"), "")

    def test_research_request_returns_before_worker_finishes(self):
        with main.db() as c:
            c.execute(
                "INSERT OR IGNORE INTO jobs(url,email,title,company,description) VALUES('https://example.com/other','hr@example.com','Intern','Example','Python')"
            )
            jid = c.execute(
                "SELECT id FROM jobs WHERE email='hr@example.com'"
            ).fetchone()[0]
        with patch("main.company_research_pool.submit") as submit:
            result = main.refresh_company_research(jid)
        self.assertTrue(result["queued"])
        submit.assert_called_once()
        with main.research_lock:
            main.research_pending.discard(jid)


if __name__ == "__main__":
    unittest.main()
