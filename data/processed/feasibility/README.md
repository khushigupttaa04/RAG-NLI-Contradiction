# Feasibility study: top contradiction flags

Top 20 flags per profile (Ted Cruz, Elizabeth Warren) from a pretrained NLI model
(`cross-encoder/nli-deberta-v3-base`) run on retrieved pairs of each person's own tweets.
Every pair was read by hand. **0 of 120 were real contradictions** (`verdict = not_contradiction`).

| File | Data | Setup | Flagged pairs |
|---|---|---|---|
| `feasibility_flags_2020_raw.csv` | 2020 | raw tweets, top-3 earlier, sim ≥ 0.6 | Warren 374 (4.7%) |
| `feasibility_flags_2020_filtered.csv` | 2020 | + claim filter, @mention masking, sim ≥ 0.7 | Warren 160 (2.4%) |
| `feasibility_flags_2017_2022_longgap.csv` | 2017–2022 | + headline/thread filter, pairs ≥ 180 days apart | Warren 392 (3.5%) |

Main false-alarm types: same template with different details (time, show, name, place),
different events on the same topic, facts that changed over time, greetings and holidays,
thread parts, sarcasm. These pairs are reused as **hard negatives** (label: neutral) for NLI training.
