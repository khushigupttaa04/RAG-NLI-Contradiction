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
| Weights | Not in git (459 MB). Kept as Kaggle notebook output: `nli-full-model/` (MNLI only) and `nli-hn-model/` (final) |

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
tweets are labelled contradiction with high confidence.

## Hard-negative fine-tuning (final model: `nli-hn-model`)

We built 3,455 **neutral** pairs from our own tweets and fine-tuned the MNLI model on them.

| Source | How built | Train | Test |
|---|---|---|---|
| Feasibility flags | Hand-checked false alarms from the feasibility study | 94 | 23 |
| Template swaps | Same profile, same sentence once @names, numbers, times and capitalised names are masked | 1,632 | 266 |
| Unrelated pairs | Same profile, embedding similarity < 0.15 | 1,140 | 300 |
| Contradictions | Hand-written contradicting pairs (`data/processed/tweet_contradictions.csv`) | 0 | 50 |

- **No leakage:** 5 profiles (Sanders, Cornyn, Ernst, Gottheimer, Blackburn) are used only for testing; feasibility flags split 80/20 at random.
- **Training:** start from the MNLI model; 30k MNLI pairs + hard negatives (×2); 1 epoch, lr 1e-5, warmup 100, fp16.

### Results on the held-out test set

| | Before (MNLI only) | After (+ hard negatives) |
|---|---|---|
| **Contradictions caught** (n=50) | 100% | **100%** |
| False contradiction: feasibility flags (n=23) | 87.0% | 21.7% |
| False contradiction: template swaps (n=266) | 55.6% | 2.6% |
| False contradiction: unrelated pairs (n=300) | 12.7% | 0.0% |
| **False contradiction: all neutral pairs** (n=589) | **35.0%** | **2.0%** |
| MNLI validation accuracy | 85.7% | 84.5% |

**Result:** false contradictions on unseen profiles fell from 35.0% to 2.0% with no loss in
contradiction recall and a 1.2-point drop on MNLI.

### Limitations
- The 50 contradictions are hand-written and mostly explicit (e.g. "never X" vs "X is right"); harder cases (partial reversals, hedging, real Flip-O-Meter cases) are still to be added.
- 2% of ~1.8M retrieved pairs (358k statements × 5) would still be ~36k flags; a confidence threshold and retrieval similarity cut-off will be tuned in week 8.
- Some template pairs are near-identical reposts (paraphrases, not neutral); they will be filtered in the next version.

## Files

| File | Purpose |
|---|---|
| `train_mnli.ipynb` | Trial + full MNLI fine-tuning (Kaggle) |
| `hard_negatives.ipynb` | Build hard-negative set, before/after evaluation, fine-tuning |
| `../data/processed/tweet_contradictions.csv` | 50 hand-written contradiction pairs (test only) |
| `classify.py` (week 8) | `classify(premise, hypothesis)` used by the API |
