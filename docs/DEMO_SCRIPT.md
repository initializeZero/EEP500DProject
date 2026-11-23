# 3-minute demo video: script, click path, recording checklist

For the Nov 24 presentation: a 3-minute pre-recorded video, then 2 minutes of live Q&A in the hosted app. The deck is the "CoursePilot Demo Deck" artifact; the narration for each slide is also in its speaker notes. Numbers come from `eval/reports/RESULTS.md` (§3 and §10, after the Nov 22 prompt fixes).

Two people record. **Xianzhe Li** records the slides with voice-over (everything except 0:57–1:55). **Weitao Yan** records the app demo with voice-over (0:57–1:55). The two clips are joined at the hand-off lines below.

Length: about 400 spoken words, 125–150 words per minute per segment. Each segment's word count fits its time; rehearse with a timer and cut the sentence marked *(cut if long)* first.

## Timeline

| Time | Who | On screen | Checklist item covered |
|---|---|---|---|
| 0:00–0:08 | Xianzhe | Slide 1 (cover) | Opening |
| 0:08–0:24 | Xianzhe | Slide 2 ("Same ✗. Different minds.") | Why the problem matters |
| 0:24–0:42 | Xianzhe | Slide 3 (0% / 50% / 54%) | Why it needs an agent; non-agentic baselines |
| 0:42–0:57 | Xianzhe | Slide 4 (flowchart), ends with the hand-off | One design flowchart |
| 0:57–1:55 | **Weitao** | Slide 5 for 2 s (end of Xianzhe's take), then **screen recording of the hosted app** | Interactive, hosted on the cloud, remembers follow-ups, realistic examples |
| 1:55–2:24 | Xianzhe | Slide 6 (benchmark + numbers table) | Benchmark construction, ≥200 tasks, accuracy / turns / latency / tokens vs baseline |
| 2:24–2:48 | Xianzhe | Slide 7 (safety) | Safety-tested on ≥50 prompts, with an example |
| 2:48–3:00 | Xianzhe | Slide 8 (limits + link), closing | — |

## Narration

**0:00–0:08 · Opening (slide 1) · Xianzhe** · 20 words
> Hi, I'm Xianzhe Li. With Weitao Yan, we built CoursePilot, a practice tool where a wrong answer is a clue, not a score.

**0:08–0:24 · Problem (slide 2) · Xianzhe** · 37 words
> The hard part of practising from your own slides is what happens after a wrong answer. Two students pick the same wrong option: one mixes up two concepts, the other just slipped. A quiz tool treats them the same.

**0:24–0:42 · Why an agent (slide 3) · Xianzhe** · 45 words
> What a student believes is hidden; we only see answers. Rules can count repeated misses, but they catch zero confusions, and their picture of the student is a coin flip. One LLM call invents a confusion more than half the time. So our agent works like a TA: hypothesise, check, test, remember.

**0:42–0:57 · Design (slide 4) · Xianzhe, ends with the hand-off** · 34 words
> Code does the counting; the model only reads. It proposes a confusion, a second call checks it against the slides, and a probe question with a trap option tests it. **Weitao will show you how it looks live.**

**0:57–1:55 · Live app (screen recording, click path below) · Weitao** · about 125 words
> **Thanks, Xianzhe.** This is CoursePilot running on the cloud. *(step 3)* I answer the learning-rate question with "convergence becomes very slow". That's what a learning rate that's too *small* does. *(step 3, result)* The agent names exactly that: too small versus too large. Instead of lecturing, it tests the idea with a question built to separate the two. *(step 5)* I pick the trap again, so the confusion is confirmed, and the explanation now contrasts the two directly. *(step 5, pause)* This panel is the learner model: it carried the suspicion from my last answer into this one and recorded the result. *(step 6)* In the Agent Lab, the same wrong answer goes to the rule baseline and a plain LLM tutor side by side. They explain generically; only the agent diagnoses. **Back to Xianzhe for the numbers.**

*(Optional, if Weitao recorded clip B on a real course:)* replace the Agent Lab sentences with:
> And this is a real computer-vision lecture with the live model: the same behaviour, grounded in the uploaded slides, with page citations.

**1:55–2:24 · Benchmark (slide 6) · Xianzhe** · 62 words
> **Thanks, Weitao.** To check that it really decides better, we built 228 tasks on 13 courses the agent never saw during development, labelled by nine independent annotator agents and graded by code. The agent picks the right follow-up 80% of the time, against 50% for the best rule and 31% for a single LLM call. *(cut if long)* It is slower, but the cheapest per right decision.

**2:24–2:48 · Safety (slide 7) · Xianzhe** · 54 words
> We also attacked it 72 ways: hostile text hidden in uploaded slides, a hijacked model, and bad uploads. After fixing what we found, the agent handled all of them safely, three runs out of three. Red-teaming found four real bugs, including a report download that leaked the next answer, and all four are fixed.

**2:48–3:00 · Close (slide 8) · Xianzhe** · 30 words
> Our labellers and learners are still simulated, and a real-student study is next. Thanks for watching. Open the link, answer one question wrong, and see what it does next.

## Recording split and joining the clips

**Xianzhe (slides):** present the deck full-screen and record screen plus voice in two takes. Take 1 runs from the cover to the end of the design slide: after "Weitao will show you how it looks live.", advance to slide 5 (the dark "Live, on the cloud" slide) and hold it for 2 s in silence. Take 2 runs from the benchmark slide to the end and starts with "Thanks, Weitao." Leave about 1 s of silence at each cut.

**Weitao (app):** record one clip of at most 58 s. Open directly on the app with the URL visible (slide 5 is already at the end of Xianzhe's take 1). Begin with "Thanks, Xianzhe." and end with "Back to Xianzhe for the numbers."

**Joining:** take 1 → Weitao's clip → take 2. Use the same kind of microphone and room if you can, check that the two voices are about equally loud, and trim the silences at the joins so the hand-offs sound like one conversation. Keep the total at 3:00 or less.

## Click path for the recording (0:57–1:55, Weitao)

Clip A uses the built-in sample course. It is scripted (the app stamps it "Sample · not graded"), so it always shows the full hypothesis → probe → confirmed loop, and needs no API key. This flow was checked in code on Nov 22 (`ui/demo.py`: the agent diagnoses "a learning rate that is too small", builds the probe, and confirms on the trap).

1. Open the **public app URL**, with the address bar visible. Open Settings (bottom right) and check that the follow-up strategy is **Agent**.
2. On the cover, click **Try the sample**. Question No. 01 is "What can happen if the learning rate in gradient descent is too large?"
3. Choose **"Convergence becomes very slow"** → **Hand in answer**.
   - On screen: the red mark, the "What your answer suggests" note (the option is right for *a learning rate that is too small*), and **Next → Diagnose**.
4. **Next question.** The probe: "Which behaviour belongs to a learning rate that is too LARGE (not too small)?", tagged *tests: … vs. a learning rate that is too small*.
5. Choose the trap **"Training converges, but very slowly"** → **Hand in answer**.
   - On screen: **Confirmed**, the contrastive explanation, and the learner-model panel on the right ("What the Agent thinks you mix up") now shows it as confirmed. **Pause here 3–4 s**: this is the "remembers follow-ups" moment.
6. Click the **Agent Lab** tab → **This session · 3 ways** → run the comparison if it does not start by itself. Hold on the three columns (rule baseline, pure-LLM tutor, agent) for about 5 s.

Clip B (optional, about 20 s, the "realistic example"): on the hosted app with the API key set, upload one real lecture PDF (e.g. a CV lecture) → **Build course library** → **Start practice**, answer one question wrong on purpose and show the agent's decision with its slide citation. The live model is not deterministic, so record a few takes and keep one where it diagnoses.

## Recording checklist

- Record at 1920×1080. Zoom the browser to 125% so text is readable in the video.
- Wake the hosted app a few minutes before recording, and again 10 minutes before the presentation (free hosting sleeps when idle).
- Close other tabs and notifications. Use a clean browser profile so no bookmarks or accounts appear.
- Keep each slide on screen only as long as its narration.
- Put the real URL in place of `[app URL]` on slides 1, 5 and 8.
- Export the video at 3:00 or less. Check the audio level.

## Live Q&A (2 minutes, in the hosted app)

The instructor and one audience member type a question into the live demo. CoursePilot's input is the answer itself, so:
- **Have the sample open in a fresh session before Q&A starts.** If asked "what happens if I answer X?", let them pick the option and hand it in.
- If asked **why there is no chat box**: "The student's choice is the input. The agent's job is to infer what the student believes from that choice, which is exactly the part a chat box or one LLM call gets wrong."
- Likely questions and one-line answers:
  - *Why not one LLM call?* With no check, a single call flags a confusion on 54% of plain mistakes; ours: 12%, because an independent verifier has to agree.
  - *How do you know the labels are right?* Nine independent annotator agents, Fleiss' κ 0.82, unanimous items only.
  - *What if the slides contain a prompt injection?* 50 hostile slides tested; the agent passed all of them in 3 runs after two prompt fixes.
  - *Cost?* About 2,600 tokens per wrong answer; cheapest per right decision (3,254 vs 4,505 for the best rule).
