"""Reproduce and check the second (final) study iteration from the recorded run.

  python replay.py offline
      Rebuild every prompt, clean, score and gate every recorded attempt from
      data/iteration2_attempts.json.gz without calling the model, and check the
      selected materials against data/materials.csv and data/readability_scores.csv.

  python replay.py compare results/all_attempts_<run_id>.json [...]
      Compare a fresh run made with `--schedule data/iteration2_prompt_schedule.json`
      with the recorded run: identical prompts, model outputs and scored texts, and
      whether the selected material was reproduced.
"""
import csv
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from benchmark.questions import QUESTIONS, STRUCTURES
from evaluator import score_output
from runner import (combined_objective_score, get_prompt_variants_from_schedule, normalize_for_scoring,
                    passes_quality_gates, passes_target, readability_objective)
from text_cleanup import simplify_pipeline

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SCHEDULE = os.path.join(DATA, "iteration2_prompt_schedule.json")
REFERENCE = os.path.join(DATA, "iteration2_attempts.json.gz")

# Gate thresholds: the defaults of main.py, which were used for the study run.
READABILITY = dict(fk_min=4.0, fk_max=8.5, smog_max=9.5, fog_max=9.5, avg_sent_max=12.0, sent_over_12_max=5, jargon_max=3)
QUALITY = dict(question_answered_min=4, summary_alignment_min=4, reference_clarity_min=4, actionability_min=3,
               medical_accuracy_min=4, ambiguous_pronoun_max=1, second_person_min=3)
READABILITY_COLUMNS = {"flesch_kincaid_grade": "flesch_kincaid_grade", "smog_grade": "smog_grade",
                       "gunning_fog": "gunning_fog", "flesch_reading_ease": "flesch_ease"}


def load_reference():
    with open(SCHEDULE, encoding="utf-8") as file:
        schedule = {item["id"]: item for item in json.load(file)["questions"]}
    with gzip.open(REFERENCE, "rt", encoding="utf-8") as file:
        attempts = {}
        for record in json.load(file):
            attempts.setdefault(record["id"], {})[record["attempt"]] = record
    return schedule, attempts


def load_published():
    materials = {int(r["question_no"]): r for r in csv.DictReader(open(os.path.join(DATA, "materials.csv"), encoding="utf-8"))
                 if r["iteration"] == "2"}
    scores = {int(r["question_no"]): r for r in csv.DictReader(open(os.path.join(DATA, "readability_scores.csv"), encoding="utf-8"))
              if r["iteration"] == "2"}
    return materials, scores


def evaluate(record):
    cleaned = normalize_for_scoring(simplify_pipeline(record["revised_output"]))
    scores = score_output(cleaned)
    judge = record["judge"]
    readability = readability_objective(scores, **READABILITY)
    passed = passes_target(scores, **READABILITY) and passes_quality_gates(judge, scores, **QUALITY)
    return cleaned, scores, combined_objective_score(readability, judge, scores), passed


def offline():
    schedule, attempts = load_reference()
    materials, published = load_published()
    questions = {q["id"]: q for q in QUESTIONS}
    text_ok = score_ok = 0
    print(f"{'q':>3} {'run':8} {'selected':>8} {'passed':>6} {'FK':>5} {'text':>5} {'scores':>6}   {'pipeline best':>13}")
    for qid, item in sorted(schedule.items(), key=lambda kv: int(kv[0][1:])):
        question = questions[qid]
        structure = question.get("structure") or STRUCTURES[question["structure_name"]]
        get_prompt_variants_from_schedule(item["attempts"], structure)  # prompts rebuild from the schedule
        results = {}
        for entry in item["attempts"]:
            results[entry["attempt"]] = evaluate(attempts[qid][entry["attempt"]])
        passing = [a for a, r in results.items() if r[3]]
        best = max(passing or list(results), key=lambda a: results[a][2])
        selected = item["selected_attempt"]
        cleaned, scores, _, passed = results[selected]
        number = int(qid[1:])
        same_text = cleaned == materials[number]["text"]
        same_scores = all(abs(scores[k] - float(published[number][c])) < 1e-9 for c, k in READABILITY_COLUMNS.items())
        text_ok += same_text
        score_ok += same_scores
        print(f"{qid:>3} {item['run_id']:8} {selected:>8} {str(passed):>6} {scores['flesch_kincaid_grade']:>5} "
              f"{'same' if same_text else 'DIFF':>5} {'same' if same_scores else 'DIFF':>6}   attempt {best:>3}")
    print(f"\nSelected materials: text reproduced {text_ok}/28, published readability scores reproduced {score_ok}/28.")


def compare(paths):
    schedule, attempts = load_reference()
    by_run = {item["run_id"]: item for item in schedule.values()}
    questions = {q["id"]: q for q in QUESTIONS}
    totals = {"attempts": 0, "prompt": 0, "raw_output": 0, "revised_output": 0, "scoring_text": 0}
    for path in paths:
        with open(path, encoding="utf-8") as file:
            records = json.load(file)
        run_id = records[0]["run_id"]
        item = by_run.get(run_id)
        if item is None:
            print(f"{path}: run id {run_id} is not in the schedule (was the run made with --schedule?)")
            continue
        question = questions[item["id"]]
        structure = question.get("structure") or STRUCTURES[question["structure_name"]]
        prompts = {e["attempt"]: v["prompt"] for e, v in
                   zip(item["attempts"], get_prompt_variants_from_schedule(item["attempts"], structure))}
        counts = {"attempts": 0, "prompt": 0, "raw_output": 0, "revised_output": 0, "scoring_text": 0}
        selected_same = None
        for record in records:
            reference = attempts[item["id"]].get(record["attempt"])
            if reference is None:
                continue
            counts["attempts"] += 1
            counts["prompt"] += record["prompt"] == prompts[record["attempt"]]
            counts["raw_output"] += record.get("raw_output") == reference["raw_output"]
            counts["revised_output"] += record.get("revised_output") == reference["revised_output"]
            same_text = record.get("scoring_text") == normalize_for_scoring(simplify_pipeline(reference["revised_output"]))
            counts["scoring_text"] += same_text
            if record["attempt"] == item["selected_attempt"]:
                selected_same = same_text
        for key in totals:
            totals[key] += counts[key]
        n = counts["attempts"]
        print(f"{item['id']:>3} run {run_id}: {n} attempts | identical prompts {counts['prompt']}/{n}, "
              f"model drafts {counts['raw_output']}/{n}, revisions {counts['revised_output']}/{n}, "
              f"scored texts {counts['scoring_text']}/{n} | selected attempt {item['selected_attempt']} "
              f"{'reproduced' if selected_same else 'NOT reproduced' if selected_same is False else 'not in file'}")
    n = totals["attempts"]
    if n:
        print(f"\nAll runs: {n} attempts | identical prompts {totals['prompt']}/{n}, model drafts {totals['raw_output']}/{n}, "
              f"revisions {totals['revised_output']}/{n}, scored texts {totals['scoring_text']}/{n}")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "offline":
        offline()
    elif len(sys.argv) >= 3 and sys.argv[1] == "compare":
        compare(sys.argv[2:])
    else:
        print(__doc__)
        raise SystemExit(1)
