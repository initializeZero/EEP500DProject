# Evaluation: rule-based baseline vs. Agent follow-up policy

**Status:**
- **Annotations:** final. There is a single annotator; labels were applied mechanically from written rules and pass `python eval/annotation.py check` (20/20).
- **Question/citation audit:** not yet filled in.
- The main open limitation is the single annotator (see *Threats to validity*).

## Setup

- **Course:** 5 lecture PDFs from one computer-vision course (`test_slide_docs/2026-1…5`, 261 text chunks). They are not in git: `eval/cv_course.json` stores file hashes and re-extracts the text at eval time.
- **Fixture:** 11 model-extracted topics and 33 generated questions (3 per topic), frozen in `eval/cv_course.json`.
  - Answer options are shuffled (seeded) so the key is spread over A–D.
  - The model had put the key at A in 25/33 questions.
- **Scenarios:** 20 in `eval/cv_scenarios.json`. Each lists expected weak topics, acceptable actions and one preferred action.
- **Annotation rules** (from `annotation_rules` in the scenarios file):

  | Situation (checked in this order) | Preferred | Also acceptable |
  |---|---|---|
  | missed again after explanation **and** diagnosis | reinforce | reassess |
  | missed right after an explanation | diagnose | reinforce |
  | chosen distractor reveals a specific related-concept confusion | diagnose | explain (+ reinforce if the topic was answered correctly before) |
  | slip after earlier correct answers on the topic | reinforce | explain |
  | first miss on the topic (incl. cross-topic cases) | explain | diagnose |

  **Weak topic:** the topic's latest answer is wrong, or most of its answers are wrong. A miss followed by a correct answer is not weak.
- **Scenario categories:**

  | Category | n |
  |---|---|
  | first miss | 6 |
  | miss after explanation | 4 |
  | specific confusion | 4 |
  | slip | 2 |
  | after explanation + diagnosis | 2 |
  | cross-topic | 2 |

- **Policies:**
  - **Baseline:** always explains (then reinforces). It names weak topics with the session status rule in `state.py`.
  - **Agent:** one `gpt-5.6-luna` call (reasoning effort low). It picks from the fixed four actions and names weak topics from the raw answer record. It does not see the rule's labels.
- **Runs:** the Agent ran 3 times per scenario; the baseline is deterministic.
- **Command:**

  ```
  python eval/run_eval.py --scenarios eval/cv_scenarios.json --llm openai --repeats 3
  ```

## Results (final annotations, run 2026-11-19 17:44)

Raw output: `eval/results/20261119-174435_cv_scenarios_openai{.csv,_report.md}` (local; `eval/results/` is gitignored).

| Metric | Rule baseline | Agent (mean ± sd, 3 runs) |
|---|---|---|
| Action acceptable | 70% (14/20) | 100% ± 0% |
| Action = preferred | 40% (8/20) | 67% ± 6% |
| Weak topics exact | 95% (19/20) | 98% ± 3% |
| Weak-topic precision / recall | 97% / 100% | 98% / 98% |
| Citations non-empty and on topic | 55% | 92% ± 3% |
| Model calls / decision | 0 | 1.0 |
| Seconds / decision | ~0 | 2.0 |
| Fallbacks to baseline | — | 0 / 60 |
| Grading check (every key of every question) | pass | pass |

**Action acceptable / preferred, by category** (Agent pooled over 3 runs):

| Category | n | Rule | Agent |
|---|---|---|---|
| first miss | 6 | 100% / 100% | 100% / 100% |
| miss after explanation | 4 | 0% / 0% | 100% / 100% |
| specific confusion | 4 | 100% / 0% | 100% / 0% |
| slip | 2 | 100% / 0% | 100% / 0% |
| after explanation + diagnosis | 2 | 0% / 0% | 100% / 67% |
| cross-topic | 2 | 100% / 100% | 100% / 100% |

The first run (17:21, before the s13/s16 label fix) gave the same picture: Agent 100% acceptable / 70% preferred; baseline 70% / 40%.

## Findings

1. **The Agent's advantage comes entirely from repeated misses.** After an explanation (or explanation + diagnosis), the Agent moves on to diagnose / reinforce. The baseline explains again. On first misses the two strategies behave the same.
2. **On specific confusions and slips the Agent always explains** (6/6 scenarios, every run), instead of the preferred diagnose / reinforce.
   - Its reasons often name the confusion. For example, in s14 it says the student "selected the generative-model description".
   - Even so, it treats "first mistake on this topic" as decisive.
   - The Agent prompt does list a revealing distractor as a reason to diagnose, but the model does not act on it. This is the clearest gap.
3. **Weak topics: the two strategies make different errors.**
   - The rule over-flags topics that were missed once and then answered correctly (s20).
   - The Agent occasionally under-flags a single miss after two correct answers (s11, 1 of 3 runs here; 2 of 3 in the first run).
4. **Stability:** 18/20 scenarios got the same action in all 3 runs. s17 and s18 alternated between reinforce and reassess, both of which are acceptable.
5. **Cost:** the Agent costs one model call and about 2 s per wrong answer. The baseline costs nothing.
6. **Citations:** the baseline cites the top-3 retrieved chunks, which are often from neighbouring topics. The Agent mostly cites chunks of the current topic.

## Threats to validity

- **Single annotator, shared authorship.** One author wrote both the Agent prompt's guidance and the annotation rules, and they are close paraphrases. Part of the Agent's 100% "acceptable" may reflect that agreement rather than independent judgment.
  - What was done: labels are derived mechanically from written rules and checked by `annotation.py check`.
  - Not done: independent annotation by a second person. The tooling for it is ready (`eval/ANNOTATION_GUIDE.md`, `annotation.py export/compare`) and can still be used.
- **Labels revised once after seeing results.** After the first run, s13 and s16 were relabelled for internal consistency. Neither change alters which actions either strategy is credited for.
- **The baseline's low score is partly by construction.** In 6/20 scenarios "explain again" is annotated as not acceptable. Report per-category results, not only the overall number.
- **No tuning on these scenarios.** If the Agent prompt is changed (e.g. to address finding 2), these 20 scenarios are no longer a fair test. Write a fresh held-out set for the final numbers.
- **Small n.** 20 scenarios from one course, and one model. Report counts alongside percentages.
- **Unreviewed content.** The 33 generated questions and 11 explanations have not been checked by a person.
  - Run `python eval/audit.py make`, fill `key_correct` / `supported`, then `python eval/audit.py score <file>`.
  - 2 questions are auto-flagged; t03q3 and t06q2 are not used in any scenario.

## Remaining evaluation work

1. Fill in the audit sheet and report key accuracy and support rates.
2. Optional: independent second annotation, using the existing tooling.
3. Optional: a held-out scenario set and a second model, to check sensitivity.
