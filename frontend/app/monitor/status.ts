import { label, type Device, type Phase, type QuickState } from "../logic";

export type Phone = "unpaired" | "waiting" | "online" | "silent";
export type Result = { kind?: "join" | "create" | "play"; phase: Phase; message: string; at: number };
export type Status = {
  time: number;
  address: string;
  fingerprint: string;
  phone: Phone;
  login: number | null;
  seen: number | null;
  device: Device | null;
  quick?: QuickState | null;
  model: string;
  model_ready: boolean | null;
  current: Result | null;
  latest: Result | null;
  displayed: { at: number; elapsed_ms: number | null } | null;
};
export const connection = {
  unpaired: ["等待手机连接", "在右上角点「连接手机」，用手机扫码登录。", "未登录"],
  waiting: ["已登录，等待手机响应", "请在手机上刷新龙虾脑网页，并保持页面打开。", "待响应"],
  online: ["手机已连接", "手机和 Mac 正在通信，确认后可在这里查看进度和回执。", "在线"],
  silent: ["手机暂时没有响应", "登录仍有效。请切回手机网页，检查 Wi-Fi 或刷新页面。", "暂无响应"],
  lost: ["Mac 服务连接中断", "正在自动重连。如已退出服务，请重新打开「启动龙虾脑」。", "未知"],
  pending: ["正在检查连接", "正在读取这台 Mac 的状态。", "检测中"],
};
export function formatTime(at: number | null | undefined) {
  if (!at) return "—";
  return new Date(at * 1000).toLocaleTimeString("zh-CN", { hourCycle: "h23" });
}
export function resultText(item: Result) {
  if (item.phase === "cancelled" && item.message.includes("停止跟踪")) return "已停止跟踪";
  if (item.kind === "play" && item.phase === "failed") return "播放失败";
  if (item.kind === "create" && item.phase === "failed") return "建会失败";
  return label[item.phase];
}
