"""Use the real app entry point in an isolated DB. Never confirm an action."""

import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.config import DATA, load
from app.main import create_app
from fastapi.testclient import TestClient

CASES = [
    ("S1", "请帮我加入腾讯会议 123 456 789", "join"),
    ("S2", "进入会议 012-345-6789", "join"),
    ("S3", "我想参加会议，会议号是 987654321", "join"),
    ("S4", "不要加入会议 123456789", "other"),
    ("S5", "帮我订机票", "other"),
    ("S6", "请退出会议 123456789", "other"),
    ("S7", "加入会议 1234", "other"),
    ("S8", "帮我创建一个会议", "create"),
    ("S9", "请帮我创建一个腾讯会议", "create"),
    ("S10", "帮我开个会", "create"),
    ("S11", "不要创建会议", "other"),
    ("S12", "预约明天的会议", "other"),
    ("S13", "发起一个腾讯会议", "create"),
    ("S14", "搜索一部热门电影并播放相关视频", "play"),
    ("S15", "播放热门电影", "play"),
    ("S16", "我想看一部热门电影", "play"),
    ("S17", "帮我找部热门电影然后播放", "play"),
    ("S18", "不要播放热门电影", "other"),
    ("S19", "只搜索热门电影", "other"),
    ("S20", "下载热门电影", "other"),
    ("S21", "播放热门电影再加入会议", "other"),
]


def stamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def main():
    destination = ROOT / "data" / "reports" / "冒烟记录.md"
    destination.parent.mkdir(exist_ok=True, parents=True)
    review = destination.with_name("识别样例复测.md")
    settings = load()
    if (
        destination.exists()
        and ("- 模型：本机 Ollama / " + settings.model + "\n")
        not in destination.read_text()
    ):
        raise RuntimeError("模型变更，需核对已有记录")
    lines = [
        "# 播放识别与会议回归",
        "",
        f"{stamp()} · 本机 Ollama / {settings.model} · 只核对到确认页，未执行入会、建会或播放。",
        "",
        "由冒烟脚本自动更新。S1–S13 回归会议任务，S14–S21 检查播放及拒绝边界。",
        "",
        "| ID | 脱敏示例 | 模型意图 | 确认前结果 | 回归 |",
        "| --- | --- | --- | --- | --- |",
    ]
    good = 0
    import dataclasses
    import re

    calls = []
    with tempfile.TemporaryDirectory(dir=DATA / "tmp") as tmp:
        s = dataclasses.replace(settings, folder=Path(tmp), hosts=("testserver",))
        with TestClient(
            create_app(s, report=calls.append),
            base_url="https://testserver",
            headers={"Origin": "https://testserver"},
        ) as client:
            assert (
                client.post("/api/v1/login", json={"code": s.invite}).status_code == 200
            )
            for key, example, expected in CASES:
                calls.clear()
                response = client.post("/api/v1/tasks", json={"text": example})
                doc = response.json()
                result = "错误"
                ok = False
                if response.status_code == 200:
                    check = client.get("/api/v1/tasks/" + doc["id"]).json()
                    if expected == "play":
                        same = check["kind"] == "play" and check["number"] is None
                        result = "待确认，播放热门电影" if same else "播放类型错误"
                    elif expected == "create":
                        same = check["number"] is None and check["kind"] == "create"
                        result = "待确认，快速建会" if same else "建会类型错误"
                    else:
                        same = (
                            expected == "join"
                            and check["kind"] == "join"
                            and check["number"] == re.sub(r"\D", "", example)
                        )
                        result = "待确认，号码一致" if same else "类型或号码不一致"
                    ok = (
                        same
                        and check["phase"] == "draft"
                        and check["recognition"] == "model"
                    )
                    assert (
                        client.post(
                            "/api/v1/tasks/" + doc["id"] + "/cancel", json={}
                        ).status_code
                        == 200
                    )
                elif doc.get("error", {}).get("code") == "UNRECOGNIZED":
                    result = "无法识别，请重试"
                    ok = expected == "other"
                expected_intent = "join" if key == "S7" else expected
                ok = bool(ok and calls and calls[-1]["intent"] == expected_intent)
                good += int(ok)
                pred = calls[-1]["intent"] if calls else None
                lines.append(
                    "| "
                    + key
                    + " | "
                    + re.sub(
                        r"[0-9][0-9 -]+",
                        "〈示例号码〉" if key != "S7" else "〈四位短号〉",
                        example,
                    )
                    + " | "
                    + str(pred or "未得到输出")
                    + " | "
                    + result
                    + (" | 通过 |" if ok else " | 待查 |")
                )
                print(key, pred, result, "通过" if ok else "待查", flush=True)
                for item in calls:
                    if not destination.exists():
                        destination.write_text(f"""# 冒烟记录（冒烟脚本自动写入，不得手填）
- 产品：龙虾脑
- 模型：本机 Ollama / {s.model}
- 写入时间：{stamp()}

| 时间 | 链路 | 请求 ID | 输入 token | 输出 token | 首字耗时 | 总耗时 | 结构校验 | 重试次数 | 结果 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
""")
                    verdict = (
                        "失败" if item["error"] else "通过" if ok else "瑕疵待打分"
                    )
                    schema = item["error"] or (
                        "重试合规" if item["retry"] else "首测合规"
                    )
                    with destination.open("a") as f:
                        f.write(
                            f"| {stamp()} | {key} 识别与确认前检查 | - | {item.get('prompt_eval_count', '-')} | {item.get('eval_count', '-')} | 非流式 | {item['ms']}ms | {schema} | {item['retry']} | {verdict} |\n"
                        )
    content = "\n".join(lines) + "\n"
    review.write_text(content)
    print("实际符合预期", good, "/", len(CASES))
    return 0 if good == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
