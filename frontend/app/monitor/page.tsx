"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Check,
  Copy,
  Cpu,
  History,
  ListChecks,
  MessageCircleMore,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Video,
  X,
} from "lucide-react";
import { Lobster } from "../brand";
import { deviceHelp, deviceText, hasDisplayReceipt, quickText } from "../logic";
import { Devices } from "./devices";
import { connection, formatTime, resultText, type Status } from "./status";
import s from "./monitor.module.css";

function Pair({ state, close }: { state: Status; close: () => void }) {
  const modal = useRef<HTMLDialogElement>(null);
  const [copied, setCopied] = useState("");
  useEffect(() => {
    modal.current?.showModal();
  }, []);
  async function copy() {
    try {
      await navigator.clipboard.writeText(state.address);
      setCopied("已复制地址");
    } catch {
      setCopied("请选中上方地址复制");
    }
  }
  return (
    <dialog className={s.pair} ref={modal} aria-labelledby="pairTitle" onClose={close}>
      <button className={s.cross} aria-label="关闭" onClick={() => modal.current?.close()}>
        <X size={20} />
      </button>
      <h2 id="pairTitle">连接手机</h2>
      <p>手机和 Mac 连接同一可信 Wi-Fi，用手机扫码。</p>
      <div role="img" aria-label="手机连接地址二维码" className={s.qr} />
      <div className={s.address}>
        <code>{state.address}</code>
        <button type="button" aria-label="复制地址" title="复制地址" onClick={() => void copy()}>
          {copied === "已复制地址" ? <Check size={17} /> : <Copy size={17} />}
        </button>
      </div>
      <div role="status" className={s.copyNote}>
        {copied}
      </div>
      <div className={s.guide}>
        {state.login
          ? "已登录的手机直接刷新原网页即可。换设备登录会让原设备退出。"
          : "点击 Mac 菜单栏的「龙虾脑 → 查看邀请码」，将弹窗里的邀请码填入手机网页。"}
        <details>
          <summary>首次配对与证书核对</summary>从 Mac 的项目文件夹「data →
          lan-tls」只传送「龙虾脑本机连接.cer」到自己的手机。核对来源和 SHA-256
          指纹后按 README 的步骤配对。遇到证书警告请停止。
          <code>{state.fingerprint}</code>
        </details>
      </div>
    </dialog>
  );
}

function Services({ state }: { state?: Status }) {
  const device = state?.device;
  const quick = state?.quick;
  const showQuick =
    state?.current?.kind === "create" || (!state?.current && !!quick && device === "controls");
  const ready = showQuick ? quick === "ready" : device === "form" || device === "ready";
  const available = state?.model_ready;
  const checking = state?.current && state.current.kind !== "play" && state.current.phase !== "draft";
  return (
    <section className={s.panel}>
      <h2>设备与服务</h2>
      <div className={s.item}>
        <i>
          <Smartphone size={21} />
        </i>
        <div>
          <b>手机网页</b>
          <p>
            {!state
              ? "暂时无法读取"
              : state.seen
                ? "最近响应 " + formatTime(state.seen)
                : state.login
                  ? "登录于 " + formatTime(state.login)
                  : "请扫码登录"}
          </p>
        </div>
        <span data-tone={state?.phone === "online" ? "green" : state?.login ? "amber" : ""}>
          {!state ? "—" : state.login ? "已登录" : "未登录"}
        </span>
      </div>
      <div className={s.item}>
        <i>
          <Video size={21} />
        </i>
        <div>
          <b>腾讯会议</b>
          <p>
            {!state
              ? "暂时无法读取"
              : device === "busy"
                ? deviceText.busy
                : showQuick && quick
                  ? checking
                    ? "正在核对建会结果"
                    : "快速建会 · " + quickText[quick]
                  : checking && device === "controls"
                    ? "正在核对客户端状态"
                    : device
                      ? (deviceHelp[device] ?? deviceText[device])
                      : "正在检查窗口"}
          </p>
        </div>
        <span data-tone={ready ? "green" : device ? "amber" : ""}>
          {!state
            ? "—"
            : ready
              ? "已就绪"
              : !device
                ? "检测中"
                : device === "busy"
                  ? "会议中"
                  : device === "closed"
                    ? "未启动"
                    : "需检查"}
        </span>
      </div>
      <div className={s.item}>
        <i>
          <Cpu size={21} />
        </i>
        <div>
          <b>本机模型</b>
          <p>{state ? "Ollama · " + state.model : "暂时无法读取"}</p>
        </div>
        <span data-tone={available ? "green" : available === false ? "amber" : ""}>
          {!state ? "—" : available == null ? "检测中" : available ? "可用" : "不可用"}
        </span>
      </div>
    </section>
  );
}

function Tasks({ state }: { state?: Status }) {
  const task = state?.current;
  const latest = state?.latest;
  return (
    <section className={s.panel}>
      <h2>
        {task?.kind === "play"
          ? "播放任务"
          : task?.kind === "create"
            ? "建会任务"
            : task
              ? "入会任务"
              : "最近任务"}
      </h2>
      <div className={s.work}>
        <div className={s.bubble}>{task ? <ListChecks size={26} /> : <MessageCircleMore size={26} />}</div>
        <div aria-live="polite">
          <h3>{!state ? "任务状态未知" : task ? resultText(task) : "等待手机发送指令"}</h3>
          <p>
            {!state
              ? "连接恢复后自动更新。"
              : task?.message ||
                (task?.kind === "play"
                  ? task.phase === "draft"
                    ? "等待手机确认播放，尚未开始搜索。"
                    : "正在搜索热门电影并核实播放进度。"
                  : task?.phase === "draft"
                    ? task.kind === "create"
                      ? "请在手机上核对建会设置，确认后才会执行。"
                      : "请在手机上核对会议号，确认后才会执行。"
                    : task
                      ? task.kind === "create"
                        ? "正在核对新会议和本次会议号。"
                        : "正在核对 Mac 上的实际入会结果。"
                      : "在手机上选择播放电影、加入会议或创建会议。")}
          </p>
        </div>
      </div>
      <div className={s.result}>
        <History size={16} />
        最近结果
        <strong>{!state ? "—" : latest ? resultText(latest) : "暂无记录"}</strong>
        {latest && <time>{formatTime(latest.at)}</time>}
      </div>
      {latest?.message && <p className={s.reason}>{latest.message}</p>}
      {latest && hasDisplayReceipt(latest.phase) && (
        <p className={s.reason} role="status">
          {state?.displayed
            ? `手机已显示「${resultText(latest)}」 · ${formatTime(state.displayed.at)}`
            : "暂未收到手机页面回执"}
          {state?.displayed?.elapsed_ms != null && (
            <span
              style={{ whiteSpace: "nowrap" }}
            >{` · 执行中用时 ${(state.displayed.elapsed_ms / 1000).toFixed(2)} 秒`}</span>
          )}
        </p>
      )}
    </section>
  );
}

export default function Monitor() {
  const [state, setState] = useState<Status>();
  const [failed, setFailed] = useState(false);
  const [pairing, setPairing] = useState(false);
  const [manual, setManual] = useState(false);
  const request = useRef<AbortController | null>(null);
  const read = useCallback(async () => {
    if (request.current || document.hidden) return;
    const controller = new AbortController();
    request.current = controller;
    const timer = window.setTimeout(() => controller.abort(), 3500);
    try {
      const res = await fetch("/status", {
        cache: "no-store",
        credentials: "omit",
        signal: controller.signal,
      });
      if (!res.ok) throw Error("offline");
      const next: Status = await res.json();
      if (typeof next?.time !== "number" || !Object.hasOwn(connection, next.phone)) throw Error("status");
      if (request.current === controller) {
        setState(next);
        setFailed(false);
      }
    } catch {
      if (request.current === controller) {
        setState(undefined);
        setPairing(false);
        setFailed(true);
      }
    } finally {
      clearTimeout(timer);
      if (request.current === controller) request.current = null;
    }
  }, []);
  useEffect(() => {
    void Promise.resolve().then(read);
    const timer = setInterval(read, 2000);
    document.addEventListener("visibilitychange", read);
    window.addEventListener("online", read);
    return () => {
      clearInterval(timer);
      request.current?.abort();
      request.current = null;
      document.removeEventListener("visibilitychange", read);
      window.removeEventListener("online", read);
    };
  }, [read]);
  const mode = state?.phone ?? (failed ? "lost" : "pending");
  const [headline, help, phone] = connection[mode];
  const online = mode === "online";
  return (
    <div className={s.wrap}>
      <header className={s.bar}>
        <div className="logo">
          <Lobster small />
          龙虾脑<span>连接状态</span>
        </div>
        <div className={s.actions}>
          <button
            aria-label="刷新连接状态"
            title="刷新连接状态"
            onClick={() => {
              void read();
              setManual(true);
              setTimeout(() => setManual(false), 650);
            }}
          >
            <RefreshCw className={manual ? "spin" : ""} size={16} />
            <span>{state ? "更新于 " + formatTime(state.time) : failed ? "正在重连" : "正在检测"}</span>
          </button>
          <button className={s.cta} disabled={!state} onClick={() => setPairing(true)}>
            <QrCode size={18} />
            连接手机
          </button>
        </div>
      </header>
      <main>
        <section className={s.hero}>
          <div role="status" className={s.title}>
            <h1>
              <i data-tone={online ? "green" : failed ? "red" : "amber"} />
              {headline}
            </h1>
            <p>{help}</p>
          </div>
          <Devices online={online} alive={!!state} phone={phone} waiting={mode === "pending"} />
        </section>
        <div className={s.panels}>
          <Services state={state} />
          <Tasks state={state} />
        </div>
      </main>
      <footer className={s.footer}>
        <ShieldCheck size={15} />
        仅这台 Mac 可见 · 每 2 秒自动刷新
      </footer>
      {pairing && state && <Pair state={state} close={() => setPairing(false)} />}
    </div>
  );
}
