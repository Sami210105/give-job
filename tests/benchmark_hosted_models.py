"""Benchmark Groq-hosted open-weight models on the same synthetic cases as the local test.

Run only with an account/key whose costs and limits you understand. Four requests
are made by default. No real resume, recruiter email, workspace file, or Gmail
credential is transmitted. The API key is never printed or saved.
"""

import argparse, getpass, json, os, statistics, time
import requests
from benchmark_local_models import CASES, prompt, score

MODELS = ["openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
SCHEMA = {
    "name": "application_email",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {"subject": {"type": "string"}, "body": {"type": "string"}},
        "required": ["subject", "body"],
        "additionalProperties": False,
    },
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=MODELS)
    args = ap.parse_args()
    print(
        "This benchmark sends two fictional emails per selected model to Groq. Check your account limits/costs first."
    )
    key = (
        os.environ.get("GROQ_API_KEY")
        or getpass.getpass("Enter your Groq API key (hidden, not saved): ").strip()
    )
    if not key:
        raise SystemExit("No key supplied.")
    if (
        input(
            f"Run {len(args.models) * len(CASES)} requests using this account? Type YES: "
        ).strip()
        != "YES"
    ):
        raise SystemExit("Cancelled.")
    for model in args.models:
        timings = []
        scores = []
        for n, case in enumerate(CASES, 1):
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt(case)}],
                "temperature": 0,
                "max_completion_tokens": 500,
                "response_format": {"type": "json_schema", "json_schema": SCHEMA},
            }
            if model.startswith("openai/gpt-oss"):
                payload["reasoning_effort"] = "low"
            started = time.perf_counter()
            try:
                response = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": "Bearer " + key},
                    json=payload,
                    timeout=(5, 45),
                    allow_redirects=False,
                )
                elapsed = time.perf_counter() - started
                if response.status_code != 200:
                    print(
                        json.dumps(
                            {
                                "model": model,
                                "case": n,
                                "http_status": response.status_code,
                                "seconds": round(elapsed, 3),
                                "error": "Request failed; no retry attempted.",
                            }
                        )
                    )
                    continue
                data = response.json()
                output = data["choices"][0]["message"]["content"]
                usage = data.get("usage", {})
                quality = score(output, case)
                timings.append(elapsed)
                scores.append(quality["passed"])
                print(
                    json.dumps(
                        {
                            "model": model,
                            "case": n,
                            "seconds": round(elapsed, 3),
                            "tokens": usage.get("completion_tokens"),
                            "score": quality,
                            "output": output,
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
            except (requests.RequestException, ValueError, KeyError, TypeError):
                print(
                    json.dumps(
                        {
                            "model": model,
                            "case": n,
                            "error": "Request failed or returned an unexpected format; no retry attempted.",
                        }
                    ),
                    flush=True,
                )
        print(
            json.dumps(
                {
                    "model": model,
                    "completed": len(timings),
                    "mean_seconds": round(statistics.mean(timings), 3)
                    if timings
                    else None,
                    "checklist_points": sum(scores),
                    "possible_points": 7 * len(scores),
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
