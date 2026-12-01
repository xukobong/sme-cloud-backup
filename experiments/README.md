# Evaluation harness (Chapter 4 evidence)

This folder reproduces the controlled evaluation in Chapter 4 of the research paper. Every trial starts a
**new instance of the real application** with its own repository, password and empty Restic cache. The
harness drives that instance only through the HTTP API the dashboard uses, then checks every recovery
**independently** with its own SHA-256 hashes.

| File | Purpose |
| --- | --- |
| `datasets.py` | Generates the synthetic datasets D1–D3 from fixed seeds (byte-identical on every run). No real data. |
| `harness.py` | Starts and drives app instances, samples Restic memory/CPU, serves a REST repository with rclone. |
| `run_experiments.py` | Scenarios T1–T8 of section 3.19, the manual full-copy baseline, connectivity (T6), access (T7), repository-damage detection (T8b) and scheduling. |
| `analyze.py` | Means, standard deviations, 95% confidence intervals, Wilson intervals, tables and figures. |
| `screenshots.py` | Dashboard screenshots from a real recorded session. |
| `results/<date>/` | Raw records (`*.jsonl`), per-trial job exports (`jobs-*.csv`), `summary.json`, `tables.md`, `figures/`, `screens/`. |

## Requirements

Everything in the main README, plus `rclone` on `PATH` (for T6/T7) and these Python packages in the
project virtual environment:

```bash
pip install pillow psutil matplotlib playwright
```

## Run

From the `experiments` folder:

```bash
python run_experiments.py --out results/my-run --scenarios core,t6,t7,t8b,schedule
```

```bash
python analyze.py results/my-run
```

```bash
python screenshots.py results/my-run/screens
```

A quick smoke test (one repetition of the small dataset) takes about a minute:

```bash
python run_experiments.py --out /tmp/smoke --scenarios core --datasets D1 --reps 1
```

Notes:

- The sustained-outage variant of T6 waits for Restic to give up, which took between about 2 and 25
  minutes per trial in our runs.
- The scheduling trial runs for 64 minutes, because the shortest schedule the app allows is 15 minutes.

## Repeating the core trials against Backblaze B2

Put the B2 keys in the environment (not in a file you commit), then give each trial its own folder in
the bucket:

```bash
python run_experiments.py --out results/b2-run --scenarios core --datasets D1 --reps 5 --repository-template "s3:https://s3.eu-central-003.backblazeb2.com/recoverly/{trial}"
```

Mind the free account's daily caps (1 GB download, 2,500 Class B and 2,500 Class C transactions):
D1 is the right size for the free tier; D3 restores would exceed the daily download cap. Delete the
trial folders from the bucket afterwards.
