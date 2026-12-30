# Give Job

A single-user local job outreach workspace. Import listings, compare resumes,
review technical alignment notes, edit a saved template, and confirm individual
Gmail sends.

## Setup

Requires Python 3.11+. Node.js 18+ is only needed for frontend checks.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

On Windows, use `.venv\Scripts\Activate.ps1` and
`Copy-Item .env.example .env`, or run `./start.ps1`.
Open http://127.0.0.1:8000. Keep the server bound to loopback.

The first run creates `data/`. Set `GIVE_JOB_DATA` to keep the workspace
elsewhere. Environment files, resumes, databases, tokens, and generated artifacts
are ignored by Git. No personal profile, resume, recruiter list, or template is
included.

## Workflow

1. Set a profile, upload text-based PDF resumes, and save an email template.
2. Import CSV/XLSX or a public Google Sheet, or add a listing. Required columns
   are `Job URL` (also `LINKS`) and `Email`. Optional columns are `Company`,
   `Job Title`, and `Description`. The sample CSV contains fictional entries.
3. Imports queue description and company-site fetching in background workers.
   Opening the draft queues local model research and page-title cleanup.
4. Job details and Email draft are distinct tabs. The editor selects a template
   and matching resume. Alignment notes combine company-site evidence with the
   JD, distinguishing facts, requirements, and suggested alignment angles.
5. Fill the template and write company alignment in its email body. Literal
   project paragraphs and bullets stay intact.
6. Review the recipient, subject, attachment, and all claims before confirming
   send. An uncertain delivery locks the job; inspect Gmail Sent before retrying.

Successful URL responses are cached in SQLite across restarts. Failed downloads
are not cached. Successful sending invalidates the job's URL entries and company
notes; failed or uncertain sends retain them. Manual website entry appears when
discovery fails. Email-domain discovery uses the last two labels:
`mail.example.ai` becomes `example.ai`. Multipart suffixes such as `co.uk`
may need a manually corrected website.

## Templates

Simple `{{variable}}` placeholders are supported; filters and control blocks
are not. Profile fields include `name`, `intro`, `github`, `portfolio`,
`linkedin`, and `best_project`. Listing fields include `company`, `role`,
and `job_description`. `recipient_name` falls back to `Hiring team`.
`custom_1` through `custom_3` hold template-specific text.

Write achievements as literal paragraphs or bullets. `specific_product`,
`technical_detail`, and `alignment` render editing markers; the model
never writes that passage. Legacy `resume_highlights` and `matched_skills`
are used only when explicitly included in the template. Subjects are
`A potential addition to your AI Team.` or the SDE equivalent, based on role.

## Local research model

Install Ollama separately, download a model, and configure:

```dotenv
OLLAMA_MODEL=qwen3:4b-q4_K_M
RESEARCH_ENDPOINT=http://127.0.0.1:11434/api/chat
```

Or use an existing local OpenAI-compatible server:

```dotenv
RESEARCH_ENDPOINT=http://127.0.0.1:8080/v1/chat/completions
RESEARCH_MODEL=your-served-model-name
```

Only loopback endpoints are accepted. Research requests contain company and job
text, not Gmail credentials. The model supplies evidence notes and can clean
scraped titles; normal template filling is deterministic. Weights and inference
servers are not installed automatically. Adapters require a compatible runtime;
MLX adapters are not directly loadable as GGUF.

Optional legacy semantic-ranking tools use `requirements-local-ai.txt` and
`local_semantic.py` with an explicitly downloaded model cache. The current
template editor does not require these large dependencies.

## Gmail setup

Create your own Google Cloud project, enable Gmail API, configure the consent
screen, and create a Web application OAuth client. Register exactly
`http://127.0.0.1:8000/auth/google/callback` as its redirect URI.
Put the client ID and secret in `.env`, then connect Gmail in Settings.
Changing ports requires updating both the OAuth registration and
`GOOGLE_REDIRECT_URI`.

The application requests send permission only. Refresh tokens are stored in the
private data directory with owner-only Unix permissions. Disconnect deletes
local authorization. Protect the directory with OS account permissions.
Testing-mode authorization may need renewal.

## Development

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
node --test tests/test_frontend.cjs tests/test_editor_research.cjs tests/test_pages_auth.cjs
ruff check --select F main.py services.py research.py models.py local_semantic.py
ruff format --check main.py services.py research.py models.py local_semantic.py tests
git diff --check
```

Tests use temporary databases, synthetic applicants, and mocked model/delivery
requests. They do not send real mail or require model weights. API tests need
local socket support; restricted sandboxes may require permission.

`main.py` owns routes, persistence, and background coordination;
`services.py` owns extraction, matching, and templates; `research.py`
owns local inference transport and evidence prompts. `models.py` holds request
validation schemas; `static/` contains the UI.

The optional public demo under `docs/` uses fictional data and cannot send
Gmail or scrape sites. Set your own public OAuth client ID in
`docs/auth-config.js` and rebuild with `python build_pages_demo.py`.

## Before publishing

Inspect `git diff` and `git status --short --untracked-files=all`.
The repository does not select a license for you. Do not expose this single-user
app as a multi-user service without authentication and account isolation.
Removing a value from the working tree does not erase it from Git history.
