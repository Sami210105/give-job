"""Offline semantic evidence ranking with a small embedding model.

The model only ranks existing resume statements. It never generates text,
downloads anything at runtime or interacts with Gmail.
"""

from importlib.util import find_spec
from threading import Lock

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
_LOCK = Lock()
_ENGINE = None


def dependencies_available():
    return all(find_spec(name) is not None for name in ("torch", "transformers"))


def _load():
    global _ENGINE
    if _ENGINE is None:
        import torch
        from transformers import AutoTokenizer, AutoModel

        torch.set_num_threads(min(4, torch.get_num_threads()))
        tokenizer = AutoTokenizer.from_pretrained(
            MODEL_ID, local_files_only=True, trust_remote_code=False, token=False
        )
        model = AutoModel.from_pretrained(
            MODEL_ID, local_files_only=True, trust_remote_code=False, token=False
        ).eval()
        _ENGINE = (torch, tokenizer, model)
    return _ENGINE


def rank_evidence(job, candidates):
    """Return original candidate strings in descending semantic relevance."""
    candidates = list(dict.fromkeys(candidates))[:48]
    if len(candidates) <= 1:
        return candidates
    query = (job.get("title", "") + "\n" + job.get("description", "")[:1800]).strip()
    with _LOCK:
        torch, tokenizer, model = _load()
        inputs = tokenizer(
            [query, *candidates],
            padding=True,
            truncation=True,
            max_length=256,
            return_tensors="pt",
        )
        with torch.inference_mode():
            hidden = model(**inputs).last_hidden_state
            mask = inputs["attention_mask"].unsqueeze(-1)
            pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp_min(1)
            vectors = torch.nn.functional.normalize(pooled, p=2, dim=1)
            scores = (vectors[1:] @ vectors[0]).tolist()
    return [
        candidates[i] for i in sorted(range(len(candidates)), key=lambda i: -scores[i])
    ]
