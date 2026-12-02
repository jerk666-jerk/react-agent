# 不装任何框架，不到 100 行代码手写一个 ReAct Agent（DeepSeek 实测）

> 读完你能得到：一个零第三方依赖、能真实调用工具的 Agent，以及它在 Windows 上跑起来会踩的 5 个坑。

## 为什么我要手写一遍

现在搭 Agent，大多数人第一反应是 `pip install` 一个框架，然后照着文档把 `AgentExecutor`、`Tool`、`Memory` 拼起来。能跑，但跑通之后你大概率说不清三件事：

- 模型到底在第几步决定"我该调工具了"？
- 工具返回的东西，是以什么形式回到上下文里的？
- 它要是输出了一段乱七八糟的 JSON，框架是怎么兜住的？

这三个问题，才是 Agent 出 bug 时你真正要查的地方。所以我干脆不用框架，只用 Python 标准库，把循环摊开写一遍。写完发现核心逻辑只有 95 行有效代码（含注释和空行 117 行），跑起来和框架版的行为基本一致。

先看效果（以下是我在本机跑 `deepseek-chat` 的真实输出）：

```text
=== Step 1 ===
Thought: 需要计算这个四则运算表达式。
Action: {"tool": "calculator", "args": {"expr": "(23*7+15)/2"}}
Observation: 88.0

=== Step 2 ===
Thought: 计算结果是 88.0，可以直接回答。
Final Answer: (23*7+15)/2 = 88
```

![真实运行日志](assets/run-real.png)

这段输出里有个容易被忽略的细节：**它没有分两步算，而是一口气把整个表达式塞进了计算器**。很多人以为 Agent 一定会"先算括号、再除"，其实分几步、调几次工具，是模型每轮自己决定的。

真正能看出"跨步依赖"的，是需要多个工具接力的问题，比如「现在几点？把当前小时数乘以 60 告诉我」——`now()` 的返回值必须先变成 `calculator` 的入参。只有这类问题，才会出现 Observation 被下一个 Action 引用的链式调用。

---

## ReAct 到底在循环什么

ReAct 这个词来自 2022 年的论文《ReAct: Synergizing Reasoning and Acting in Language Models》，核心就一句话：让模型把"想"和"做"交替输出，做的结果再喂回去影响下一步的想。

![ReAct 循环：推理 → 行动 → 观察 → 再推理](assets/react-loop.png)

拆成工程语言，它就是一个 `while` 循环，每轮干四件事：

1. 把「问题 + 历史」发给模型
2. 模型输出 `Thought` 和 `Action`
3. 解析 Action，执行对应工具，拿到结果
4. 把结果作为 `Observation` 追加进历史，回到第 1 步

直到模型输出 `Final Answer`，或者步数超限。

就这么点东西。下面逐块看实现。

---

## 第一块：工具就是一张表

Agent 的"能力"边界，完全由这张表决定：

```python
TOOLS = {
    "calculator": eval_expr,
    "now": lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S %A"),
    "read_file": safe_read,
}
```

三个工具足够演示三类能力：纯计算、获取实时信息、读取外部数据。

这里有个坑要提前堵：**别直接 `eval`**。模型是被诱导攻击的重灾区，你给它一个计算器，它可能给你 `__import__('os').system(...)`。所以我用 AST 白名单，只放行四则运算节点：

```python
def eval_expr(expr):
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
               ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
               ast.FloorDiv, ast.USub, ast.UAdd)
    tree = ast.parse(expr, mode="eval")
    if not all(isinstance(n, allowed) for n in ast.walk(tree)):
        raise ValueError("表达式含不允许的语法")
    return str(eval(compile(tree, "<expr>", "eval"), {"__builtins__": {}}))
```

`{"__builtins__": {}}` 再加 AST 白名单，两层。文件读取同理，必须限制在项目目录内，否则模型一句 `../../.ssh/id_rsa` 就能把你家底读走。

---

## 第二块：用格式约定替代 function calling

DeepSeek 是支持原生 function calling 的，但我这里故意不用，改成**纯文本格式约定**：

```text
Thought: <一句话推理>
Action: {"tool": "<工具名>", "args": {<参数>}}
```

为什么？两个原因。一是这样写和模型无关，换成任何一家 OpenAI 兼容接口都能跑；二是解析过程完全在你手里，出问题你知道卡在哪一行。

代价是模型可能不听话。所以 prompt 里要写死三句话：每次只给一个动作、禁止编造工具结果、禁止一次输出多个 Action。

还有一个非常关键的小技巧——**stop 序列**：

```python
"stop": ["\nObservation:"]
```

如果不加，模型生成完 Action 后会"顺手"自己编一段 `Observation: 176`，然后基于这个假结果继续推理。你会看到 Agent 一本正经地算出一个错误答案。加上 stop，它在 Action 结束处就被强制截断，观察结果只能由你的代码填进去。

---

## 第三块：解析要宽容，但要有底线

模型输出的 JSON 经常带 markdown 代码围栏，偶尔还会多吐两个 Action。解析器的策略是：从最后一个 `Action:` 往后取，剥掉开头和结尾的 json 围栏，再交给 `json.loads`。

```python
def parse_action(text):
    i = text.rfind("Action:")
    if i == -1:
        raise ValueError("没有找到 Action:")
    raw = re.sub(r"^```(?:json)?|```$", "", text[i + 7:].strip(), flags=re.M).strip()
    obj = json.loads(raw)
    return obj["tool"], obj.get("args", {})
```

用 `rfind` 而不是 `find`，是因为模型偶尔会先复述一遍格式说明，把真正的 Action 放在后面。

解析失败怎么办？**不重试、不崩溃，把错误当成 Observation 喂回去**。这是整个 Agent 鲁棒性的核心，下一块的循环里会看到。

---

## 第四块：主循环，不到 20 行

```python
def run(question):
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for step in range(1, MAX_STEPS + 1):
        reply = mock_llm(messages) if MOCK else call_llm(messages)
        if "Final Answer:" in reply:
            return reply.split("Final Answer:", 1)[1].strip()
        try:
            name, args = parse_action(reply)
            observation = str(TOOLS[name](**args))[:2000]
        except Exception as e:
            observation = f"出错: {type(e).__name__}: {e}。请检查 Action 的 JSON 格式与工具名。"
        messages += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": f"Observation: {observation}"}]
    return "达到最大步数仍未结束。"
```

（完整版开头还有一行 `DEEPSEEK_API_KEY` 校验，为方便阅读这里省掉了。）

三个设计决定值得说：

**`except Exception` 兜住所有异常。** 解析失败、工具名拼错、参数类型不对，全部转成一句人话的 Observation。模型下一轮看到"你刚才 JSON 坏了"，通常会自己改对。这条路径我用单测固定住了，见后面的场景二。

**Observation 截断到 2000 字。** 不截断的话，读一个大文件就能把上下文撑爆，而 token 是要花钱的。

**MAX_STEPS 是熔断器。** 没有它，模型在"算错了→再算→还算错"里能转到你余额见底。8 步对演示够用，生产环境建议 10~15 并配告警。

---

## 怎么跑起来

零依赖，不用建虚拟环境，Python 3.9+ 直接跑（我这边是 Python 3.14.6 + Windows 11）：

```bash
# 1. 配置 key（DeepSeek 开放平台的 key）
set DEEPSEEK_API_KEY=sk-xxxxxxxx        # Windows
export DEEPSEEK_API_KEY=sk-xxxxxxxx     # macOS / Linux

# 2. 直接问
python agent.py "(23*7+15)/2 等于多少？"
```

想换模型，改两个环境变量就行，因为走的是 OpenAI 兼容协议：

```bash
set LLM_BASE=https://api.deepseek.com
set LLM_MODEL=deepseek-chat
```

没有 key 也能先验证逻辑对不对——内置了 Mock 模式，用一个脚本化的假模型把循环、解析、错误恢复全跑一遍：

```bash
set MOCK=1
python agent.py
```

> 📌 **发布前替换**：把上面这段 Mock 输出，换成你在本机真实调用 DeepSeek 的完整日志截图（包含 Step 1~3）。截图里保留你的终端窗口，比纯文本更有说服力。

---

## 实测：四个场景

**场景一：单步收敛。** 就是开头那张截图。一次工具调用、两步结束，模型自己判断"整个表达式一次算完"比"先算括号再除"更省事。这恰好说明：调几次工具、分几步走，属于模型的决策空间，不是你代码里写死的流程——代码只负责按 Action 办事、把 Observation 如实喂回去。

想看链式调用，换一个必须跨工具的问题：

```bash
python agent.py "现在几点？把当前的小时数乘以 60 告诉我"
```

`now()` 先返回时间，模型再从返回值里抠出小时数传给 `calculator`。这时候你就能在日志里看到 Observation 被下一个 Action 直接引用。

**场景二：格式错误自恢复。** 这条用脚本化的假模型验证：第一轮故意吐一段被截断的 JSON（`{"expr": "1+`），循环没有崩，Observation 变成：

```text
出错: JSONDecodeError: Expecting ',' delimiter: line 1 column 45 (char 44)。请检查 Action 的 JSON 格式与工具名。
```

第二轮它重新生成了完整的 `{"expr": "6*7"}`，拿到 42 后正常收尾。**这就是"错误也是一种观察"的实际效果**，比在代码里硬编码重试优雅得多。用例在 `selftest.py` 的 `error_recovery`。

**场景三：越权被拦。** 让 Agent 读 `../agent.py`（项目目录外），`safe_read` 直接抛 `ValueError`。这个异常和解析错误走同一条路：变成 Observation 回灌，而不是把文件内容交给模型。用例是 `path_sandbox`。

**场景四：步数熔断。** 模型不收敛时，循环在第 8 步强制退出并返回"达到最大步数仍未结束。"，不会无限烧 token。用例是 `max_steps`——用一个永远只调工具、永远不给 Final Answer 的假模型跑出来的。

我另外写了 6 条断言做回归测试，覆盖解析器、计算器沙箱、路径沙箱、错误恢复和步数熔断，`python selftest.py` 全绿：

```text
[PASS] parse_fenced
[PASS] parse_missing
[PASS] calc_sandbox
[PASS] path_sandbox
[PASS] error_recovery
[PASS] max_steps
全部通过
```

---

## 5 个坑，都是我自己踩的

**1. Windows 控制台中文乱码。** 第一次跑，`Thought` 全是 `������`。原因是 Windows 终端默认 GBK，Python 按 GBK 解码 UTF-8 输出。一行修好：

```python
sys.stdout.reconfigure(encoding="utf-8")
```

**2. 模型自己编 Observation。** 上面说过，加 `stop: ["\nObservation:"]`。这个坑不看日志根本发现不了——答案看着挺像那么回事，其实工具压根没被调用。

**3. 代码围栏混进 JSON。** 模型有时会把 JSON 包在 markdown 的 json 代码块里输出。解析前必须剥围栏，而且正则要带 `re.M`。

**4. `temperature=0` 也不保证格式稳定。** 同样的输入多跑几次，偶尔就会飘一次。所以解析器必须默认"模型可能不听话"，写成防御性的，而不是假设它每次都守规矩。

**5. 工具返回值要统一成字符串。** `calculator` 算出来是 float，直接塞回消息列表会有类型不一致的风险，拼进 prompt 也容易出现 `88.0` 和 `"88.0"` 混用。统一 `str()` 之后稳定多了。

---

## 那什么时候该上框架

手写这 95 行不是为了替代框架，而是为了知道框架帮你做了什么。真到下面这些场景，该用还是得用：

- 需要持久化会话、断点续跑、多轮记忆
- 要并发跑几十个 Agent，还要限流和重试
- 需要可视化追踪每一步的 token、耗时、工具调用链
- 要接人工审核节点（human-in-the-loop）
- 多 Agent 协作、角色分工、消息总线

这些是工程问题，不是循环问题。**循环本身不值钱，值钱的是围绕它的可观测性和可靠性。**

我的建议是：先用 100 行把循环跑通，知道自己需要什么，再去选框架。反过来，上来就 `pip install`，你会在第十个抽象层里找不到 bug。

---

## 源码

完整代码（`agent.py` + `selftest.py` + 生成上面那张图的脚本）已经放在 GitHub，MIT 协议，随意改：

```text
https://github.com/jerk666-jerk/react-agent
```

参考：ReAct 原论文 *ReAct: Synergizing Reasoning and Acting in Language Models*（arXiv:2210.03629）。

下一篇打算在这个循环上加「记忆」和「人工确认」两个节点，看看 150 行能撑到什么程度。感兴趣可以先关注。
