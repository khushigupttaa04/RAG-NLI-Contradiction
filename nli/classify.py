"""NLI classifier: labels (earlier statement, new statement) pairs.

premise    = EARLIER statement
hypothesis = NEW statement
Returns agree / neutral / contradict probabilities from the fine-tuned
DeBERTa-v3-small model (MNLI + hard negatives).
"""

import os

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

MODEL_DIR = os.environ.get("NLI_MODEL_PATH", "models/nli-hn-model")
MAX_LEN = 128

_tok = None
_model = None
_labels = None  # index -> "entailment" / "neutral" / "contradiction"


def _load():
    """Load tokenizer and model once, on first use."""
    global _tok, _model, _labels
    if _model is None:
        _tok = AutoTokenizer.from_pretrained(MODEL_DIR)
        _model = AutoModelForSequenceClassification.from_pretrained(MODEL_DIR)
        _model.eval()
        _labels = {int(i): name.lower() for i, name in _model.config.id2label.items()}
        missing = {"entailment", "neutral", "contradiction"} - set(_labels.values())
        if missing:
            raise ValueError(f"Unexpected labels in config: {_labels}")


def classify_batch(pairs, batch_size=16):
    """pairs: list of (premise, hypothesis).
    Returns one dict per pair:
      {"label": "contradiction", "probs": {"entailment": .., "neutral": .., "contradiction": ..}}
    """
    _load()
    results = []
    for i in range(0, len(pairs), batch_size):
        chunk = pairs[i:i + batch_size]
        premises = [p for p, _ in chunk]
        hypotheses = [h for _, h in chunk]

        enc = _tok(premises, hypotheses, padding=True, truncation=True,
                   max_length=MAX_LEN, return_tensors="pt")
        with torch.no_grad():
            probs = torch.softmax(_model(**enc).logits, dim=-1)

        for row in probs.tolist():
            p = {_labels[j]: round(v, 4) for j, v in enumerate(row)}
            results.append({"label": max(p, key=p.get), "probs": p})
    return results


def classify(premise, hypothesis):
    return classify_batch([(premise, hypothesis)])[0]


if __name__ == "__main__":
    tests = [
        ("I will never raise the gas tax.", "Raising the gas tax is the right move."),
        ("I support our veterans.", "Veterans deserve our support."),
        ("I'll be on @user tonight at 8 PM. Tune in!", "I'll be on @user tonight at 9 PM. Tune in!"),
        ("I support our veterans.", "Happy birthday, Mom!"),
    ]
    for (p, h), r in zip(tests, classify_batch(tests)):
        print(f"{r['label']:<13} contra={r['probs']['contradiction']:.3f} | {p}  ->  {h}")