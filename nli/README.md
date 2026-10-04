# nli/ — Natural Language Inference (owner: Khushi)

Fine-tunes a base encoder on NLI data and classifies (earlier statement, new statement)
pairs as `contradiction`, `neutral` or `entailment` with a confidence score.

- Base model: `microsoft/deberta-v3-small`, fine-tuned on MNLI (training on Kaggle GPU)
- Main function: `classify(premise, hypothesis)` — see `shared/schema.py`
- Trained weights are **not** stored in git (Hugging Face Hub / Drive link goes here)
