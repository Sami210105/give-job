"""Benchmark official small, non-Liquid text models without Ollama.

Only fictional candidate/job facts are processed. Model download is opt-in.
Run from the Give Job directory:
    python tests/benchmark_small_models.py --download
"""

import argparse
import gc
import json
import os
import statistics
import time

from benchmark_local_models import CASES, prompt, score

MODELS = {
    "qwen25": ("Qwen/Qwen2.5-0.5B-Instruct", 2.0),
    "qwen3": ("Qwen/Qwen3-0.6B", 2.0),
    "smollm2": ("HuggingFaceTB/SmolLM2-360M-Instruct", 1.8),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    parser.add_argument(
        "--download",
        action="store_true",
        help="Allow public Hugging Face model downloads (several GB total).",
    )
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--max-new-tokens", type=int, default=160)
    args = parser.parse_args()
    if args.threads < 1 or args.max_new_tokens < 1:
        parser.error("threads and max-new-tokens must be positive")
    os.environ["HF_HUB_OFFLINE"] = "0" if args.download else "1"
    os.environ["TRANSFORMERS_OFFLINE"] = os.environ["HF_HUB_OFFLINE"]
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    os.environ["HF_HUB_ETAG_TIMEOUT"] = "8"
    os.environ["HF_HUB_DOWNLOAD_TIMEOUT"] = "30"
    if args.download:
        print(
            "Downloading public model weights if not cached; no API key needed.",
            flush=True,
        )

    import psutil
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM

    torch.set_num_threads(args.threads)
    for key in args.models:
        model_id, minimum_ram = MODELS[key]
        available = psutil.virtual_memory().available / 2**30
        if available < minimum_ram:
            print(
                json.dumps(
                    {
                        "model": model_id,
                        "status": "skipped",
                        "available_ram_gb": round(available, 2),
                    }
                ),
                flush=True,
            )
            continue
        tokenizer = model = inp = out = None
        timings, scores = [], []
        try:
            print(
                f"Loading {model_id} ({available:.2f} GB available RAM)...", flush=True
            )
            started = time.perf_counter()
            options = dict(
                local_files_only=not args.download, trust_remote_code=False, token=False
            )
            tokenizer = AutoTokenizer.from_pretrained(model_id, **options)
            model = AutoModelForCausalLM.from_pretrained(
                model_id, **options, dtype=torch.bfloat16, low_cpu_mem_usage=True
            ).eval()
            print(
                json.dumps(
                    {
                        "model": model_id,
                        "load_seconds_including_download": round(
                            time.perf_counter() - started, 2
                        ),
                    }
                ),
                flush=True,
            )
            for i, case in enumerate(CASES, 1):
                template_options = {"enable_thinking": False} if key == "qwen3" else {}
                formatted = tokenizer.apply_chat_template(
                    [{"role": "user", "content": prompt(case)}],
                    tokenize=False,
                    add_generation_prompt=True,
                    **template_options,
                )
                inp = tokenizer(
                    formatted, return_tensors="pt", add_special_tokens=False
                )
                started = time.perf_counter()
                with torch.inference_mode():
                    out = model.generate(
                        **inp,
                        max_new_tokens=args.max_new_tokens,
                        do_sample=False,
                        use_cache=True,
                        pad_token_id=tokenizer.eos_token_id,
                    )
                elapsed = time.perf_counter() - started
                generated = out[0, inp["input_ids"].shape[-1] :]
                decoded = tokenizer.decode(generated, skip_special_tokens=True)
                quality = score(decoded, case)
                timings.append(elapsed)
                scores.append(quality["passed"])
                print(
                    json.dumps(
                        {
                            "model": model_id,
                            "case": i,
                            "seconds": round(elapsed, 2),
                            "tokens": len(generated),
                            "tokens_per_second": round(len(generated) / elapsed, 2),
                            "score": quality,
                            "output": decoded,
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
                del generated
            print(
                json.dumps(
                    {
                        "model": model_id,
                        "completed": len(timings),
                        "mean_seconds": round(statistics.mean(timings), 2),
                        "checklist_points": sum(scores),
                        "possible_points": 7 * len(scores),
                    }
                ),
                flush=True,
            )
        except Exception as error:
            print(
                json.dumps(
                    {"model": model_id, "status": "failed", "error": str(error)}
                ),
                flush=True,
            )
        finally:
            del model, tokenizer, inp, out
            gc.collect()


if __name__ == "__main__":
    main()
