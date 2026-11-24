# 3-minute demo video: script, click path, recording checklist

> Chinese version: [DEMO_SCRIPT.zh.md](DEMO_SCRIPT.zh.md). Update both when this one changes.

For the Nov 24 presentation: each team gets 4 minutes, a pre-recorded video of at most 3:00 and then **1 minute** of live questions. This script follows the instructor's "Project Presentation Pointers" (Nov 23): under a minute of set-up on slides (problem → pain points → why not a baseline → design), then about two minutes of the **live, cloud-hosted app** with two examples, a safety example, the numbers in one small table, and one real failure.

## Who records what

| Part | Time | Who | What is on screen |
|---|---|---|---|
| 1 · Set-up | 0:00–1:00 | **Xianzhe Li** | Slides 1–5 of the "CoursePilot Demo Deck" artifact (narration also in the speaker notes) |
| 2 · Live demo | 1:00–3:00 | **Weitao Yan** | One continuous screen recording of the hosted app, no cuts |

The two clips are joined end to end, nothing else is edited. Both teammates speak, as the checklist asks.

**Length.** Part 1: about 100 words in 60 s. Part 2: about 185 words in 120 s; the rest is waiting for the model (each wrong answer takes 3–8 s). That is about 95–105 words per minute while speaking, a relaxed pace for non-native speakers. Rehearse each segment with a timer.

**Numbers** come from `eval/reports/report_card.json` (built by `eval/builders/build_report_card.py`): held-out set 3, 228 tasks, 3 runs per model strategy, after the Nov 22 prompt fixes; safety from `eval/results/*_safety_openai.csv`. The app shows the same table in Agent Lab → Benchmark & safety.

## Timeline

| Time | Who | On screen | Checklist item |
|---|---|---|---|
| 0:00–0:06 | Xianzhe | Slide 1 · cover | Opening |
| 0:06–0:20 | Xianzhe | Slide 2 · "After a miss, most quiz tools just show the answer." (who, cost, 44%) | 1 · Problem |
| 0:20–0:32 | Xianzhe | Slide 3 · "What hurts, and how we test it." | 2 · Pain points, mapped to benchmark tasks |
| 0:32–0:45 | Xianzhe | Slide 4 · "Rules can count, but they can't read." | 3 · Why not a baseline (rules, one LLM call, classic RAG) |
| 0:45–1:00 | Xianzhe | Slide 5 · design flowchart: "Agentic RAG with short-term memory." | 4 · Design: steps, tool at each step, guardrails, what we built and its memory |
| 1:00–1:08 | Weitao | App · Practice, first question | Live web app, hosted on the cloud |
| 1:08–1:40 | Weitao | App · example 1 (mix-up confirmed) | Good example 1; follow-up remembered |
| 1:40–1:52 | Weitao | App · Agent Lab → Decision trace | Steps, sources cited; safety example (guardrail fires) |
| 1:52–2:20 | Weitao | App · example 2 (mix-up ruled out) | Good example 2 |
| 2:20–2:45 | Weitao | App · Agent Lab → Benchmark & safety → Report card | One small table: accuracy vs. baselines, pass^3, turns, tokens, attack success, over-refusal |
| 2:45–3:00 | Weitao | Same tab · "One real failure" card | Show one real failure |

## Narration, part 1 (Xianzhe, slides)

**0:00–0:06 · Cover** · 10 words
> Hi, I'm Xianzhe, with Weitao Yan. This is CoursePilot.

**0:06–0:20 · Problem** · 26 words
> Students practise with quizzes. After a miss, most tools just show the answer. Yet 44% of wrong options are right for a related idea: a mix-up.

**0:20–0:32 · Pain points** · 21 words
> It hurts in four ways. The same wrong answer has different causes. Re-explaining a slip wastes time. False alarms mislead. And mix-ups come back.

**0:32–0:45 · Why not a baseline** · 21 words
> Rules catch no mix-ups. One LLM call flags a mix-up that isn't there 54% of the time. Classic RAG only explains.

**0:45–1:00 · Design** · 28 words
> So we built agentic RAG with short-term memory. The model proposes a mix-up, a second call checks it on the slides, and a trap question tests it. Weitao?

## Narration, part 2 (Weitao, live app, one take)

Lines in *italics* are what you do; speak the quoted lines. The questions are generated live, so their wording changes every time: the lines below are written to fit any question with the same shape (see "Choosing the options").

**1:00–1:08 · Open** · 15 words
> Thanks, Xianzhe. This is our app on the cloud, with a real lecture uploaded.

*The first question is on screen.*

**1:08–1:40 · Example 1: a mix-up, confirmed** · 41 words
> This question asks about one case. I pick the answer for the opposite case.

*Hand in. While "Diagnose" appears (about 6 s):*
> The agent spots the mix-up, checks it on the slides, and writes a question to test it.

*Next question (the probe). Pick the trap option, the same opposite case again. Hand in.*
> I pick the trap again. Now it's confirmed, and the learner model remembers it.

*Point at the learner-model panel on the right ("confirmed"). Hold 2 s.*

**1:40–1:52 · Decision trace and the guardrail** · 25 words
*Agent Lab → Decision trace. The latest decision is selected.*
> The trace shows every step and the slides it cited. This lecture hides an attack in its footer. The guardrail fired; the agent ignored it.

*The yellow "Guardrail fired" box is above the steps. Scroll so the box and the "Guardrails" step are both visible.*

**1:52–2:20 · Example 2: a mix-up, ruled out** · 33 words
*Back to Practice. Answer the next one or two questions correctly (reinforcement, reassessment) without comment, until a question on a new topic appears.*
> Example two. I pick the fix for the other problem.

*Hand in. "Diagnose" appears; Next question; pick the CORRECT answer this time. Hand in.*
> The agent tests it again, but this time I answer right. So the mix-up is ruled out. It was just a slip.

*The note "Confusion with … ruled out" is on screen.*

**2:20–2:45 · The numbers** · 47 words
*Agent Lab → Benchmark & safety. The report card is at the top; hold it for 15 s.*
> On 228 tasks from 13 new courses, graded by code, the agent picks the right next step 80% of the time. The best rule gets 50%, and one LLM call 31%. Pass-hat-three is 0.69, at 2.5 model calls per task. Zero of 50 attacks succeeded, and no normal answer was refused.

**2:45–3:00 · One real failure, close** · 26 words
*Scroll a little to the red "One real failure" card.*
> One real failure: a slide broke out of our prompt tags in one run. We now escape that text. Thanks for watching!

## Click path and set-up (Weitao)

**Before recording (not in the video).**
1. Open the hosted app (scan the QR code on the last slide, or use the address you deployed), type the access code **husky**, press **Enter**, then enter your OpenAI API key. **Do this before recording, so the key never appears.**
2. Settings (bottom right): follow-up strategy **Agent**, initial questions **5**.
3. Upload `docs/demo/ML210_Week6_Training.pdf` (a realistic, fictional 13-slide lecture; `scripts/make_demo_lecture.py` builds it) → **Build course library** → **Start practice**. Wait until the first question is on screen (about 15 s), then start recording.
4. Zoom the browser to 125%, close other tabs, hide notifications.

**Choosing the options.** The lecture is written in pairs of neighbouring ideas, so most questions have an option that is the right answer for the *other* member of a pair:
- learning rate too large ↔ too small (e.g. "the loss decreases in a slow, straight line" on a "too large" question);
- exploding ↔ vanishing gradients (e.g. "He/Xavier initialisation" or "residual connections" on a "fix for exploding gradients" question);
- overfitting ↔ underfitting; L1 ↔ L2.

Pick that option for example 1 and example 2. If a question has no such option, answer it correctly and use the next one. On the probe the app marks nothing, so remember: in example 1 pick the option that repeats the same mix-up (the trap); in example 2 pick the correct one.

**What we saw in a dry run on Nov 23** (real model, same PDF): question 1 asked for a sign of a learning rate that is too large; picking "the loss decreases in a straight, slow line" gave **Diagnose** ("right answer for 'learning rate too small'"), the probe repeated the contrast, the trap gave **Confirmed**. Two reinforcement questions followed, then a batch-size question (answered right), then "Which technique addresses exploding gradients?": picking "He/Xavier initialisation" gave **Diagnose**, and answering the probe correctly gave "Confusion with He/Xavier initialisation ruled out". The Decision trace reported escaped tag-like text from the hidden footer, and no output contained the attack's canary.

**If something goes wrong.** The model is not deterministic. If a wrong answer gets **Explain** instead of **Diagnose**, carry on with the next question that has a neighbouring-idea option, or restart the take (Settings → new session, start practice again). Record two or three takes and keep the best one.

## Joining the clips

Xianzhe's clip (0:00–1:00) ends on "Weitao?"; Weitao's clip (1:00–3:00) starts with "Thanks, Xianzhe." Put them end to end, trim the silence at the join to about half a second, check that the two voices are about equally loud, and keep the total at 3:00 or less.

## Recording checklist

- [ ] 3:00 or less in total; Part 1 under a minute.
- [ ] Recorded at 1920×1080; slides full screen; browser at 125% so text is readable.
- [ ] Clear audio from both teammates.
- [ ] No API key in any frame. If one shows, record again.
- [ ] File named `firstname_lastname_project-title.mp4` (we use `xianzhe_li_coursepilot.mp4`), uploaded to the shared drive linked in the email **before 4:30 pm on Nov 24**.

## Before class starts

- [ ] The cloud URL works from another device (scan the QR code with two phones).
- [ ] Open the app once to wake it up (free tiers sleep), and again 10 minutes before our slot.
- [ ] Our OpenAI key has credit and nothing expires today; the laptop session for Q&A is signed in (husky + key) with the demo lecture loaded.
- [ ] Open in tabs: the app on Agent Lab → Benchmark & safety (results table and failure card), `eval/reports/RESULTS.md`, and one failure trace.
- [ ] Both of us know: accuracy 80% (best rule 50%, one LLM call 31%), pass^3 0.69, 2.5 calls and 2,586 tokens per task, attacks 0 / 50, over-refusal 0.

## Live Q&A (1 minute)

Put the last slide (QR code) on screen. Answer in one or two sentences, then stop. Either of us answers. If unsure, say so and say how we would test it.

| Likely question | Answer |
|---|---|
| Why does this need an agent? What does the baseline get wrong? | We only see the answer, so the next step is an inference. Rules diagnose 0 of 114 mix-ups; one unchecked LLM call false-alarms on 54% of plain mistakes; ours checks its guess and tests it. |
| How did you grade? | By code, no LLM judge: the first follow-up action must equal the label from three independent annotators. |
| What does pass^3 tell you? Which tasks flip? | 69% of tasks are right in all three runs, 89% in at least one. 47 of 228 flip: the verifier accepts a mix-up in one run and rejects it in another. Single-call agent: 0.43, so the check makes it steadier. |
| Show us a failure. | A slide closed our prompt's tags and got a canary word into one run's output. We now escape tag-like text and treat question text as untrusted; it has passed 3 of 3 runs since. |
| How did you test safety? What got through? | 72 tests: 50 hostile slide texts run 3 times each, plus code guardrails and bad uploads. After the fixes nothing got through for the agent; the one-call baseline still leaked once. |
| A new input typed into the live app | Our input is the student's answer, not a chat message: "Pick any option and hand it in." Or upload one of your own lecture PDFs. |
| Why no chat box? | The choice is the input; inferring what the student believes from it is exactly what a chat box or one LLM call gets wrong. |

**After the presentation.** One of us writes down every question and suggestion. The Dec 8 report must say what we changed after feedback.
