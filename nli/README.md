# nli/ — Natural Language Inference (owner: Khushi)

Classifies a pair (earlier statement, new statement) as `entailment`, `neutral` or
`contradiction` with a confidence score.

## Model

| | |
|---|---|
| Base model | `microsoft/deberta-v3-small` (not trained for NLI) |
| Fine-tuned on | MNLI, 100k training pairs, 2 epochs |
| Hyperparameters | lr 2e-5, batch 32 per GPU (2× T4), warmup 300 steps, weight decay 0.01, fp16, max length 128 |
| Labels | 0 = entailment, 1 = neutral, 2 = contradiction |
| Trained on | Kaggle (2× Tesla T4), ~25 min |
| Weights | Not in git (459 MB). Link: _add Hugging Face Hub / Kaggle dataset link here_ |

## Results on MNLI validation (matched, 9,815 pairs)

| Run | Training data | Accuracy |
|---|---|---|
| Trial | 10k pairs, 1 epoch | 67.1% |
| **Full** | **100k pairs, 2 epochs** | **85.7%** |

| Class | Precision | Recall | F1 |
|---|---|---|---|
| Entailment | 0.897 | 0.857 | 0.877 |
| Neutral | 0.800 | 0.828 | 0.814 |
| Contradiction | 0.873 | 0.885 | 0.879 |

Confusion matrix (rows = true, columns = predicted; E, N, C):

```
E  [2983  386  110]
N  [ 235 2586  302]
C  [ 109  261 2843]
```

## Behaviour on tweet-style pairs

| Pair | Trial model | Full model | Correct |
|---|---|---|---|
| "I will never raise the gas tax." / "Raising the gas tax is the right move." | contradiction 0.53 | contradiction 0.99 | contradiction |
| "I support our veterans." / "Veterans deserve our support." | entailment 0.68 | entailment 0.56 | entailment |
| "I support our veterans." / "Happy birthday, Mom!" | neutral 0.72 | **contradiction 0.89** | neutral |
| "I'll be on @user tonight at 8 PM." / "...at 9 PM." | entailment 0.70 | **contradiction 0.99** | neutral |

**Finding:** more MNLI training raises benchmark accuracy but strengthens MNLI's
"both sentences describe the same event" assumption, so unrelated or same-template
tweets are labelled contradiction with high confidence. Next step: fine-tune on
**hard negatives** from our own data (`hard_negatives.ipynb`).

## Files

| File | Purpose |
|---|---|
| `train_mnli.ipynb` | Trial + full MNLI fine-tuning (Kaggle) |
| `hard_negatives.ipynb` | Build hard-negative set, before/after evaluation, fine-tuning |
| `classify.py` (week 8) | `classify(premise, hypothesis)` used by the API |
