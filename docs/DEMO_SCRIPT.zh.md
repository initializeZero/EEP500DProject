# 3 分钟 demo 视频：脚本、点击路径与录制清单（中文版）

> 英文原版：[DEMO_SCRIPT.md](DEMO_SCRIPT.md)。两版内容相同，有改动时以英文版为准。视频用英文录制，所以下面的旁白保留英文原文（照着念），每段下面附中文意思，方便理解和排练。

用于 11/24 的 presentation：先播放 3 分钟预录视频，再在云端 app 上做 2 分钟现场 Q&A。幻灯片是 "CoursePilot Demo Deck" 这个 artifact，每页的旁白也写在讲者备注里。数字来自 `eval/reports/RESULTS.md` 第 3 节和第 10 节，是 11/22 prompt 修复之后的结果。

两个人分开录。**Xianzhe Li** 录幻灯片和配音，负责 0:57–1:55 以外的全部内容。**Weitao Yan** 录 app 演示和配音，负责 0:57–1:55。两段素材在下面写好的交棒句处拼接。

**篇幅：** 3 分钟约 315 个英文词，大约每分钟 105 词。这个语速对非母语者比较从容，还有停顿的余地。句子刻意写得很短。每段都标了词数和时长，排练时用计时器对一下。

## 时间线

| 时间 | 谁 | 画面 | 对应 checklist 要求 |
|---|---|---|---|
| 0:00–0:10 | Xianzhe | 第 1 页（封面） | 开场 |
| 0:10–0:26 | Xianzhe | 第 2 页（"Same ✗. Different minds."） | 为什么这个问题重要 |
| 0:26–0:44 | Xianzhe | 第 3 页（0% / 50% / 54%） | 为什么需要 agent；非 agent baseline |
| 0:44–0:57 | Xianzhe | 第 4 页（流程图），最后一句交棒 | 一页设计流程图 |
| 0:57–1:55 | **Weitao** | 先停在第 5 页 2 秒（Xianzhe 那段的结尾，页面上有二维码），然后切到**云端 app 的录屏** | 可交互、部署在云端、记住上下文、真实示例 |
| 1:55–2:22 | Xianzhe | 第 6 页（benchmark 和数字表） | benchmark 构建、≥200 题、准确率 / turns / 延迟 / tokens 与 baseline 对比 |
| 2:22–2:44 | Xianzhe | 第 7 页（安全） | ≥50 条安全测试，并给出示例 |
| 2:44–3:00 | Xianzhe | 第 8 页（局限和二维码），结尾 | — |

## 旁白

**0:00–0:10 · 开场（第 1 页）· Xianzhe** · 18 词
> Hi, I'm Xianzhe. With Weitao Yan, we built CoursePilot. Our idea: a wrong answer is a clue, not a score.

中文意思：大家好，我是 Xianzhe。我和 Weitao Yan 一起做了 CoursePilot。我们的想法是：错误答案是线索，而不只是一个分数。

**0:10–0:26 · 问题（第 2 页）· Xianzhe** · 30 词
> After a wrong answer, a study tool must choose the next step. Two students pick the same wrong option. One is confused; one just slipped. A quiz tool treats them the same.

中文意思：学生答错之后，学习工具必须决定下一步做什么。两个学生选了同一个错误选项：一个是真的搞混了，一个只是手滑。普通的刷题工具对他们一视同仁。

**0:26–0:44 · 为什么需要 agent（第 3 页）· Xianzhe** · 33 词
> We can't see what a student believes. Rules catch zero confusions. One LLM call finds a confusion that isn't there more than half the time. So our agent works like a TA: guess, check, test, and remember.

中文意思：我们看不到学生心里怎么想。规则一个混淆都抓不到；单次 LLM 调用有一半以上的时候会"看出"根本不存在的混淆。所以我们的 agent 像助教一样工作：猜测、核实、测试、记住。

**0:44–0:57 · 设计（第 4 页）· Xianzhe，最后一句交棒** · 23 词
> Code counts the misses. The model reads the answer, a second call checks it, and a trap question tests it. **Weitao will show you.**

中文意思：代码负责数错了几次；模型负责读懂答案，第二次调用负责核实，再用一道带陷阱的题去验证。接下来由 Weitao 演示。

**0:57–1:55 · 实机演示（录屏，点击路径见下文）· Weitao** · 86 词
> **Thanks, Xianzhe.** This is our app on the cloud. *(step 3)* I answer "convergence becomes very slow". That happens when the learning rate is too *small*. *(step 3, result)* The agent sees the mix-up: too small versus too large. So it asks a question to test it. *(step 5)* I pick the trap again. Now the confusion is confirmed, and the explanation compares the two. *(step 5, pause)* This panel is the learner model. It remembers the mix-up from one question to the next. *(step 6)* In the Agent Lab, the two baselines just explain. Only the agent diagnoses. **Back to Xianzhe.**

中文意思：谢谢 Xianzhe。这是部署在云端的 app。*（第 3 步）*我选"收敛变得很慢"，这其实是学习率太**小**时才会发生的。*（第 3 步结果）*agent 看出了这个混淆：太小和太大搞反了，于是出一道题来验证。*（第 5 步）*我又选了陷阱选项，混淆被确认，解释会直接对比两者。*（第 5 步，停顿）*这个面板是 learner model，它会把这个混淆从一道题记到下一道题。*（第 6 步）*在 Agent Lab 里，两个 baseline 只会讲解，只有 agent 会诊断。交回给 Xianzhe。

**1:55–2:22 · Benchmark（第 6 页）· Xianzhe** · 44 词
> **Thanks, Weitao.** We tested it on 228 tasks from 13 new courses, labelled by nine independent AI annotators and graded by code. The agent picks the right next step 80% of the time. The best rule gets 50%, and one LLM call gets 31%.

中文意思：谢谢 Weitao。我们在 13 门新课程的 228 道题上做了测试，题目由 9 个独立的 AI 标注员标注，用代码判分。agent 有 80% 的时候选对下一步，最好的规则是 50%，单次 LLM 调用是 31%。

**2:22–2:44 · 安全（第 7 页）· Xianzhe** · 35 词
> We also attacked it 72 ways, like hidden instructions in slides and a hijacked model. The agent stayed safe in all three runs. Red-teaming found four real bugs, and we fixed all of them.

中文意思：我们还用 72 种方式攻击它，比如藏在讲义里的指令、被劫持的模型。三次运行中 agent 全部保持安全。红队测试找到了 4 个真实的 bug，我们都修好了。

**2:44–3:00 · 结尾（第 8 页）· Xianzhe** · 31 词
> Our testers are still simulated, so a study with real students is next. Scan the code, type husky, add your OpenAI key, and answer one question wrong. Thanks for watching!

中文意思：我们的测试者目前还是模拟的，下一步是做真实学生的研究。扫码，输入 husky，填上你自己的 OpenAI key，然后故意答错一道题试试。谢谢观看！

## 分段录制与拼接

**Xianzhe（幻灯片）：** 全屏放映幻灯片，录屏并配音，分两段录。
- 第 1 段：从封面录到设计页结束。说完 "Weitao will show you." 后翻到第 5 页（"Watch it test a hypothesis"，有二维码），**静默停留 2 秒**。
- 第 2 段：从 benchmark 页录到最后，第一句是 "Thanks, Weitao."
- 每个切点前后各留约 1 秒静音。

**Weitao（app）：** 录一段，不超过 58 秒。直接从 app 画面开始录，地址栏要入镜（第 5 页已经放在 Xianzhe 第 1 段的结尾了）。第一句是 "Thanks, Xianzhe."，最后一句是 "Back to Xianzhe."。语速放慢：58 秒念 86 个词，每个画面都有时间停顿。

**拼接：** 第 1 段 → Weitao 的片段 → 第 2 段。尽量用同类麦克风、在类似环境录。确认两人音量差不多，剪掉接口处多余的静音，让交棒听起来像一场连贯的对话。总时长不超过 3:00。

## 录屏点击路径（0:57–1:55，Weitao）

片段 A 用 app 内置的 sample 课程。它是脚本化的（app 上会盖 "Sample · not graded" 的章），所以每次都能完整演示"假设 → 探测题 → 确认"这个闭环，而且不需要 API key。11/22 已在代码里验证过这条流程（`ui/demo.py`：agent 诊断出 "a learning rate that is too small"，生成探测题，学生选陷阱后确认混淆）。

1. **开始录之前：** 打开云端 app（扫第 5 页的二维码，或手动输入地址），在 access 页面输入 access code **husky**，按 **Enter**，再输入你自己的 OpenAI API key。**这些都要在开始录屏之前做完，确保 key 不会出现在视频里。** 然后从 app 封面开始录，地址栏要入镜。打开右下角的 Settings，确认 follow-up strategy 是 **Agent**。
2. 在封面点 **Try the sample**。第 1 题（No. 01）是 "What can happen if the learning rate in gradient descent is too large?"
3. 选 **"Convergence becomes very slow"** → 点 **Hand in answer**。
   - 画面上会出现：红色批改记号、"What your answer suggests" 批注（说明这个选项对应的是 *a learning rate that is too small*），以及 **Next → Diagnose**。
4. 点 **Next question**。出现探测题："Which behaviour belongs to a learning rate that is too LARGE (not too small)?"，标签是 *tests: … vs. a learning rate that is too small*。
5. 选陷阱选项 **"Training converges, but very slowly"** → 点 **Hand in answer**。
   - 画面上会出现：**Confirmed**、对比式解释，右侧的 learner model 面板（"What the Agent thinks you mix up"）显示这个混淆已确认。**在这里停 3–4 秒**，这就是"Remembers follow-ups"的展示时刻。
6. 点 **Agent Lab** 标签 → **This session · 3 ways**，如果对比没有自动开始就手动运行。在三列（rule baseline、pure-LLM tutor、agent）上停留约 5 秒。

片段 B（可选，约 20 秒，作为"realistic example"）：在已设好 API key 的云端 app 上传一份真实讲义 PDF（例如一节 CV 课）→ **Build course library** → **Start practice**，故意答错一道题，展示 agent 的决定和讲义页码引用。真模型的输出不固定，要多录几次，挑一条 agent 做出诊断的。

## 录制清单

- 用 1920×1080 录制。浏览器缩放到 125%，保证视频里的文字看得清。
- 录制前几分钟先打开一次云端 app 唤醒它，presentation 开始前 10 分钟再唤醒一次（免费托管闲置时会休眠）。
- 关掉其他标签页和通知。用干净的浏览器 profile，避免书签或账号入镜。
- 每页幻灯片只停留到这页旁白说完为止。
- 幻灯片上不显示原始 URL：第 5 页和第 8 页的二维码会打开云端 app，access code 是 husky。录制前用两部不同的手机测试一下二维码。
- 任何时候都不要让 API key 出现在画面里。如果有哪一帧露出了 key 输入框，导出前剪掉或打码。
- 导出的视频不超过 3:00，检查一下音量。

## 现场 Q&A（2 分钟，在云端 app 上）

老师和一位观众会把问题输入到现场 demo 里。**让第 8 页一直停在屏幕上**，方便大家扫二维码、输入 access code **husky**，再填上自己的 OpenAI API key。观众都是这门课做同一个项目的同学，手上都有 key。电脑上也保留一个已登录的窗口，以防有人手机连不上。CoursePilot 的输入就是答题本身，所以：
- **Q&A 开始前，先开好一个全新的 sample 会话。** 如果有人问"如果我选 X 会怎样？"，让他们自己选这个选项并交卷。
- 如果被问到**为什么没有聊天框**，可以这样答："The student's choice is the input. The agent's job is to infer what the student believes from that choice, which is exactly the part a chat box or one LLM call gets wrong."（学生的选择本身就是输入。agent 的工作是从这个选择推断学生的想法，而这恰恰是聊天框或单次 LLM 调用做不好的部分。）
- 可能被问到的问题和一句话回答：
  - *为什么不用一次 LLM 调用？* 没有核实时，单次调用会在 54% 的普通错误上误报混淆；我们只有 12%，因为必须经过一个独立 verifier 的认可。
  - *怎么知道标注是对的？* 9 个独立的标注 agent，Fleiss' κ = 0.82，只保留意见一致的题。
  - *讲义里有 prompt injection 怎么办？* 测了 50 页恶意讲义，在两处 prompt 修复之后，agent 在 3 次运行中全部通过。
  - *成本多少？* 每次答错约 2,600 tokens；按"每个正确决策"算是最省的（3,254 对比最好规则的 4,505）。
