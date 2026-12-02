"""selftest: 不上网、不花钱，把解析器、工具沙箱和错误恢复各验一遍。"""
import agent

failures = []


def check(name, fn):
    try:
        fn()
        print(f"[PASS] {name}")
    except Exception as e:
        failures.append(name)
        print(f"[FAIL] {name}: {type(e).__name__}: {e}")


def t_parse_fenced():
    tool, args = agent.parse_action('Thought: 算一下\nAction: ```json\n{"tool": "calculator", "args": {"expr": "1+1"}}\n```')
    assert (tool, args["expr"]) == ("calculator", "1+1")


def t_parse_missing():
    try:
        agent.parse_action("Thought: 我直接回答\nFinal Answer: 42")
    except ValueError:
        return
    raise AssertionError("缺少 Action 时应抛 ValueError")


def t_calc_sandbox():
    assert agent.eval_expr("2**10") == "1024"
    try:
        agent.eval_expr("__import__('os').system('whoami')")
    except (ValueError, SyntaxError):
        return
    raise AssertionError("函数调用必须被拦截")


def t_path_sandbox():
    try:
        agent.safe_read("../agent.py")
    except ValueError:
        return
    raise AssertionError("越界路径必须被拦截")


def t_error_recovery():
    """第一轮模型吐脏 JSON，第二轮应带着错误信息自己纠正。"""
    replies = ['Thought: 算一下\nAction: {"tool": "calculator", "args": {"expr": "1+"',
               'Thought: 刚才格式错了，重来。\nAction: {"tool": "calculator", "args": {"expr": "6*7"}}',
               'Thought: 得到 42。\nFinal Answer: 42']
    agent.MOCK = True
    agent.mock_llm = lambda messages: replies[min(sum(m["role"] == "assistant" for m in messages), 2)]
    assert agent.run("6*7 是多少") == "42"


def t_max_steps():
    """模型永远不收敛时必须被熔断，不能无限循环。"""
    agent.MOCK = True
    agent.mock_llm = lambda messages: 'Thought: 再算一次\nAction: {"tool": "calculator", "args": {"expr": "1+1"}}'
    assert agent.run("死循环测试") == "达到最大步数仍未结束。"


for name, fn in list(globals().items()):
    if name.startswith("t_"):
        check(name[2:], fn)

print(f"\n{len(failures)} 项失败" if failures else "\n全部通过")
raise SystemExit(1 if failures else 0)
