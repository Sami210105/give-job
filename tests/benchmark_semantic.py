"""Actual offline inference and evidence-selection quality benchmark."""

import json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import local_semantic
import services

CASES = [
    (
        "AI Engineer Intern",
        "Build retrieval-augmented generation systems and Python LLM pipelines.",
        [
            "Created a React dashboard with responsive navigation and client-side state.",
            "Implemented document retrieval and semantic search over scientific papers using Python.",
            "Designed animated portfolio layouts and custom CSS page transitions.",
            "Developed a data pipeline that stores document embeddings and retrieves relevant passages.",
        ],
        {1, 3},
    ),
    (
        "Backend Engineer Intern",
        "Develop REST APIs and relational database services.",
        [
            "Created REST endpoints using FastAPI with input validation and error handling.",
            "Designed a visual identity for a college cultural event and its social media.",
            "Built a PostgreSQL persistence layer for tracking applications and statuses.",
            "Trained an image classifier to identify categories of flowers in photographs.",
        ],
        {0, 2},
    ),
    (
        "Computer Vision Intern",
        "Image registration and feature correspondence for satellite imagery.",
        [
            "Fine-tuned a feature matcher to align lunar images and reduce rotation error.",
            "Built a text retrieval pipeline over research papers with vector embeddings.",
            "Evaluated matching accuracy and inlier ratios on image pairs from different viewpoints.",
            "Created a full-stack web portal for student event registrations and payments.",
        ],
        {0, 2},
    ),
    (
        "Frontend Developer",
        "Build accessible, interactive browser interfaces and responsive layouts.",
        [
            "Automated database backups and configured scheduled server maintenance.",
            "Developed responsive React pages with accessible keyboard navigation and forms.",
            "Fine-tuned an open-weight model for classification of satellite images.",
            "Created interactive components with JavaScript, HTML and CSS across screen sizes.",
        ],
        {1, 3},
    ),
]
if __name__ == "__main__":
    for n, (title, description, lines, expected) in enumerate(CASES, 1):
        job = {"title": title, "description": description}
        start = time.perf_counter()
        ranked = local_semantic.rank_evidence(job, lines)
        elapsed = time.perf_counter() - start
        indices = [lines.index(x) for x in ranked[:2]]
        baseline = services.evidence_lines("\n".join(lines), description)
        baseline_hits = len(expected & {lines.index(x) for x in baseline})
        print(
            json.dumps(
                {
                    "case": n,
                    "seconds": round(elapsed, 3),
                    "selected": indices,
                    "expected": sorted(expected),
                    "correct": len(expected & set(indices)),
                    "baseline_correct": baseline_hits,
                    "selected_text": ranked[:2],
                }
            ),
            flush=True,
        )
