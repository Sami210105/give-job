"""Real model integration smoke test, synthetic resume only; no network or Gmail."""

import os, sys, tempfile, json, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as tmp:
    os.environ["GIVE_JOB_DATA"] = tmp
    os.environ["AI_PROVIDER"] = "semantic"
    import main
    import pymupdf

    main.update_profile(
        main.Profile(
            name="Demo Candidate", intro="Final-year computer engineering student."
        )
    )
    lines = [
        "Created a React dashboard with responsive navigation and client-side state.",
        "Implemented document retrieval and semantic search over scientific papers using Python.",
        "Developed a data pipeline that stores document embeddings and retrieves relevant passages.",
        "Created interactive components with JavaScript, HTML and CSS across screen sizes.",
    ]
    doc = pymupdf.open()
    page = doc.new_page(width=800, height=500)
    page.insert_text((40, 40), "\n".join(lines))
    raw = doc.tobytes()
    doc.close()
    path = Path(tmp) / "demo.pdf"
    path.write_bytes(raw)
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        extracted = "\n".join(page.get_text() for page in pdf)
    with main.db() as db:
        db.execute(
            "INSERT INTO resumes(label,filename,path,text) VALUES(?,?,?,?)",
            ("Demo", "demo.pdf", str(path), extracted),
        )
    for title, desc, expected in [
        (
            "AI Engineer Intern",
            "Build retrieval-augmented generation and semantic document search pipelines.",
            [lines[1], lines[2]],
        ),
        (
            "Frontend Engineer Intern",
            "Build interactive responsive browser interfaces and navigation.",
            [lines[0], lines[3]],
        ),
    ]:
        main.add_job(
            main.JobInput(
                url="https://example.com/" + title.split()[0],
                email="hr@example.com",
                title=title,
                company="Example",
                description=desc,
            )
        )
        jid = main.state()["jobs"][0]["id"]
        t = time.perf_counter()
        draft = main.generate(jid, main.DraftInput(use_ai=True))
        elapsed = time.perf_counter() - t
        assert all(line in draft["body"] for line in expected), draft
        assert "My resume is attached." in draft["body"] and draft["body"].endswith(
            "Demo Candidate"
        )
        assert main.state()["jobs"][0]["status"] == "draft"
        assert all(
            line[2:] in extracted
            for line in draft["body"].splitlines()
            if line.startswith("- ")
        )
        print(
            json.dumps(
                {
                    "role": title,
                    "seconds": round(elapsed, 3),
                    "status": "passed",
                    "subject": draft["subject"],
                    "body": draft["body"],
                }
            ),
            flush=True,
        )
