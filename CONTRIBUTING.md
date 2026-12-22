# 参与龙虾脑

请先按 [README](README.md#快速安装) 安装。以下命令从仓库根目录执行，不需要连接个人手机，也不会加入或创建真实会议。

## 基础回归

```bash
source scripts/env.sh
(cd backend && .venv/bin/python -m pytest -q)
bash scripts/test-restart.sh
(cd frontend && npm test -- --run && npm run lint && npm run build && ./node_modules/.bin/tsc --noEmit)
```

后端测试使用临时数据，包含 macOS 原生助手的离线用例。重启检查启动两次本机临时服务，核对草稿恢复和防重复执行。前端构建会刷新 `frontend/.next/site/`，修改页面后请在重新启动前完成构建。

## 本机模型与界面

启动 Ollama，确认 `ollama list` 中有 `qwen2.5:1.5b`。在仓库根目录运行以下命令。

```bash
source scripts/env.sh
backend/.venv/bin/python scripts/smoke.py
backend/.venv/bin/python scripts/check-ui.py
```

- `smoke.py` 对 21 条固定指令做真实本机推理，核对意图、号码处理和拒绝边界。流程止于确认页。
- `check-ui.py` 需要本机 Chrome、Ollama 和网络。它使用隔离的数据库、临时证书和浏览器，会议操作由测试程序模拟。播放失败用例会访问 Internet Archive，并分别测试网络拒绝、搜索无结果、媒体被阻止和手动重试。
- `node scripts/check-monitor.mjs` 是可选检查，需要正在运行的本机连接看板，会读取本机显示状态并保存截图。请在无敏感任务时运行。

测试输出写入 `data/reports/`。请在提交前查看 `git diff --cached`，确保不包含本机数据。

## 提交改动

1. 在 Issue 里说明你想解决的问题，附上系统、客户端版本和可复现的最短步骤。请用虚构数据举例。
2. 为行为变化补上测试。涉及执行的改动要覆盖取消、重复确认和失败后重试，保持每次执行都由用户确认。
3. 在 Pull Request 中写明跑过的检查，区分模拟操作、本机模型和真实设备结果。若改动涉及新权限或对外请求，请说明用途和数据范围。

请勿在公开讨论中发布凭证、配对二维码、会议数据或可被滥用的安全漏洞细节。
