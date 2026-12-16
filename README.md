# readability-prompt-optimizer

Code and data for *A Replicable Generative Artificial Intelligence Workflow for Kidney Disease Patient Education: Development and Evaluation in Lupus Nephritis*.

The pipeline writes plain-language patient education materials with a locally hosted model (Meta Llama 3.1 70B Instruct in LM Studio). For each of 28 patient questions about lupus nephritis it tests 200 prompt variants: each variant is sent to the model, the draft is revised by a second model call, cleaned deterministically, scored for readability (Flesch-Kincaid, SMOG, Gunning Fog, Flesch Reading Ease), checked by rule-based quality checks and rated by the same model as a judge. An attempt passes when it meets every readability and quality gate; the passing attempt with the highest combined score is returned. The 28 materials of each study iteration and their evaluations are in [`data/`](data/README.md).

## Installation

Python 3.11 and [LM Studio](https://lmstudio.ai/). No API keys.

```bash
git clone https://github.com/olenaholubai/readability-prompt-optimizer.git
cd readability-prompt-optimizer
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

In LM Studio, download and load **Meta Llama 3.1 70B Instruct** (`meta-llama-3.1-70b-instruct`) and start the local server. The pipeline expects it at `127.0.0.1:9916`; pass `--port` if LM Studio uses another port (its default is 1234) and `--model` if the model identifier differs. Keep LM Studio's sampling settings at their defaults.

Check the installation without the model:

```bash
python -m unittest discover tests
python replay.py offline
```

## Running

The defaults are the study settings: all 28 questions, 200 attempts per question of which the first 20 after the 3 seed prompts are random warm-up variants, revision pass on.

```bash
python main.py                                     # full run
python main.py --questions q1,q3                   # subset (ids q1-q28)
python main.py --max-attempts 5 --warmup-attempts 2 --questions q1   # smoke test
python main.py --seed 0                            # fixed sampling of prompt variants
python main.py --help                              # all gates and thresholds
```

Each attempt makes up to 3 model calls; with a 70B model a full run takes on the order of an hour per question. On Windows, set `PYTHONUTF8=1` if you redirect the console output to a file.

Outputs go to `results/`, one run id per question:

| File | Contents |
|---|---|
| `all_attempts_<run_id>.csv`, `.json` | Every attempt: prompt, draft, revision, scored text, readability and quality metrics, judge rating, gates. |
| `best_result_<run_id>.json` | The attempt returned for the question. |
| `value_stats.json` | Running score of each prompt-slot wording, used to choose later variants. Delete it to start afresh. |

`python merge.py` combines all result CSVs into one CSV and Excel file; `python export_csv.py <run_id>` flattens one run's JSON.

## Reproducing the recorded run

The second (final) iteration is recorded in `data/`: the prompt variant of every attempt (`iteration2_prompt_schedule.json`) and the model's draft, revision and judge rating for each (`iteration2_attempts.json.gz`).

```bash
python replay.py offline                                   # no model: re-score the recorded run, check against data/
python main.py --schedule data/iteration2_prompt_schedule.json   # model: resend the recorded prompts, same run ids
python replay.py compare results/all_attempts_*.json       # compare a scheduled run with the recorded one
```

Scoring, gates and selection are deterministic and reproduce the recorded run exactly. Model drafts are generated at temperature 0 and match the recorded ones when the same model file, LM Studio version and sampling settings are used; with `--schedule` every attempt is independent, so a differing draft affects only that attempt.

## License

Code: [MIT](LICENSE). Data in `data/`: [CC BY 4.0](data/LICENSE).
