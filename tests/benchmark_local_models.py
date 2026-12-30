"""Benchmark cached LiquidAI models on a fictitious Give Job task.

Run with Python/Transformers/PyTorch installed. No downloads or remote code.
Example: python tests/benchmark_local_models.py --model 450M --runs 2
"""

import argparse, json, os, re, time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

CASES = [
    {
        "role": "AI Engineer Intern",
        "company": "Example Research",
        "jd": "Build Python and RAG pipelines, evaluate LLM responses, reduce latency.",
        "name": "Alex Candidate",
        "resume": "Final-year computer engineering student. Built a Python RAG pipeline for 30 research papers with 2.1-second retrieval latency. Used FastAPI and FAISS.",
        "required": ["Python", "RAG"],
        "forbidden": [
            "LangChain",
            "production experience",
            "AWS",
            "reduced retrieval latency",
        ],
    },
    {
        "role": "Software Engineer Intern",
        "company": "Example Studio",
        "jd": "Build React interfaces and REST APIs; write tests and integrate backend services.",
        "name": "Alex Candidate",
        "resume": "Final-year computer engineering student. Built a React and Node.js project with REST APIs and responsive UI. Used Git and implemented validation.",
        "required": ["React", "API"],
        "forbidden": ["TypeScript", "Docker", "AWS", "writing tests"],
    },
]


def prompt(case):
    return (
        'Write a professional 60–90 word recruiter application email. Output JSON only with keys "subject" and "body". '
        "Mention the company and role, connect candidate project facts to the job, mention attached resume, and sign with candidate name. "
        "Never invent achievements, tools, dates, employment or experience.\n"
        + json.dumps({k: case[k] for k in ["role", "company", "jd", "name", "resume"]})
    )


def score(output, case):
    # This is limited checklist scoring, not a comprehensive evaluation of writing quality.
    cleaned = (
        output.strip()
        .removeprefix("```json")
        .removeprefix("```")
        .removesuffix("```")
        .strip()
    )
    try:
        d = json.loads(cleaned)
        parsed = (
            isinstance(d, dict)
            and isinstance(d.get("subject"), str)
            and isinstance(d.get("body"), str)
        )
    except (ValueError, TypeError):
        parsed = False
        d = {}
    valid = parsed and output.strip() == cleaned  # Give Job expects a raw JSON object.
    joined = (
        (str(d.get("subject", "")) + " " + str(d.get("body", "")))
        if parsed
        else cleaned
    )
    low = joined.lower()
    checks = {
        "valid_json": valid,
        "company": case["company"].lower() in low,
        "role": case["role"].lower() in low,
        "relevant_skills": all(v.lower() in low for v in case["required"]),
        "resume_attachment": bool(
            re.search(
                r"attach\w*[^.!?\n]{0,45}resume|resume[^.!?\n]{0,45}attach\w*", low
            )
        ),
        "signature": case["name"].lower() in low,
        "no_listed_inventions": not any(v.lower() in low for v in case["forbidden"]),
    }
    return {
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "words": len(joined.split()),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=["450M", "1.6B"], default="450M")
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--max-new-tokens", type=int, default=160)
    a = parser.parse_args()
    import psutil

    mem = psutil.virtual_memory().available / 2**30
    if mem < (4.5 if a.model == "1.6B" else 1.8):
        raise SystemExit(f"Skipping: only {mem:.2f} GB RAM is available.")
    print(f"Available RAM {mem:.2f} GB; loading Python ML libraries...", flush=True)
    import torch
    from transformers import AutoTokenizer, AutoModelForImageTextToText

    torch.set_num_threads(a.threads)
    root = (
        Path.home()
        / ".cache"
        / "huggingface"
        / "hub"
        / f"models--LiquidAI--LFM2.5-VL-{a.model}"
        / "snapshots"
    )
    candidates = sorted(
        root.glob("*/config.json"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    if not candidates:
        raise SystemExit("Cached model not found. No download attempted.")
    model_dir = candidates[0].parent
    started = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(
        model_dir, local_files_only=True, trust_remote_code=False
    )
    model = AutoModelForImageTextToText.from_pretrained(
        model_dir,
        local_files_only=True,
        trust_remote_code=False,
        dtype=torch.bfloat16,
        low_cpu_mem_usage=True,
    ).eval()
    print(
        f"Model load: {time.perf_counter() - started:.2f}s; CPU; threads={a.threads}",
        flush=True,
    )
    for i, case in enumerate(CASES[: max(1, min(a.runs, len(CASES)))]):
        text = tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt(case)}],
            tokenize=False,
            add_generation_prompt=True,
        )
        inp = tokenizer(text, return_tensors="pt", add_special_tokens=False)
        started = time.perf_counter()
        with torch.inference_mode():
            out = model.generate(
                **inp, max_new_tokens=a.max_new_tokens, do_sample=False, use_cache=True
            )
        elapsed = time.perf_counter() - started
        generated = out[0, inp["input_ids"].shape[-1] :]
        decoded = tokenizer.decode(generated, skip_special_tokens=True)
        print(
            json.dumps(
                {
                    "case": i + 1,
                    "model": a.model,
                    "seconds": round(elapsed, 2),
                    "tokens": len(generated),
                    "tokens_per_second": round(len(generated) / elapsed, 2),
                    "score": score(decoded, case),
                    "output": decoded,
                },
                ensure_ascii=False,
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
