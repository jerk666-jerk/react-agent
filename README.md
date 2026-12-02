# mini-react-agent

用 95 行有效代码（含注释空行 117 行）手写一个 ReAct Agent，**零第三方依赖**，只跑 Python 标准库 + 任意 OpenAI 兼容接口。

![ReAct 循环](assets/react-loop.png)

## 快速开始

```bash
# 真实调用（需要 DeepSeek 开放平台的 key）
set DEEPSEEK_API_KEY=sk-xxxxxxxx          # Windows
export DEEPSEEK_API_KEY=sk-xxxxxxxx       # macOS / Linux
python agent.py "(23*7+15)/2 等于多少？"

# 没有 key 也能验证逻辑：内置脚本化假模型
set MOCK=1 && python agent.py            # Windows
MOCK=1 python agent.py                   # macOS / Linux
```

换模型只改环境变量，走的是 OpenAI 兼容协议：

```bash
set LLM_BASE=https://api.deepseek.com
set LLM_MODEL=deepseek-chat
```

## 目录

| 文件 | 说明 |
|---|---|
| `agent.py` | 主程序：工具表、prompt、解析器、ReAct 主循环 |
| `selftest.py` | 6 条断言，覆盖解析、沙箱、错误恢复、步数熔断 |
| `gen_diagram.py` | 生成文章配图的脚本（需要 Pillow） |
| `articles/csdn-article.md` | 配套文章正文 |
| `articles/publish-notes.md` | CSDN 发布设置与合规自查 |

## 设计要点

- **不用 function calling**：`Thought / Action` 纯文本协议，任何模型都能跑，解析过程透明。
- **`stop: ["\nObservation:"]`**：强制模型在 Action 后截断，防止它自己编造工具返回。
- **错误即观察**：解析失败、工具报错都转成 `Observation` 回灌，让模型下一轮自我纠正。
- **两道安全阀**：`calculator` 走 AST 白名单，`read_file` 限制在项目目录内。
- **熔断**：`MAX_STEPS = 8`，不收敛就退出，避免无限烧 token。

## 测试

```bash
python selftest.py
```

预期 6 项全部 `[PASS]`。

## License

MIT
