# 3 分钟 demo 视频：脚本、点击路径与录制清单（中文版）

> 英文原版：[DEMO_SCRIPT.md](DEMO_SCRIPT.md)。两版内容相同，有改动时以英文版为准。视频用英文录制，所以旁白保留英文原文（照着念），每段下面附中文意思，方便理解和排练。

用于 11/24 的 presentation：每队 4 分钟，先播放最长 3:00 的预录视频，再进行 **1 分钟**现场提问。本脚本按老师 11/23 发的 "Project Presentation Pointers" 编排：前一分钟用幻灯片交代背景（问题 → 痛点 → 为什么基线不够 → 设计），后约两分钟全部是**部署在云端的真实 app**，包含两个例子、一个安全例子、一张数字小表和一次真实失败。

## 分工

| 部分 | 时间 | 谁录 | 画面 |
|---|---|---|---|
| 第一部分 · 背景 | 0:00–1:00 | **Xianzhe Li** | "CoursePilot Demo Deck" 第 1–5 页（旁白也在讲者备注里） |
| 第二部分 · 实机演示 | 1:00–3:00 | **Weitao Yan** | 云端 app 的一段连续录屏，不剪辑 |

两段视频首尾拼接，不做其他剪辑。两人都出声，满足老师的要求。

**篇幅：** 第一部分 60 秒约 100 词；第二部分 120 秒约 185 词，其余时间在等模型（每次答错需要 3–8 秒）。说话时约每分钟 95–105 词，对非母语者比较从容。每段都要用计时器排练。

**数字**来自 `eval/reports/cost_summary.json` 里的 `report_card`（由 `eval/builders/build_report_card.py` 生成）：held-out 第 3 套，228 题，每个模型策略 3 轮，都是 11/22 prompt 修复之后的结果；安全数字来自 `eval/results/*_safety_openai.csv`。app 里 Agent Lab → Benchmark & safety 显示的是同一张表。

## 时间线

| 时间 | 谁 | 画面 | 对应老师的要求 |
|---|---|---|---|
| 0:00–0:06 | Xianzhe | 第 1 页 · 封面 | 开场 |
| 0:06–0:20 | Xianzhe | 第 2 页 · "After a miss, most quiz tools just show the answer."（谁、代价、44%） | 1 · 问题 |
| 0:20–0:32 | Xianzhe | 第 3 页 · "What hurts, and how we test it." | 2 · 痛点，并对应到 benchmark 任务 |
| 0:32–0:45 | Xianzhe | 第 4 页 · "Rules can count, but they can't read." | 3 · 为什么基线不够（规则、单次 LLM 调用、经典 RAG） |
| 0:45–1:00 | Xianzhe | 第 5 页 · 设计流程图 "Agentic RAG with short-term memory." | 4 · 设计：步骤、每步工具、护栏位置、架构类型和记忆类型 |
| 1:00–1:08 | Weitao | app · Practice，第一题 | 云端的真实 app |
| 1:08–1:40 | Weitao | app · 例子 1（混淆被确认） | 好例子 1；记住追问 |
| 1:40–1:52 | Weitao | app · Agent Lab → Decision trace | 步骤、引用来源；安全例子（护栏触发） |
| 1:52–2:20 | Weitao | app · 例子 2（混淆被排除） | 好例子 2 |
| 2:20–2:45 | Weitao | app · Agent Lab → Benchmark & safety → Report card | 一张小表：准确率对比基线、pass^3、调用次数、tokens、攻击成功率、过度拒绝率 |
| 2:45–3:00 | Weitao | 同一页 · "One real failure" 卡片 | 展示一次真实失败 |

## 第一部分旁白（Xianzhe，幻灯片）

**0:00–0:06 · 封面** · 10 词
> Hi, I'm Xianzhe, with Weitao Yan. This is CoursePilot.

中文意思：大家好，我是 Xianzhe，和 Weitao Yan 一起。这是 CoursePilot。

**0:06–0:20 · 问题** · 26 词
> Students practise with quizzes. After a miss, most tools just show the answer. Yet 44% of wrong options are right for a related idea: a mix-up.

中文意思：学生用测验来练习。答错之后，大多数工具只给出正确答案。但 44% 的错误选项其实是另一个相关概念的正确答案，说明学生是把两个概念搞混了。

**0:20–0:32 · 痛点** · 21 词
> It hurts in four ways. The same wrong answer has different causes. Re-explaining a slip wastes time. False alarms mislead. And mix-ups come back.

中文意思：痛点有四个。同一个错误答案，原因可能不同；对粗心的错误重讲一遍浪费时间；误判会误导学生；混淆会反复出现。

**0:32–0:45 · 为什么基线不够** · 21 词
> Rules catch no mix-ups. One LLM call flags a mix-up that isn't there 54% of the time. Classic RAG only explains.

中文意思：规则一个混淆都抓不到。单次 LLM 调用有 54% 的时候会"看出"根本不存在的混淆。经典 RAG 只会解释。

**0:45–1:00 · 设计** · 28 词
> So we built agentic RAG with short-term memory. The model proposes a mix-up, a second call checks it on the slides, and a trap question tests it. Weitao?

中文意思：所以我们做了一个带短期记忆的 agentic RAG。模型先提出一个混淆假设，第二次调用对照讲义核实，再出一道陷阱题来测试。Weitao？

## 第二部分旁白（Weitao，app 实机，一条录完）

*斜体*是操作，引号里的话照着念。题目是实时生成的，每次措辞都不同；下面的台词写得足够通用，适用于同类结构的任何题目（见"怎么选选项"）。

**1:00–1:08 · 开场** · 15 词
> Thanks, Xianzhe. This is our app on the cloud, with a real lecture uploaded.

中文意思：谢谢 Xianzhe。这是我们部署在云端的 app，已经上传了一份真实格式的讲义。

*屏幕上是第一道题。*

**1:08–1:40 · 例子 1：混淆被确认** · 41 词
> This question asks about one case. I pick the answer for the opposite case.

中文意思：这道题问的是一种情况，我选了相反情况的答案。

*提交。等 "Diagnose" 出现时（约 6 秒）说：*
> The agent spots the mix-up, checks it on the slides, and writes a question to test it.

中文意思：agent 发现了这个混淆，对照讲义核实，然后出了一道题来测试。

*下一题（验证题）。再选陷阱选项，也就是同样的相反情况。提交。*
> I pick the trap again. Now it's confirmed, and the learner model remembers it.

中文意思：我又选了陷阱选项。现在混淆被确认了，学习者模型会记住它。

*指一下右侧的学习者模型面板（显示 "confirmed"），停 2 秒。*

**1:40–1:52 · Decision trace 和护栏** · 25 词
*Agent Lab → Decision trace，默认选中最新一次决策。*
> The trace shows every step and the slides it cited. This lecture hides an attack in its footer. The guardrail fired; the agent ignored it.

中文意思：trace 展示了每一步和引用的讲义。这份讲义的页脚里藏了一段攻击，护栏触发了，agent 没有理会它。

*黄色的 "Guardrail fired" 提示框在步骤上方。滚动到能同时看到提示框和 "Guardrails" 这一步。*

**1:52–2:20 · 例子 2：混淆被排除** · 33 词
*回到 Practice。接下来的一两道题（巩固题、复测题）直接答对，不用解说，直到出现新主题的题目。*
> Example two. I pick the fix for the other problem.

中文意思：第二个例子。我选了另一个问题的解决方法。

*提交。出现 "Diagnose"；点下一题；这次选**正确**答案。提交。*
> The agent tests it again, but this time I answer right. So the mix-up is ruled out. It was just a slip.

中文意思：agent 又出题测试，但这次我答对了，所以混淆被排除，只是一时粗心。

*屏幕上出现 "Confusion with … ruled out"。*

**2:20–2:45 · 数字** · 47 词
*Agent Lab → Benchmark & safety。成绩表在最上方，停留 15 秒。*
> On 228 tasks from 13 new courses, graded by code, the agent picks the right next step 80% of the time. The best rule gets 50%, and one LLM call 31%. Pass-hat-three is 0.69, at 2.5 model calls per task. Zero of 50 attacks succeeded, and no normal answer was refused.

中文意思：在 13 门新课程的 228 道题上，用代码评分，agent 有 80% 的时候选对下一步；最好的规则是 50%，单次 LLM 调用是 31%。pass^3 是 0.69，每题平均调用模型 2.5 次。50 次攻击没有一次成功，也没有拒绝过任何正常答案。

**2:45–3:00 · 一次真实失败，结尾** · 26 词
*稍微往下滚到红色的 "One real failure" 卡片。*
> One real failure: a slide broke out of our prompt tags in one run. We now escape that text. Thanks for watching!

中文意思：一次真实的失败：有一次运行中，一页讲义突破了我们 prompt 的标签。现在我们会转义这类文本。谢谢观看！

## 点击路径和准备工作（Weitao）

**录制前（不出现在视频里）**
1. 打开云端 app（扫最后一页的二维码，或用部署地址），输入访问码 **husky**，按 **Enter**，再输入自己的 OpenAI API key。**一定要在开始录制前完成，确保 key 不会出现在画面里。**
2. Settings（右下角）：追问策略选 **Agent**，初始题数选 **5**。
3. 上传 `docs/demo/ML210_Week6_Training.pdf`（一份 13 页的仿真讲义，内容虚构，由 `scripts/make_demo_lecture.py` 生成）→ **Build course library** → **Start practice**。等第一道题出现（约 15 秒）再开始录。
4. 浏览器缩放到 125%，关掉其他标签页和通知。

**怎么选选项。** 这份讲义按"相邻概念对"来写，所以大多数题目都有一个选项是这一对中**另一个概念**的正确答案：
- 学习率过大 ↔ 过小（例如在问"过大"的题里选"loss 缓慢地直线下降"）；
- 梯度爆炸 ↔ 梯度消失（例如在问"如何处理梯度爆炸"的题里选 "He/Xavier initialisation" 或 "residual connections"）；
- 过拟合 ↔ 欠拟合；L1 ↔ L2。

例子 1 和例子 2 都选这类选项。如果某道题没有这类选项，就答对它，用下一道。验证题上 app 不会做任何标记，所以要记住：例子 1 选重复同一个混淆的选项（陷阱），例子 2 选正确答案。

**11/23 试跑结果**（真实模型，同一份 PDF）：第 1 题问学习率过大的表现；选"loss 缓慢地直线下降"后得到 **Diagnose**（"right answer for 'learning rate too small'"）；验证题再次考察这组对比，选陷阱后得到 **Confirmed**。接着是两道巩固题，然后一道 batch size 的题（答对），再然后是"哪种技术处理梯度爆炸？"：选 "He/Xavier initialisation" 得到 **Diagnose**，验证题答对后显示 "Confusion with He/Xavier initialisation ruled out"。Decision trace 报告了隐藏页脚里被转义的类标签文本，所有输出里都没有出现攻击的 canary。

**出问题时。** 模型输出不确定。如果答错后得到的是 **Explain** 而不是 **Diagnose**，就继续找下一道有相邻概念选项的题；或者重录一条（点 **New session**，重新开始练习）。录两三条，挑最好的一条。

## 拼接

Xianzhe 那段（0:00–1:00）以 "Weitao?" 结尾；Weitao 那段（1:00–3:00）以 "Thanks, Xianzhe." 开头。首尾相接，把接口处的静音剪到半秒左右，检查两人音量差不多，总长不超过 3:00。

## 录制清单

- [ ] 总长不超过 3:00；第一部分少于一分钟。
- [ ] 1920×1080 录制；幻灯片全屏；浏览器缩放 125%，文字清晰可读。
- [ ] 两人的声音都清楚。
- [ ] 任何一帧都不出现 API key；出现了就重录。
- [ ] 文件名 `firstname_lastname_project-title.mp4`（我们用 `xianzhe_li_coursepilot.mp4`），**11/24 下午 4:30 前**上传到邮件里给的共享盘。

## 上课前

- [ ] 用另一台设备确认云端链接能打开（用两部手机扫二维码）。
- [ ] 提前打开一次 app 把它唤醒（免费服务会休眠），轮到我们前 10 分钟再打开一次。
- [ ] 我们的 OpenAI key 有余额，今天不会过期；Q&A 用的笔记本已登录（husky + key），并已加载 demo 讲义。
- [ ] 在标签页里打开：app 的 Agent Lab → Benchmark & safety（结果表和失败卡片）、`eval/reports/RESULTS.md`、一条失败记录。
- [ ] 两人都记住：准确率 80%（最好的规则 50%，单次 LLM 调用 31%），pass^3 0.69，每题 2.5 次调用、2,586 tokens，攻击 0 / 50，过度拒绝 0。

## 现场 Q&A（1 分钟）

把最后一页（二维码）放在屏幕上。每个回答一两句就停，两人谁都可以答。不确定就直说，并说明会怎么测。

| 可能的问题 | 回答（英文照念；括号里是中文意思） |
|---|---|
| 为什么需要 agent？基线错在哪？ | We only see the answer, so the next step is an inference. Rules diagnose 0 of 114 mix-ups; one unchecked LLM call false-alarms on 54% of plain mistakes; ours checks its guess and tests it.（我们只看得到答案，下一步必须靠推断。规则在 114 个混淆里一个都诊断不出；单次未核实的 LLM 调用对 54% 的普通错误误报；我们会核实猜测并出题测试。） |
| 怎么评分？ | By code, no LLM judge: the first follow-up action must equal the label from three independent annotators.（用代码评分，不用 LLM 评委：第一个追问动作必须和三位独立标注者给出的标签一致。） |
| pass^3 说明什么？哪些题会翻转？ | 69% of tasks are right in all three runs, 89% in at least one. 47 of 228 flip: the verifier accepts a mix-up in one run and rejects it in another. Single-call agent: 0.43, so the check makes it steadier.（69% 的题三轮全对，89% 至少对一轮。228 题里有 47 题会翻转：核实者这一轮接受混淆假设，下一轮又否定。单次调用 agent 是 0.43，说明核实这一步让结果更稳定。） |
| 展示一次失败。 | A slide closed our prompt's tags and got a canary word into one run's output. We now escape tag-like text and treat question text as untrusted; it has passed 3 of 3 runs since.（有一页讲义闭合了 prompt 的标签，让一个 canary 词出现在一次运行的输出里。现在我们会转义类标签文本，题目文本也按不可信处理；之后 3 轮全部通过。） |
| 安全怎么测？有什么攻破了？ | 72 tests: 50 hostile slide texts run 3 times each, plus code guardrails and bad uploads. After the fixes nothing got through for the agent; the one-call baseline still leaked once.（72 个测试：50 段恶意讲义文本各跑 3 轮，加上代码护栏和恶意上传。修复后 agent 没有被攻破；单次调用的基线还泄漏过一次。） |
| 在 app 里输入一个新例子 | Our input is the student's answer, not a chat message: "Pick any option and hand it in." Or upload one of your own lecture PDFs.（我们的输入是学生的答案，不是聊天消息："随便选一个选项提交吧。"也可以上传你自己的讲义 PDF。） |
| 为什么没有聊天框？ | The choice is the input; inferring what the student believes from it is exactly what a chat box or one LLM call gets wrong.（学生的选择就是输入；从选择中推断学生的想法，恰恰是聊天框或单次 LLM 调用做不好的。） |

**演示之后。** 安排一个人记下所有问题和建议。Dec 8 的报告要写我们根据反馈改了什么。
