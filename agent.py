"""mini-react: 手写 ReAct Agent，仅依赖 Python 标准库 + 一个 OpenAI 兼容接口。"""
import ast
import json
import os
import re
import sys
import urllib.request
from datetime import datetime

API = os.getenv("LLM_BASE", "https://api.deepseek.com") + "/chat/completions"
KEY = os.getenv("DEEPSEEK_API_KEY", "")
MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
MAX_STEPS = 8
MOCK = os.getenv("MOCK") == "1"

try:  # Windows 控制台默认 GBK，中文 Thought 会乱码
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

SYSTEM = """你是一个会用工具的助手。可用工具：
- calculator(expr): 计算四则运算，例如 {"expr": "23*7+15"}
- now(): 返回当前日期时间，无参数
- read_file(path): 读取当前目录文本文件前 2000 字符

严格按格式输出，每次只给一个动作：
Thought: <一句话推理>
Action: {"tool": "<工具名>", "args": {<参数>}}

拿到 Observation 后继续。能回答时改为：
Thought: <推理>
Final Answer: <最终答案>

禁止编造工具结果，禁止一次输出多个 Action。"""


def eval_expr(expr):
    """只放行四则运算节点，杜绝 eval 执行任意代码。"""
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
               ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
               ast.FloorDiv, ast.USub, ast.UAdd)
    tree = ast.parse(expr, mode="eval")
    if not all(isinstance(n, allowed) for n in ast.walk(tree)):
        raise ValueError("表达式含不允许的语法")
    return str(eval(compile(tree, "<expr>", "eval"), {"__builtins__": {}}))


def safe_read(path):
    """只允许读当前目录，防止模型把整块磁盘读给远端。"""
    root = os.path.realpath(os.getcwd())
    target = os.path.realpath(path)
    if not target.startswith(root + os.sep):
        raise ValueError("只允许读取当前目录下的文件")
    with open(target, encoding="utf-8", errors="replace") as f:
        return f.read()[:2000]


TOOLS = {
    "calculator": eval_expr,
    "now": lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S %A"),
    "read_file": safe_read,
}


def mock_llm(messages):
    """离线自测：脚本化扮演模型，验证循环、解析与错误恢复。"""
    n = sum(m["role"] == "assistant" for m in messages)
    last = messages[-1]["content"].split("Observation:")[-1].strip()
    if n == 0:
        return 'Thought: 先算括号内的乘法。\nAction: {"tool": "calculator", "args": {"expr": "23*7+15"}}'
    if n == 1:
        return f'Thought: 上一步得到 {last}，再除以 2。\nAction: {{"tool": "calculator", "args": {{"expr": "{last}/2"}}}}'
    return f'Thought: 结果已经明确，可以收尾。\nFinal Answer: (23*7+15)/2 = {last}'


def call_llm(messages):
    body = json.dumps({
        "model": MODEL, "messages": messages, "temperature": 0,
        "stop": ["\nObservation:"],
    }).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())["choices"][0]["message"]["content"]


def parse_action(text):
    i = text.rfind("Action:")
    if i == -1:
        raise ValueError("没有找到 Action:")
    raw = re.sub(r"^```(?:json)?|```$", "", text[i + 7:].strip(), flags=re.M).strip()
    obj = json.loads(raw)
    return obj["tool"], obj.get("args", {})


def run(question):
    if not KEY and not MOCK:
        sys.exit("请先设置 DEEPSEEK_API_KEY，或加 MOCK=1 离线自测")
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for step in range(1, MAX_STEPS + 1):
        reply = mock_llm(messages) if MOCK else call_llm(messages)
        print(f"\n=== Step {step} ===\n{reply}")
        if "Final Answer:" in reply:
            return reply.split("Final Answer:", 1)[1].strip()
        try:
            name, args = parse_action(reply)
            observation = str(TOOLS[name](**args))[:2000]
        except Exception as e:  # 解析失败、工具不存在、参数错，统一回灌给模型
            observation = f"出错: {type(e).__name__}: {e}。请检查 Action 的 JSON 格式与工具名。"
        print(f"Observation: {observation}")
        messages += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": f"Observation: {observation}"}]
    return "达到最大步数仍未结束。"


if __name__ == "__main__":
    print("\n答案:", run(" ".join(sys.argv[1:]) or "(23*7+15)/2 等于多少？"))
