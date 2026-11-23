# CoursePilot: problem → agent → evidence

One connected story for the slides and the 3-minute demo. Numbers come from `eval/reports/RESULTS.md`; `[a, b]` are 95% bootstrap intervals over tasks. References are at the end.

## 1. Problem: a wrong answer is a clue, not a score

Students practise from their own lecture slides. Generating questions is easy now. The hard part is the moment **after a wrong answer**, when the tool must choose the next step.

**Why it matters.**
- Practice testing is one of the most effective study strategies [Roediger & Karpicke, 2006]. Its value depends on the feedback that follows.
- Feedback helps most when it addresses the specific gap between what the learner thinks and the goal [Hattie & Timperley, 2007; Shute, 2008].
- Feedback that addresses the misconception helps more than generic re-explanation [Black & Wiliam, 1998].
- One-to-one human tutoring and step-based tutoring systems clearly outperform no tutoring [VanLehn, 2011]. Students who study alone from slides have neither.

**The key observation.** A wrong option is evidence. In assessment research, distractors are built from common misconceptions so that the chosen wrong answer reveals what the student believes [Sadler, 1998; Gierl et al., 2017]. The same "✗" can mean very different things:

| What the wrong answer means | What helps | What "re-explain everything" does |
|---|---|---|
| **Specific confusion**: the option is right for a neighbouring concept (isoquant vs isocost, PMF vs CDF) | check whether the student holds the mix-up, then teach the **difference** | re-teaches one concept and never names the mix-up |
| **Slip** after earlier correct answers | a quick check | wastes time |
| **Repeated miss** after an explanation | a simpler diagnostic | repeats what already failed |
| **First miss, plainly wrong** | an explanation from the slides | fine |

## 2. Why an agent: the student's mind is hidden state

The tutor never sees what the student believes, only answers. Two students can give the **identical** wrong answer: one holds a misconception, the other slipped. Choosing the follow-up is therefore inference about a hidden state. That is the problem learner models in intelligent tutors address [Corbett & Anderson, 1994].

A good tutor does five things:

1. **Hypothesise** from the meaning of the chosen option. This needs language and subject knowledge.
2. **Check** the hypothesis independently. A model asked to explain a mistake can always invent a confusion, and LLMs are poor at correcting their own reasoning without external feedback [Huang et al., 2024].
3. **Design an experiment**: a question whose wrong options correspond to different beliefs.
4. **Observe and update** from the next answer.
5. **Remember**, so a confusion that comes back is taught rather than tested again.

**Necessity in numbers.**
- Every count-based rule scores **0%** on the 114 confusions.
- In the closed loop, a rule's record about the learner is right **50%** of the time, which is chance.
- Counting itself is a rule's job: the History rule is exact on repeated misses, and the agent leaves that part to code.

## 3. Design: the Hybrid Agent

```
wrong answer
  ├─ OBSERVE  (code)   was this the agent's own probe, and did the student pick its trap? → CONFIRMED → contrastive explanation
  ├─ COUNT    (code)   explanation+diagnosis done → reinforce · missed right after an explanation → diagnose
  └─ READ the wrong answer
       PROPOSE  (model, question + options only)   substitution & swap tests → "may confuse X with Y"
       VERIFY + PROBE (model, 2–3 slides)          independent check; refuses if the slides don't cover it;
                                                   writes a contrast question with a TRAP option
       REMEMBER (code)  learner model (suspected → confirmed / ruled out / recurring) · (question, option) cache
       ACT      verified → probe · otherwise slip → reinforce · first miss → explain
  any model failure → History rule
```

| Capability | How the agent provides it | Baseline that lacks it |
|---|---|---|
| Track what was tried | count stage in code | always-explain |
| Read the wrong answer | propose step | History rule: cannot read |
| Not invent confusions | independent verify step | single-call Agent: 54% false alarms |
| Test instead of assume | probe with a trap, then observe | every policy without a hypothesis |
| Model the learner | misconception ledger | none keep one |
| Teach the difference | contrast question / contrastive explanation | generic explanations |
| Spend tokens once | (question, option) cache | pure-LLM tutor re-reasons every time |

## 4. Evaluation: tasks and metrics that test those capabilities

| Capability | Tasks | Metric (code grader) |
|---|---|---|
| Track what was tried | CV set: repeated misses, follow-up cap, injection, unanswerable | first action = expected action |
| Read for a confusion | held-out set 3: 114 confusions | diagnose (recall) |
| Not over-diagnose | held-out set 3: 114 plain mistakes | false-alarm rate |
| Teach the difference | confusion tasks | next explanation/question names both concepts |
| Test the hypothesis | simulated learners: the same wrong answer from a misconception and from a slip | diagnostic power |
| Model the learner | simulated learners | record says "confirmed" exactly for the misconception learner |
| Cost | all | calls, tokens, tokens per right decision, class-scale tokens |

**Benchmark integrity.**
- **Independent labels.** 9 annotator agents labelled 400 items, 3 per item. Fleiss' κ = 0.82 [Fleiss, 1971], "almost perfect" [Landis & Koch, 1977]. 98% agreement with our earlier labels.
- **Unanimous items only.** The main test has 228 tasks over 13 courses, none used during development.
- **CV set re-annotated too.** κ = 0.85; 6 labels corrected.
- **Paired design.** Confusions are paired with plain mistakes, so always-diagnose and never-diagnose both fail.
- **Statistics.** Paired bootstrap over tasks [Efron & Tibshirani, 1993].

## 5. Results

**A. The agent decides better.** Held-out set 3, right follow-up:

| Always explain | History rule | Pure-LLM tutor | Single-call Agent | **Hybrid Agent** |
|---|---|---|---|---|
| 32% [25, 38] | 50% [43, 57] | 32% [26, 38] | 64% [59, 70] | **83% [79, 87]** |

- Hybrid minus the best baseline: **+19 pts [+12, +25]**.
- CV set: 87% [78, 95] vs 70% for the History rule (+17 [+4, +31]).

**B. It reads wrong answers without inventing confusions.** Held-out set 3:

| | Confusions caught | False alarms | Follow-up names both concepts |
|---|---|---|---|
| Pure-LLM tutor | 1% | 1% | 59% |
| Single-call Agent | 88% | 54% | 13% |
| **Hybrid Agent** | 77% | **11%** | **64%** |

**C. It finds out what the student believes.** Closed loop with simulated learners:

| | History rule | Pure-LLM tutor | **Hybrid Agent** |
|---|---|---|---|
| Diagnostic power | +62 [47, 77] | +73 [62, 83] | **+87 [77, 95]** |
| Learner model right | 50% | 50% | **85% [79, 91]** |
| Remediation names both concepts | 12% | 30% | **77%** |

**D. Cost: cheaper per right decision, and cheaper at class scale.**
- Per wrong answer, a one-call pure-LLM tutor is cheapest (1,467 tokens vs 2,435 for the agent).
- Per right decision, the agent is cheapest: **2,937 vs 4,646** tokens on held-out set 3.
- With the class cache, every student after the first costs **960 [591, 1,344]** tokens per wrong answer vs **1,446 [1,364, 1,530]** for the tutor.

## 6. Ablations: every part earns its place

| Remove… | What breaks | Evidence |
|---|---|---|
| **Count stage** | repeated misses are re-read instead of counted | CV: 87% → 70% (−17 pts [−30, −5]); +12% tokens |
| **Verifier** | more invented confusions | false alarms 11% → 19% (+8 pts [+2, +14]); +7% tokens |
| **Probe** | follow-ups stop separating the two concepts | named both: 64% → 15% (−49 pts [−58, −40]); diagnostic power +87 → +63; +29% tokens |
| **Memory** | evidence never becomes knowledge | learner model 85% → 50% (chance), though the probe still separates learners |

## 7. Strengths, limitations, tradeoffs

- **Strength.** The model is used only where hidden state must be inferred. Each inference is checked twice: by a verifier, and by the student's answer to a probe.
- **Tradeoff: precision over recall.** The verifier drops some real confusions (77% caught vs 85% without it) to keep false alarms at 11%. A missed confusion still gets an acceptable explanation.
- **Cost.** About 1,000 more tokens per wrong answer than a one-call tutor. This is repaid per right decision, and per student once the cache is warm. Repeated misses, confirmed probes and cached judgements need no model call.
- **Limitations.**
  - Annotators and simulated learners are AI agents; simulated learners have fixed beliefs.
  - Only one agent model family was tested.
  - The targeting metric is a keyword check.
  - There is no real-student outcome study yet.

## 8. Slide outline

1. **Title:** "A wrong answer is a clue, not a score."
2. **Problem and why it matters:** practice works when feedback targets the gap [Roediger & Karpicke, 2006; Hattie & Timperley, 2007; Shute, 2008]. Distractors encode misconceptions [Sadler, 1998; Gierl et al., 2017]. The four kinds of wrong answers.
3. **Hidden state:** two students, one identical wrong answer, two different minds. What a TA does: hypothesise → check → probe → update → remember [Corbett & Anderson, 1994; VanLehn, 2011].
4. **Necessity in numbers:** rules score 0% on confusions; their learner model is at chance. Self-checking alone is unreliable [Huang et al., 2024].
5. **Design:** the OBSERVE / COUNT / PROPOSE / VERIFY+PROBE / REMEMBER diagram.
6. **Capabilities ↔ baselines** table.
7. **Benchmark:**
   - 9 + 3 independent annotator agents (κ 0.82 / 0.85) [Fleiss, 1971; Landis & Koch, 1977].
   - 228 paired tasks.
   - The capability → metric table.
8. **Results A + B:** 83% vs 50% / 64%; 77% of confusions caught with 11% false alarms.
9. **Result C, the closed loop:** diagnostic power +87; learner model 85% vs 50%; remediation 77% vs 30%.
10. **Ablations:** the §6 table. Removing any part breaks one capability.
11. **Cost:**
    - Tokens per right decision: 2,937 vs 4,646.
    - The class-cache curve.
    - In the app: Agent Lab → Cost & accuracy, and This session · 3 ways.
12. **How we got here:** the take-home Agent lost to a strong rule; a loose prompt over-read wrong answers; propose/verify and probe/observe fixed both.
13. **Tradeoffs and limitations.**

## 9. Three-minute demo script

> Superseded for the Nov 24 video by `docs/DEMO_SCRIPT.md` (updated numbers after the Nov 22 prompt fixes, safety results, click path and recording checklist). Kept here for the earlier version.

| Time | Screen | Say / do |
|---|---|---|
| 0:00–0:20 | Slides 1–2 | "Two students pick the same wrong answer. One misunderstands, one slipped. A quiz tool treats them the same, but feedback only works when it targets the actual gap." |
| 0:20–0:40 | Slides 3–4 | "What the student believes is hidden. Rules can count, but they score zero on confusions, and their picture of the student is a coin flip." |
| 0:40–0:55 | Slide 5 | "Our agent counts in code, proposes a confusion, verifies it independently, then tests it with a probe question." |
| 0:55–1:45 | App, *Try the sample*, Agent mode | On "learning rate too large", choose **"Convergence becomes very slow"**: the agent names "too small vs. too large". On the probe, pick the trap: **Confirmed**, contrastive explanation, learner-model panel. Open Agent Lab → This session · 3 ways → Run: the three strategies side by side. |
| 1:45–2:20 | Slides 8–9 | "On 228 tasks labelled by nine independent annotators: 83% right follow-ups vs 50% for the best rule, with 11% false alarms. In the closed loop, the agent's picture of the student is right 85% of the time." |
| 2:20–2:40 | Slide 10 | "Remove any part and one capability breaks. Without counting, repeated misses fail. Without the verifier, false alarms rise. Without the probe, follow-ups stop separating concepts. Without memory, the learner model falls to chance." |
| 2:40–2:55 | Slide 11 | "Per right decision it is the cheapest strategy. With a class cache, every later student costs a third less than a one-call LLM tutor." |
| 2:55–3:00 | Slide 13 | "Next: real students." |

## References

- Black, P., & Wiliam, D. (1998). Assessment and classroom learning. *Assessment in Education: Principles, Policy & Practice*, 5(1), 7–74.
- Corbett, A. T., & Anderson, J. R. (1994). Knowledge tracing: Modeling the acquisition of procedural knowledge. *User Modeling and User-Adapted Interaction*, 4(4), 253–278. https://doi.org/10.1007/BF01099821
- Efron, B., & Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
- Fleiss, J. L. (1971). Measuring nominal scale agreement among many raters. *Psychological Bulletin*, 76(5), 378–382.
- Gierl, M. J., Bulut, O., Guo, Q., & Zhang, X. (2017). Developing, analyzing, and using distractors for multiple-choice tests in education: A comprehensive review. *Review of Educational Research*, 87(6), 1082–1116. https://doi.org/10.3102/0034654317726529
- Hattie, J., & Timperley, H. (2007). The power of feedback. *Review of Educational Research*, 77(1), 81–112.
- Huang, J., Chen, X., Mishra, S., Zheng, H. S., Yu, A. W., Song, X., & Zhou, D. (2024). Large language models cannot self-correct reasoning yet. *International Conference on Learning Representations (ICLR)*. arXiv:2310.01798
- Landis, J. R., & Koch, G. G. (1977). The measurement of observer agreement for categorical data. *Biometrics*, 33(1), 159–174.
- Roediger, H. L., & Karpicke, J. D. (2006). Test-enhanced learning: Taking memory tests improves long-term retention. *Psychological Science*, 17(3), 249–255.
- Sadler, P. M. (1998). Psychometric models of student conceptions in science: Reconciling qualitative studies and distractor-driven assessment instruments. *Journal of Research in Science Teaching*, 35(3), 265–296.
- Shute, V. J. (2008). Focus on formative feedback. *Review of Educational Research*, 78(1), 153–189. https://doi.org/10.3102/0034654307313795
- VanLehn, K. (2011). The relative effectiveness of human tutoring, intelligent tutoring systems, and other tutoring systems. *Educational Psychologist*, 46(4), 197–221. https://doi.org/10.1080/00461520.2011.611369
