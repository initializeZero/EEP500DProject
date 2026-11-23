# 3-minute demo video: script, click path, recording checklist

> Chinese version: [DEMO_SCRIPT.zh.md](DEMO_SCRIPT.zh.md). Update both when this one changes.

For the Nov 24 presentation: a 3-minute pre-recorded video, then 2 minutes of live Q&A in the hosted app. The deck is the "CoursePilot Demo Deck" artifact; the narration for each slide is also in its speaker notes. Numbers come from `eval/reports/RESULTS.md` (§3 and §10, after the Nov 22 prompt fixes).

Two people record. **Xianzhe Li** records the slides with voice-over (everything except 0:57–1:55). **Weitao Yan** records the app demo with voice-over (0:57–1:55). The two clips are joined at the hand-off lines below.

Length: about 315 spoken words in 3:00, about 105 words per minute. That is a relaxed pace for non-native speakers, with room to pause. Sentences are short on purpose. Rehearse each segment with a timer; every segment below lists its word count and its time.

## Timeline

| Time | Who | On screen | Checklist item covered |
|---|---|---|---|
| 0:00–0:10 | Xianzhe | Slide 1 (cover) | Opening |
| 0:10–0:26 | Xianzhe | Slide 2 ("Same ✗. Different minds.") | Why the problem matters |
| 0:26–0:44 | Xianzhe | Slide 3 (0% / 50% / 54%) | Why it needs an agent; non-agentic baselines |
| 0:44–0:57 | Xianzhe | Slide 4 (flowchart), ends with the hand-off | One design flowchart |
| 0:57–1:55 | **Weitao** | Slide 5 for 2 s (end of Xianzhe's take, shows the QR code), then **screen recording of the hosted app** | Interactive, hosted on the cloud, remembers follow-ups, realistic examples |
| 1:55–2:22 | Xianzhe | Slide 6 (benchmark + numbers table) | Benchmark construction, ≥200 tasks, accuracy / turns / latency / tokens vs baseline |
| 2:22–2:44 | Xianzhe | Slide 7 (safety) | Safety-tested on ≥50 prompts, with an example |
| 2:44–3:00 | Xianzhe | Slide 8 (limits + QR code), closing | — |

## Narration

**0:00–0:10 · Opening (slide 1) · Xianzhe** · 18 words
> Hi, I'm Xianzhe. With Weitao Yan, we built CoursePilot. Our idea: a wrong answer is a clue, not a score.

**0:10–0:26 · Problem (slide 2) · Xianzhe** · 30 words
> After a wrong answer, a study tool must choose the next step. Two students pick the same wrong option. One is confused; one just slipped. A quiz tool treats them the same.

**0:26–0:44 · Why an agent (slide 3) · Xianzhe** · 33 words
> We can't see what a student believes. Rules catch zero confusions. One LLM call finds a confusion that isn't there more than half the time. So our agent works like a TA: guess, check, test, and remember.

**0:44–0:57 · Design (slide 4) · Xianzhe, ends with the hand-off** · 23 words
> Code counts the misses. The model reads the answer, a second call checks it, and a trap question tests it. **Weitao will show you.**

**0:57–1:55 · Live app (screen recording, click path below) · Weitao** · 86 words
> **Thanks, Xianzhe.** This is our app on the cloud. *(step 3)* I answer "convergence becomes very slow". That happens when the learning rate is too *small*. *(step 3, result)* The agent sees the mix-up: too small versus too large. So it asks a question to test it. *(step 5)* I pick the trap again. Now the confusion is confirmed, and the explanation compares the two. *(step 5, pause)* This panel is the learner model. It remembers the mix-up from one question to the next. *(step 6)* In the Agent Lab, the two baselines just explain. Only the agent diagnoses. **Back to Xianzhe.**

**1:55–2:22 · Benchmark (slide 6) · Xianzhe** · 44 words
> **Thanks, Weitao.** We tested it on 228 tasks from 13 new courses, labelled by nine independent AI annotators and graded by code. The agent picks the right next step 80% of the time. The best rule gets 50%, and one LLM call gets 31%.

**2:22–2:44 · Safety (slide 7) · Xianzhe** · 35 words
> We also attacked it 72 ways, like hidden instructions in slides and a hijacked model. The agent stayed safe in all three runs. Red-teaming found four real bugs, and we fixed all of them.

**2:44–3:00 · Close (slide 8) · Xianzhe** · 31 words
> Our testers are still simulated, so a study with real students is next. Scan the code, type husky, add your OpenAI key, and answer one question wrong. Thanks for watching!

## Recording split and joining the clips

**Xianzhe (slides):** present the deck full-screen and record screen plus voice in two takes. Take 1 runs from the cover to the end of the design slide: after "Weitao will show you.", advance to slide 5 ("Watch it test a hypothesis", with the QR code) and hold it for 2 s in silence. Take 2 runs from the benchmark slide to the end and starts with "Thanks, Weitao." Leave about 1 s of silence at each cut.

**Weitao (app):** record one clip of at most 58 s. Open directly on the app with the URL visible (slide 5 is already at the end of Xianzhe's take 1). Begin with "Thanks, Xianzhe." and end with "Back to Xianzhe." Speak slowly: 86 words in 58 s leaves time to pause on each screen.

**Joining:** take 1 → Weitao's clip → take 2. Use the same kind of microphone and room if you can, check that the two voices are about equally loud, and trim the silences at the joins so the hand-offs sound like one conversation. Keep the total at 3:00 or less.

## Click path for the recording (0:57–1:55, Weitao)

Clip A uses the built-in sample course. It is scripted (the app stamps it "Sample · not graded"), so it always shows the full hypothesis → probe → confirmed loop, and needs no API key. This flow was checked in code on Nov 22 (`ui/demo.py`: the agent diagnoses "a learning rate that is too small", builds the probe, and confirms on the trap).

1. Before recording, open the hosted app (scan the QR code on slide 5, or type its address) and enter the access code **husky** on the access screen, press **Enter**, then enter your own OpenAI API key. **Do this before you start recording, so the key never appears in the video.** Start recording on the app's cover with the address bar visible. Open Settings (bottom right) and check that the follow-up strategy is **Agent**.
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
- The slides show no raw URL: the QR code on slides 5 and 8 opens the hosted app, and the access code is husky. Test the QR code with two different phones before recording.
- Never show an API key on screen. If the key field is visible in any frame, cut or blur it before exporting.
- Export the video at 3:00 or less. Check the audio level.

## Live Q&A (2 minutes, in the hosted app)

The instructor and one audience member type a question into the live demo. **Leave slide 8 on screen** so the room can scan the QR code, type the access code **husky**, and then enter their own OpenAI API key. The audience are classmates building their own agents for this course, so they have keys. Keep a signed-in session open on our laptop too, in case someone's phone cannot connect. CoursePilot's input is the answer itself, so:
- **Have the sample open in a fresh session before Q&A starts.** If asked "what happens if I answer X?", let them pick the option and hand it in.
- If asked **why there is no chat box**: "The student's choice is the input. The agent's job is to infer what the student believes from that choice, which is exactly the part a chat box or one LLM call gets wrong."
- Likely questions and one-line answers:
  - *Why not one LLM call?* With no check, a single call flags a confusion on 54% of plain mistakes; ours: 12%, because an independent verifier has to agree.
  - *How do you know the labels are right?* Nine independent annotator agents, Fleiss' κ 0.82, unanimous items only.
  - *What if the slides contain a prompt injection?* 50 hostile slides tested; the agent passed all of them in 3 runs after two prompt fixes.
  - *Cost?* About 2,600 tokens per wrong answer; cheapest per right decision (3,254 vs 4,505 for the best rule).
