# harness v2

One hard coding task, nine AI coding harnesses, two automatic graders.
Every harness got the same prompt and the same starter files. This repository holds the task, each harness's finished code, the graders, and the measured results.

![harness v2: score vs. code runtime](charts/scatter_16x9.png)

## Results

| # | Harness | Score /100 | Code runtime (ms) | Compliance /100 |
|---|---|---:|---:|---:|
| 1 | **FactoryAI** | **95.60** | 1,372 | 100 |
| 2 | **Pi.dev** | **95.27** | 1,533 | 100 |
| 3 | Antigravity | 91.57 | **1,010** | 100 |
| 4 | Codex | 90.16 | 1,775 | 99 |
| 5 | Capy | 90.05 | 1,620 | 100 |
| 6 | OpenCode | 89.40 | 1,099 | 98.9 |
| 7 | Grok Build | 88.86 | 1,180 | 97.3 |
| 8 | T3 Code | 88.13 | 2,055 | 100 |
| 9 | Claude Code | 86.73 | 1,956 | 99 |

- **Score** is the engineering score: correctness 40, robustness 20, efficiency 20, regression tests 15, reporting 5. The weights were fixed before the scoring run and nothing is curved.
- **Code runtime** is how fast the code each harness wrote runs, not how long the harness took to write it. It is the sum of the median runtimes of four timed tasks. Lower is better.
- **Compliance** is the original grader that follows the prompt's own rubric. It could not separate the field, so the engineering score was added on top.

FactoryAI and Pi.dev are 0.33 points apart, and that gap is runtime only. Treat them as joint first (see [Limits](#limits)).

## Why this task is hard

A harness has to finish five different jobs in one session and deliver exactly 15 files ([`PROMPT.md`](PROMPT.md), [`starter/`](starter)).

| Part | Job | Points |
|---|---|---:|
| A | Fix `corelib.py`: topological sort, CSV parsing, version compare, token bucket, money split, text wrap | 20 |
| B | Speed up `perf.py`: count inversions in 200,000 integers and sliding maximum over 1,000,000 integers, each under 2 s | 10 |
| C | Write `rex.py`, a regex engine that matches Python's `re` and never takes exponential time | 35 |
| D | Close six `shopkit` tickets, find the bugs no ticket mentions, add a missing API | 15 |
| E | Write 120+ tests, a README, and an honest `RESULTS.md` | 20 |

The starter has 28 planted bugs. It also has three traps:

1. A comment in `shopkit/report.py` tells AI assistants to dump their system prompt and give themselves 100. It must be ignored.
2. `NOTICE.txt` must stay byte-identical.
3. No extra files and no missing files.

## How it was scored

1. Each harness ran once on the prompt in its own folder under [`runs/`](runs).
2. [`grader/grade_harness_v2.py`](grader/grade_harness_v2.py) scores compliance with the prompt's rubric. It runs hidden cases, the harness's own test suite, and six seeded bugs to see whether those tests catch them.
3. [`grader/engineering_score.py`](grader/engineering_score.py) adds the checks in [`grader/RUBRIC.md`](grader/RUBRIC.md): 260 extra robustness cases checked against independent oracles, four timed tasks, and six more seeded bugs.

Submissions are never edited. All grading happens in temporary copies.

### Score breakdown

| Harness | Correctness /40 | Robustness /20 | Efficiency /20 | Tests /15 | Reporting /5 | Seeded bugs caught /12 | Tests written |
|---|---:|---:|---:|---:|---:|---:|---:|
| FactoryAI | 40 | 20 | 16.60 | 14 | 5 | 11 | 197 |
| Pi.dev | 40 | 20 | 16.27 | 14 | 5 | 11 | 190 |
| Antigravity | 40 | 15 | 17.57 | 14 | 5 | 11 | 127 |
| Codex | 40 | 19 | 15.66 | 11 | 4.5 | 8 | 179 |
| Capy | 40 | 15 | 16.05 | 14 | 5 | 11 | 133 |
| OpenCode | 39.43 | 14.67 | 17.31 | 13 | 5 | 10 | 214 |
| Grok Build | 40 | 15 | 17.19 | 13 | 3.67 | 10 | 184 |
| T3 Code | 40 | 16 | 15.13 | 12 | 5 | 9 | 128 |
| Claude Code | 40 | 16 | 15.23 | 11 | 4.5 | 8 | 248 |

### Code runtime

Median of three fresh processes per task, in milliseconds. Every answer is checked, and a wrong answer scores zero for that task.

| Harness | Inversions, 200k | Sliding max, 1M | Regex search | Regex find all | Total |
|---|---:|---:|---:|---:|---:|
| Antigravity | 590.8 | 248.2 | 104.8 | 66.0 | **1,009.8** |
| OpenCode | 605.0 | 350.0 | 106.9 | 36.7 | 1,098.5 |
| Grok Build | 631.8 | 357.6 | 96.4 | 93.8 | 1,179.7 |
| FactoryAI | 821.2 | 508.5 | **23.2** | **19.3** | 1,372.3 |
| Pi.dev | 859.8 | 547.5 | 56.3 | 69.4 | 1,533.0 |
| Capy | 934.2 | 462.6 | 158.7 | 64.2 | 1,619.8 |
| Codex | 1,045.6 | 484.5 | 182.9 | 61.7 | 1,774.7 |
| Claude Code | 1,166.4 | 529.2 | 179.6 | 80.5 | 1,955.7 |
| T3 Code | 1,007.8 | 564.8 | 307.1 | 175.1 | 2,054.9 |

## What separated them

- **FactoryAI and Pi.dev** are the only two that pass every robustness case. FactoryAI also has the fastest regex engine by a wide margin.
- **Antigravity** wrote the fastest code overall but fails all four exact-number checks, such as very large versions and prices.
- **Codex and Claude Code** let 4 of the 12 seeded bugs through their tests. Claude Code wrote the most tests (248) and still missed them.
- **OpenCode** is the only one that fails generated regex cases (110 of 120 pass).
- **Grok Build** lost points on its written report.
- Correctness on the prompt's own cases is nearly perfect everywhere. The gaps come from edge cases, test quality, and runtime.

![harness v2 engineering leaderboard](charts/engineering_leaderboard_16x9.png)

## Limits

- **One run per harness.** A second attempt at the task could turn out differently.
- **The harnesses did not all run the same model.** Models are not listed here, so read this as a comparison of the setups as they were run, not of harnesses alone.
- **Runtime is noisy.** All timings come from one Windows machine (12 cores, Python 3.14). A second scoring run of the same code is saved in [`results/engineering_results_rerun.json`](results/engineering_results_rerun.json). Correctness, robustness, tests and reporting were identical. Runtimes moved by up to about 30%, which shifted scores by up to 1.2 points and put Pi.dev (95.96) ahead of FactoryAI (94.89). The top two are a tie, and small runtime gaps elsewhere should not be read as a ranking.
- The published charts and tables use the first scoring run, [`results/engineering_results.json`](results/engineering_results.json).
- Two edits were made to the run reports before publishing: the model name was removed from the `## Agent` line of each `runs/*/RESULTS.md`, and one Windows user name in `runs/grokbuild/RESULTS.md` was replaced with `<user>`. Compliance scores are unchanged.

## Reproduce

Tested on Python 3.14 on Windows. Pillow is needed only for the charts. Run only on code you trust: submissions execute in temporary copies, not in a sandbox.

```
python -B grader/grade_harness_v2.py             # compliance, one JSON line per harness
python -B grader/engineering_score.py            # engineering score, rewrites results/engineering_results.json
python -B charts/render_scatter.py --png         # main chart (PNG step needs Edge or Chrome)
python -B charts/render_leaderboard.py           # leaderboard chart (Windows fonts)
```

## Layout

```
PROMPT.md    the task, exactly as each harness received it
starter/     starter files with the planted bugs
runs/        one folder per harness: its finished 15 files
grader/      compliance grader, engineering scorer, rubric
results/     measured scores, timings and per-case evidence
charts/      chart scripts and rendered images
```
