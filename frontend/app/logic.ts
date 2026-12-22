export type Phase =
  "draft" | "running" | "observing" | "check" | "failed" | "joined" | "created" | "played" | "cancelled";
export type Task = {
  kind: "join" | "create" | "play";
  video_title?: string | null;
  progress_ms?: number | null;
  id: string;
  phase: Phase;
  message: string;
  reason: string;
  number: string | null;
  text: string | null;
  summary: string;
  created: number;
  confirmed: number | null;
  ended: number | null;
  recognition: "model" | "rules";
};
export type Device =
  "ready" | "closed" | "permission" | "unavailable" | "missing" | "busy" | "logged_out" | "controls" | "form";
export const quickText = {
  home: "已找到主页，待核对音视频",
  ready: "主页就绪，入会音视频已关",
  create_busy: "请先核实是否已有会议",
  create_home: "请恢复腾讯会议主页",
  create_media: "还未确认入会麦克风和摄像头均已关闭",
  create_login: "请先打开并登录腾讯会议",
  create_permission: "建会助手待授权",
  create_capture: "请核对屏幕读取权限",
  create_focus: "请保持主页可见",
  create_ocr: "请放大腾讯会议主页",
  unavailable: "建会助手暂不可用",
};
export type QuickState = keyof typeof quickText;
export type State = { device: Device; quick?: QuickState | null; task: Task | null };
export function canCreate(quick: State["quick"], personalOff: boolean) {
  return quick === "ready" && personalOff;
}

export function createHint(quick: State["quick"]) {
  switch (quick) {
    case "ready":
      return "保留常规设置窗口。确认后仅在本机识别主页按钮，请勿移动鼠标。";
    case "home":
      return "在 Mac 打开「腾讯会议 → 偏好设置 → 常规设置」，关闭入会麦克风和摄像头，保留窗口。";
    case "create_media":
      return "请在常规设置关闭两项入会开关。若已关闭仍未就绪，请在空闲时退出并重新打开腾讯会议，再打开常规设置，保持列表在顶部。";
    case "create_permission":
    case "create_capture":
      return "在 Mac 打开「授权建会助手.command」，检查辅助功能和屏幕读取权限。";
    case "create_busy":
      return "请先在 Mac 核对当前会议或日程，避免重复建会。";
    case "unavailable":
      return "请检查手机与 Mac 的连接及建会助手。此页会自动复查。";
    case undefined:
    case null:
      return "保持手机页面打开，检查期间不会建会。";
    default:
      return "请在 Mac 恢复空闲的腾讯会议主页并打开常规设置。此页会自动复查。";
  }
}
export const label: Record<Phase, string> = {
  draft: "等待确认",
  running: "执行中",
  observing: "执行中",
  check: "结果待核对",
  failed: "入会失败",
  cancelled: "已取消",
  joined: "已加入",
  created: "已创建",
  played: "已开始播放",
};
export const deviceText: Record<Device, string> = {
  ready: "已识别入会入口",
  closed: "确认后将打开腾讯会议",
  permission: "入会助手待授权",
  missing: "未找到入会助手",
  unavailable: "入会助手暂不可用",
  busy: "正在会议中",
  logged_out: "腾讯会议未登录",
  controls: "未识别入会入口",
  form: "已打开入会窗口",
};
export const deviceHelp: Partial<Record<Device, string>> = {
  permission: "在 Mac 上双击「授权入会助手.command」，开启辅助功能后刷新连接。",
  missing: "请检查龙虾脑项目里的入会助手是否已安装。",
  unavailable: "请在 Mac 上检查入会助手，然后刷新连接。",
  logged_out: "请先在 Mac 上登录腾讯会议，再刷新连接。",
  busy: "请先在 Mac 上处理当前会议，再刷新连接。",
  controls: "加入时在 Mac 点「加入会议」，保持号码栏为空。建会时打开主页和常规设置。",
};
export function formatNumber(number: string) {
  return number.length === 10
    ? number.replace(/^(\d{3})(\d{3})(\d{4})$/, "$1 $2 $3")
    : number.replace(/(\d{3})(?=\d)/g, "$1 ");
}
export function watching(t: Task | null) {
  return !!t && ["running", "observing", "check"].includes(t.phase);
}
export function hasDisplayReceipt(phase: Phase) {
  return phase === "joined" || phase === "created" || phase === "played" || phase === "failed";
}
export const movieExample = "搜索一部热门电影并播放相关视频";
export function confirmation(kind: Task["kind"], personalOff: boolean) {
  if (kind === "play") return { confirm_play: true };
  if (kind === "create") return { personal_off: personalOff };
  return {};
}
export function outcome(t: Task) {
  if (t.reason === "stopped") return "已停止跟踪";
  if (t.kind === "play" && t.phase === "failed") return "播放失败";
  if (t.kind === "create" && t.phase === "failed") return "建会失败";
  return label[t.phase];
}
export class Fault extends Error {
  constructor(
    public code: string,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(path: string, data?: unknown, timeout = 33000): Promise<T> {
  const resp = await fetch("/api/v1" + path, {
    method: data ? "POST" : "GET",
    headers: data ? { "Content-Type": "application/json" } : undefined,
    body: data ? JSON.stringify(data) : undefined,
    cache: "no-store",
    signal: AbortSignal.timeout(timeout),
  });
  const result = await resp.json();
  if (!resp.ok) throw new Fault(result.error.code, result.error.message);
  return result;
}
