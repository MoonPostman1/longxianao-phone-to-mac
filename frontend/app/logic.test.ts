import { describe, it, expect, vi } from "vitest";
import {
  api,
  confirmation,
  hasDisplayReceipt,
  canCreate,
  createHint,
  quickText,
  deviceHelp,
  deviceText,
  formatNumber,
  watching,
  outcome,
  type Task,
} from "./logic";
import { resultText } from "./monitor/status";
describe("播放与会议指令", () => {
  it("手机和 Mac 看板均展示包含电影播放在内的四种终态回执", () => {
    for (const phase of ["played", "joined", "created", "failed"] as const)
      expect(hasDisplayReceipt(phase)).toBe(true);
    for (const phase of ["draft", "running", "observing", "check", "cancelled"] as const)
      expect(hasDisplayReceipt(phase)).toBe(false);
  });
  it("确认播放的授权不能被建会勾选框或空请求替代", () => {
    expect(confirmation("play", false)).toEqual({ confirm_play: true });
    expect(confirmation("play", true)).toEqual({ confirm_play: true });
    expect(confirmation("create", true)).toEqual({ personal_off: true });
    expect(confirmation("join", false)).toEqual({});
  });
  it("手机和 Mac 的播放结果用同一口径，成功与失败都停止查询", () => {
    for (const phase of ["played", "failed"] as const) {
      const record = { kind: "play", phase, message: "", at: 1 } as const;
      const task = { kind: "play", phase } as Task;
      expect(outcome(task)).toBe(phase === "played" ? "已开始播放" : "播放失败");
      expect(resultText(record)).toBe(outcome(task));
      expect(watching(task)).toBe(false);
    }
  });
  it("主页未暴露入口时引导打开空白表单，不把识别到表单当作已加入", () => {
    expect(deviceHelp.controls).toContain("点「加入会议」");
    expect(deviceHelp.controls).toContain("保持号码栏为空");
    expect(deviceText.form).toBe("已打开入会窗口");
    expect(deviceHelp.form).toBeUndefined();
  });
  it("建会只在两项开关均已确认关闭且本人核对个人号后可提交", () => {
    for (const status of [...(Object.keys(quickText) as Array<keyof typeof quickText>), null, undefined]) {
      expect(canCreate(status, false)).toBe(false);
      expect(canCreate(status, true)).toBe(status === "ready");
    }
  });
  it("开关读不到时提供恢复方法，不断言麦克风已打开", () => {
    expect(createHint("create_media")).toContain("空闲时退出并重新打开");
    expect(createHint("home")).toContain("常规设置");
    expect(quickText.create_media).toContain("还未确认");
  });
  it("保留号码前导零", () => {
    expect(formatNumber("0123456789")).toBe("012 345 6789");
  });
  it("普通号分组", () => {
    expect(formatNumber("123456789")).toBe("123 456 789");
  });
  it("建会结论和入会结论区分，核对中持续查原任务", () => {
    expect(outcome({ kind: "create", phase: "failed" } as Task)).toBe("建会失败");
    expect(outcome({ kind: "create", phase: "created" } as Task)).toBe("已创建");
    expect(watching({ kind: "create", phase: "created" } as Task)).toBe(false);
    expect(watching({ kind: "create", phase: "check" } as Task)).toBe(true);
    expect(formatNumber("001234567")).toBe("001 234 567");
  });
  it("完成或待确认时不轮询", () => {
    for (const phase of ["draft", "cancelled", "joined", "failed"])
      expect(watching({ phase } as Task)).toBe(false);
  });
  it("观察和待核对继续查原任务", () => {
    for (const phase of ["running", "observing", "check"]) expect(watching({ phase } as Task)).toBe(true);
  });
  it("停止跟踪不表示已退出会议", () =>
    expect(outcome({ phase: "cancelled", reason: "stopped" } as Task)).toBe("已停止跟踪"));
  it("校验失败只显示服务给出的业务消息", async () => {
    vi.stubGlobal("fetch", async () =>
      Response.json({ error: { code: "UNRECOGNIZED", message: "无法识别，请重试" } }, { status: 422 }),
    );
    try {
      await expect(api("/tasks", { text: "未知" })).rejects.toMatchObject({
        code: "UNRECOGNIZED",
        message: "无法识别，请重试",
      });
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
