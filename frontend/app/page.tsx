"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  Check,
  Monitor,
  Video,
  Film,
  Play,
  Plus,
  LockKeyhole,
  LogOut,
  History,
  RefreshCw,
  ShieldCheck,
  AlertCircle,
  KeyRound,
  X,
  LoaderCircle,
  PencilLine,
  Wifi,
  MessagesSquare,
  CheckCircle2,
} from "lucide-react";
import { Illustration, Lobster } from "./brand";
import {
  api,
  confirmation,
  movieExample,
  deviceText,
  deviceHelp,
  quickText,
  canCreate,
  createHint,
  Fault,
  formatNumber,
  outcome,
  hasDisplayReceipt,
  watching,
  type Device,
  type State,
  type Task,
} from "./logic";

function Records({ rows }: { rows: Task[] }) {
  const [more, setMore] = useState(false);
  return (
    <section className="box logs">
      <div className="flex items-center gap-2">
        <History size={18} />
        <h2>执行记录</h2>
        <span className="ml-auto small">近 7 天</span>
      </div>
      {!rows.length ? (
        <div className="empty">
          <MessagesSquare size={24} />
          <p>暂无执行记录</p>
        </div>
      ) : (
        (more ? rows : rows.slice(0, 4)).map((item) => (
          <details key={item.id}>
            <summary>
              <span className={"dot " + item.phase} />
              <span className="grow">{outcome(item)}</span>
              <time>
                {new Date(item.created * 1000).toLocaleString("zh-CN", {
                  month: "numeric",
                  day: "numeric",
                  hour: "2-digit",
                  minute: "2-digit",
                  hour12: false,
                })}
              </time>
              <ChevronDown size={14} />
            </summary>
            <div className="logtext">
              <p>{item.summary}</p>
              {item.video_title && <p>《{item.video_title}》</p>}
              <p>{item.message}</p>
            </div>
          </details>
        ))
      )}
      {rows.length > 4 && (
        <button className="link" onClick={() => setMore(!more)}>
          {more ? "收起" : "查看全部 " + rows.length + " 条"}
        </button>
      )}
    </section>
  );
}

// The tab retains only an opaque identifier, never the instruction or number.
function tracked(id?: string | null) {
  try {
    if (id === null) sessionStorage.removeItem("meeting.pending");
    else if (id) sessionStorage.setItem("meeting.pending", id);
    return sessionStorage.getItem("meeting.pending");
  } catch {
    return null;
  }
}

export default function Home() {
  const [logged, setLogged] = useState<boolean | null>(null);
  const [signal, setSignal] = useState<"checking" | "live" | "lost">("checking");
  const [code, setCode] = useState(""),
    [text, setText] = useState("");
  const [quick, setQuick] = useState<State["quick"]>(null);
  const [device, setDevice] = useState<Device>("unavailable");
  const [task, setTask] = useState<Task | null>(null);
  const [rows, setRows] = useState<Task[]>([]);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [offline, setOffline] = useState(false);
  const [elapsed, setElapsed] = useState<number | null>(null);
  const [personalOff, setPersonalOff] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null),
    editor = useRef<HTMLTextAreaElement>(null);
  const lock = useRef(false),
    lastInput = useRef("");
  const clear = useCallback(() => {
    tracked(null);
    setSignal("checking");
    setPersonalOff(false);
    setCode("");
    setText("");
    setTask(null);
    setLogged(false);
    setRows([]);
    setElapsed(null);
    lastInput.current = "";
    setOffline(false);
  }, []);
  const problem = useCallback(
    (e: unknown) => {
      if (e instanceof Fault) {
        if (e.code === "SESSION") clear();
        if (e.code === "UNRECOGNIZED") {
          dialog.current?.showModal();
          return;
        }
        setError(e.message);
      } else {
        setOffline(true);
        setError("与 Mac 的连接中断，请检查网络后重新获取状态。");
      }
    },
    [clear],
  );
  const refresh = useCallback(async () => {
    const state = await api<State>("/state");
    const restore = tracked();
    const log = await api<{ items: Task[] }>("/logs");
    const pending =
      !state.task && restore && log.items.find((item) => item.id === restore && item.phase === "created");
    const delivered = pending ? await api<Task>("/tasks/" + pending.id) : null;
    setDevice(state.device);
    setQuick(state.quick);
    setRows(log.items);
    setLogged(true);
    setOffline(false);
    setCode("");
    setTask((prev) => {
      const id = prev?.id ?? restore;
      const final = log.items.find((t) => t.id === id);
      if (state.task && state.task.id !== id) return state.task;
      if (prev?.phase === "created" && prev.number && !state.task) return prev;
      return delivered ?? final ?? state.task ?? null;
    });
  }, []);
  useEffect(() => {
    let alive = true;
    void Promise.resolve()
      .then(refresh)
      .catch((e) => {
        if (alive) {
          if (e instanceof Fault && e.code === "SESSION") {
            clear();
          } else {
            setLogged(false);
            problem(e);
          }
        }
      });
    return () => {
      alive = false;
    };
  }, [clear, problem, refresh]);
  useEffect(() => {
    if (!logged) return;
    let stopped = false;
    let inFlight = false;
    async function ping() {
      if (document.hidden || stopped || inFlight) return;
      inFlight = true;
      try {
        await api("/heartbeat", {}, 4000);
        if (!stopped) setSignal("live");
      } catch (e) {
        if (stopped) return;
        if (e instanceof Fault && e.code === "SESSION") problem(e);
        else setSignal("lost");
      } finally {
        inFlight = false;
      }
    }
    void ping();
    const timer = setInterval(ping, 5000);
    document.addEventListener("visibilitychange", ping);
    window.addEventListener("online", ping);
    return () => {
      stopped = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", ping);
      window.removeEventListener("online", ping);
    };
  }, [logged, problem]);
  // The general settings list is virtualized. A checked consent box alone
  // cannot tell us whether both switches are still readable and off.
  const draftId = logged && task?.kind === "create" && task.phase === "draft" ? task.id : null;
  useEffect(() => {
    if (!draftId) return;
    let stopped = false;
    let generation = 0;
    let timer: ReturnType<typeof setTimeout>;
    async function check() {
      if (stopped || document.hidden) return;
      const request = ++generation;
      const stale = () => stopped || request !== generation || document.hidden || lock.current;
      try {
        if (lock.current) return;
        const state = await api<State>("/state", undefined, 5000);
        if (stale()) return;
        if (state.task?.id !== draftId || state.task.phase !== "draft") {
          setQuick(null);
          setPersonalOff(false);
          await refresh();
          return;
        }
        setQuick(state.quick ?? "unavailable");
      } catch (e) {
        if (stale()) return;
        setQuick("unavailable");
        if (e instanceof Fault && e.code === "SESSION") problem(e);
      } finally {
        if (!stopped && request === generation && !document.hidden) timer = setTimeout(check, 2400);
      }
    }
    function recheck() {
      ++generation;
      clearTimeout(timer);
      setQuick(null);
      if (navigator.onLine) void check();
      else setQuick("unavailable");
    }
    void check();
    document.addEventListener("visibilitychange", recheck);
    window.addEventListener("online", recheck);
    window.addEventListener("offline", recheck);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", recheck);
      window.removeEventListener("online", recheck);
      window.removeEventListener("offline", recheck);
    };
  }, [draftId, problem, refresh]);
  const watchingId = task && watching(task) ? task.id : null;
  useEffect(() => {
    if (!watchingId) return;
    tracked(watchingId);
    let closed = false;
    let inFlight = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      if (closed || inFlight || document.hidden) return;
      clearTimeout(timer);
      inFlight = true;
      try {
        const t = await api<Task>("/tasks/" + watchingId, undefined, 5000);
        if (closed || t.id !== watchingId) return;
        setOffline(false);
        setError("");
        setTask((prev) => (prev?.id === t.id ? t : prev));
        if (!watching(t)) {
          // An unavailable log endpoint must never hold back the final result.
          setRows((prev) => [{ ...t, number: null, text: null }, ...prev.filter((row) => row.id !== t.id)]);
          return;
        }
      } catch (e) {
        if (closed) return;
        if (e instanceof Fault && e.code === "SESSION") {
          problem(e);
          return;
        }
        setOffline(true);
      } finally {
        inFlight = false;
      }
      if (!closed) timer = setTimeout(poll, 1100);
    }
    timer = setTimeout(poll, 1100);
    document.addEventListener("visibilitychange", poll);
    window.addEventListener("online", poll);
    window.addEventListener("pageshow", poll);
    return () => {
      closed = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", poll);
      window.removeEventListener("online", poll);
      window.removeEventListener("pageshow", poll);
    };
  }, [watchingId, problem]);
  useEffect(() => {
    if (!logged || !task || !hasDisplayReceipt(task.phase)) return;
    if (task.phase === "created" && !task.number) return;
    const receipt = { id: task.id, phase: task.phase, elapsed_ms: elapsed };
    let stopped = false;
    let sending = false;
    let delivered = false;
    let frame = 0;
    let retry: ReturnType<typeof setTimeout>;
    async function send() {
      if (document.hidden || stopped || sending || delivered) return;
      sending = true;
      try {
        await api("/displayed", receipt, 4000);
        delivered = true;
      } catch (e) {
        if (e instanceof Fault && e.code === "SESSION") problem(e);
        else if (!stopped && !(e instanceof Fault)) retry = setTimeout(visible, 3000);
      } finally {
        sending = false;
      }
    }
    function visible() {
      cancelAnimationFrame(frame);
      clearTimeout(retry);
      if (!document.hidden && !stopped && !delivered) {
        frame = requestAnimationFrame(() => {
          frame = requestAnimationFrame(send);
        });
      }
    }
    visible();
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("online", visible);
    return () => {
      stopped = true;
      cancelAnimationFrame(frame);
      clearTimeout(retry);
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("online", visible);
    };
  }, [task, elapsed, logged, problem]);
  async function act(f: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await f();
      setOffline(false);
    } catch (e) {
      if (e instanceof Fault && ["ACTIVE", "STALE"].includes(e.code)) {
        await refresh().catch(problem);
      }
      problem(e);
    } finally {
      setBusy(false);
      lock.current = false;
    }
  }
  function reset(input = "") {
    setPersonalOff(false);
    tracked(null);
    setTask(null);
    setElapsed(null);
    setError("");
    setText(input);
    lastInput.current = "";
    requestAnimationFrame(() => editor.current?.focus());
  }
  function dismiss(edit = false) {
    if (!task) return;
    void act(async () => {
      await api("/tasks/" + task.id + "/cancel", {});
      reset(edit ? (task.text ?? "") : "");
      const logs = await api<{ items: Task[] }>("/logs");
      setRows(logs.items);
    });
  }
  function confirm(t: Task) {
    if (t.kind === "create" && !canCreate(quick, personalOff)) return;
    const start = performance.now();
    void act(async () => {
      lastInput.current = t.text ?? "";
      tracked(t.id);
      const accepted = await api<Task>("/tasks/" + t.id + "/confirm", confirmation(t.kind, personalOff));
      setTask(accepted);
      setText("");
      if (accepted.phase === "running")
        requestAnimationFrame(() =>
          requestAnimationFrame(() => setElapsed(Math.round(performance.now() - start))),
        );
    });
  }
  const err = error && (
    <div role="alert" className="error">
      <AlertCircle size={16} />
      <span>{error}</span>
      {offline && (
        <button type="button" onClick={() => void act(refresh)}>
          重连
        </button>
      )}
    </div>
  );
  const spinner = <LoaderCircle className="spin" size={18} />;
  const creating = task?.kind === "create";
  const movie = task?.kind === "play";
  const needsHelp = movie
    ? null
    : creating
      ? task.reason === "create_media"
        ? createHint("create_media")
        : null
      : deviceHelp[device];
  const macLabel = movie
    ? task.phase === "draft"
      ? "独立 Chrome 窗口 · 默认静音"
      : task.phase === "played"
        ? "已核实播放进度"
        : task.phase === "failed"
          ? "本次播放未完成"
          : "正在查找并播放影片"
    : creating
      ? task.phase === "draft"
        ? quick
          ? quickText[quick]
          : "正在核对 Mac 设置"
        : task.phase === "created"
          ? "腾讯会议已创建"
          : task.phase === "failed"
            ? "请按建会提示检查"
            : "正在核对建会结果"
      : deviceText[device];
  return (
    <div className="shell">
      <header>
        <div className="logo">
          <Lobster small />
          龙虾脑
        </div>
        {logged ? (
          <button
            className="plain"
            disabled={busy}
            onClick={() =>
              void act(async () => {
                await api("/logout", {});
                clear();
              })
            }
          >
            <LogOut size={16} />
            退出登录
          </button>
        ) : (
          <span className="network">
            <Wifi size={16} />
            局域网连接
          </span>
        )}
      </header>
      {logged === null ? (
        <main className="loading">{spinner}连接中</main>
      ) : !logged ? (
        <main className="intro">
          <div className="login box">
            <div className="picture">
              <Illustration />
              <p>手机确认，Mac 开会或播放电影</p>
            </div>
            <form
              className="pair"
              onSubmit={(e) => {
                e.preventDefault();
                void act(async () => {
                  await api("/login", { code });
                  await refresh();
                });
              }}
            >
              <h1>连接你的 Mac</h1>
              <p className="muted">输入这台 Mac 上的 10 位邀请码</p>
              <label htmlFor="pass">邀请码</label>
              <div className="code">
                <KeyRound size={18} />
                <input
                  id="pass"
                  type="password"
                  autoCapitalize="characters"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="输入邀请码"
                  maxLength={12}
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                />
              </div>
              {err}
              <button className="primary" disabled={busy || !code.trim()}>
                {busy ? (
                  spinner
                ) : (
                  <>
                    连接设备
                    <ArrowRight size={19} />
                  </>
                )}
              </button>
              <button
                type="button"
                className="link helpToggle"
                aria-expanded={showHelp}
                onClick={() => setShowHelp(!showHelp)}
              >
                在哪里查看邀请码？
                <ChevronDown size={15} />
              </button>
              {showHelp && (
                <p className="help">
                  点击 Mac 菜单栏的「龙虾脑 → 查看邀请码」，仅在本机弹窗查看。请勿转发或截图。
                </p>
              )}
            </form>
          </div>
          <p className="foot">
            <LockKeyhole size={14} />
            仅限同一可信网络内的设备
          </p>
        </main>
      ) : (
        <main className="workspace">
          <div className="pageTitle">
            <p className="tag">
              <span style={{ color: signal === "live" ? "var(--mint)" : "#bc8022" }} /> 龙虾脑 ·{" "}
              {signal === "live" ? "Mac 已连接" : signal === "lost" ? "Mac 连接中断，正在重连" : "检查连接中"}
            </p>
            <h1>{movie ? "电影播放" : creating ? "快速建会" : task ? "加入会议" : "控制我的 Mac"}</h1>
            <p className="muted">{task ? "在已连接的 Mac 上执行" : "播放热门电影、加入会议或快速建会。"}</p>
          </div>
          <div className="gridArea">
            <section className="box command" aria-live="polite">
              {!task ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void act(async () => {
                      setPersonalOff(false);
                      const draft = await api<Task>("/tasks", { text });
                      if (draft.kind === "create") setQuick(null);
                      setTask(draft);
                      setElapsed(null);
                    });
                  }}
                >
                  <div className="between">
                    <label htmlFor="cmd">输入指令</label>
                    <span className="small">{text.length} / 140</span>
                  </div>
                  <textarea
                    id="cmd"
                    ref={editor}
                    placeholder="例如，帮我播放一部热门电影"
                    spellCheck={false}
                    autoCorrect="off"
                    autoComplete="off"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    disabled={busy}
                    maxLength={140}
                  />
                  <div className="examples">
                    <button type="button" className="example" onClick={() => setText(movieExample)}>
                      <Film size={16} /> 播放电影
                    </button>
                    <button
                      type="button"
                      className="example"
                      onClick={() => {
                        setText("请帮我加入腾讯会议 ");
                        editor.current?.focus();
                      }}
                    >
                      <Video size={16} /> 加入会议
                    </button>
                    <button
                      type="button"
                      className="example"
                      onClick={() => {
                        setText("请帮我创建一个腾讯会议");
                        editor.current?.focus();
                      }}
                    >
                      <Plus size={16} /> 创建会议
                    </button>
                  </div>
                  <p className="note">加入会议请填 9 或 10 位会议号。请勿输入密码、链接或账号。</p>
                  <button className="primary" disabled={!text.trim() || busy}>
                    {busy ? (
                      <>{spinner}正在识别</>
                    ) : (
                      <>
                        核对指令 <ArrowRight size={18} />
                      </>
                    )}
                  </button>
                </form>
              ) : task.phase === "draft" ? (
                <div className="review">
                  <div className="between">
                    <h2>{movie ? "请核对播放内容" : creating ? "请核对建会信息" : "请核对入会信息"}</h2>
                    <button className="link" disabled={busy} onClick={() => dismiss(true)}>
                      <PencilLine size={15} />
                      修改
                    </button>
                  </div>
                  {movie ? (
                    <>
                      <div className="number quick-preview movie-preview">
                        <Film size={28} />
                        <strong>搜索并播放热门电影</strong>
                        <p>Internet Archive · 经典喜剧</p>
                      </div>
                      <p className="note">
                        确认后，Mac 会按下载量查找公开影片，在独立 Chrome
                        窗口静音播放一部。可在播放器打开声音。
                      </p>
                    </>
                  ) : creating ? (
                    <>
                      <div className="number quick-preview">
                        <Video size={26} />
                        <strong>创建一场快速会议</strong>
                        <p>使用随机会议号 · 不发送邀请</p>
                      </div>
                      <div className={"note preflight" + (quick === "ready" ? " ready" : "")} role="status">
                        <strong>
                          {quick === "ready" ? <CheckCircle2 size={17} /> : <Monitor size={17} />}
                          {macLabel}
                        </strong>
                        <p>{createHint(quick)}</p>
                      </div>
                      <label className="consent">
                        <input
                          type="checkbox"
                          checked={personalOff}
                          onChange={(e) => setPersonalOff(e.target.checked)}
                        />
                        我已核对「快速会议」下拉菜单，未勾选「使用个人会议号」
                      </label>
                    </>
                  ) : (
                    <>
                      <div className="number">
                        <span className="small">腾讯会议号</span>
                        <strong>{formatNumber(task.number ?? "")}</strong>
                        <p>
                          <Monitor size={15} />
                          在已连接的 Mac 上加入
                        </p>
                      </div>
                      <p className="note">确认后才会执行。入会时将检查麦克风和摄像头是否关闭。</p>
                    </>
                  )}
                  <div className="actions">
                    <button className="secondary" disabled={busy} onClick={() => dismiss()}>
                      取消
                    </button>
                    <button
                      className="primary"
                      disabled={busy || (task.kind === "create" && !canCreate(quick, personalOff))}
                      onClick={() => confirm(task)}
                    >
                      {busy ? spinner : movie ? <Play size={18} /> : <Video size={18} />}
                      {movie ? "确认播放" : creating ? "确认建会" : "确认入会"}
                    </button>
                  </div>
                </div>
              ) : (
                <div className={"result " + task.phase}>
                  <div className="statusIcon">
                    {task.phase === "joined" || task.phase === "created" || task.phase === "played" ? (
                      <CheckCircle2 size={33} />
                    ) : task.phase === "failed" || task.phase === "check" ? (
                      <AlertCircle size={32} />
                    ) : watching(task) ? (
                      <LoaderCircle className="spin" size={32} />
                    ) : (
                      <Check size={30} />
                    )}
                  </div>
                  <h2 role="status">{outcome(task)}</h2>
                  {task.phase === "played" && task.video_title ? (
                    <div className="film-result">
                      <span className="small">Mac 正片播放已核实</span>
                      <strong>{task.video_title}</strong>
                      <p>在 Mac 上使用播放器暂停或打开声音。</p>
                    </div>
                  ) : task.phase === "created" && task.number ? (
                    <div className="number delivered">
                      <span className="small">本次腾讯会议号</span>
                      <strong>{formatNumber(task.number)}</strong>
                      <p>仅本页可见，离开后请在 Mac 查看。</p>
                    </div>
                  ) : (
                    <p>
                      {task.phase === "created"
                        ? "会议已创建，请在 Mac 腾讯会议查看号码。"
                        : task.message ||
                          (movie
                            ? "Mac 正在搜索热门电影并核实播放进度，请保持本页打开。"
                            : task.kind === "create"
                              ? "正在等待 Mac 返回新会议号，请保持本页打开。"
                              : "正在核对 Mac 上的腾讯会议状态，请稍候。")}
                    </p>
                  )}
                  {elapsed !== null && (
                    <span className="small">执行中状态已显示 · {(elapsed / 1000).toFixed(2)} 秒</span>
                  )}
                  {watching(task) ? (
                    <>
                      {offline && <p className="error">连接中断，正在恢复原任务。</p>}
                      {task.phase !== "running" && (
                        <>
                          <button className="secondary" disabled={busy} onClick={() => dismiss()}>
                            停止跟踪
                          </button>
                          <p className="small">仅停止状态查询，已发出的操作不会撤回。</p>
                        </>
                      )}
                    </>
                  ) : (
                    <div className="actions">
                      {task.phase === "failed" && (
                        <button className="secondary" disabled={busy} onClick={() => reset()}>
                          结束
                        </button>
                      )}
                      <button
                        className="primary"
                        disabled={busy}
                        onClick={() =>
                          reset(
                            task.phase === "failed" ? lastInput.current || (movie ? movieExample : "") : "",
                          )
                        }
                      >
                        {task.phase === "failed" ? "重试并核对" : "返回首页"}
                      </button>
                    </div>
                  )}
                </div>
              )}
              {err}
            </section>
            <aside>
              <section className="box mac">
                <div className="between">
                  <div className="flex items-center gap-3">
                    <span className="device">
                      <Monitor size={22} />
                    </span>
                    <div>
                      <h2>{movie ? "Mac 播放器" : "腾讯会议"}</h2>
                      <p className="macState">
                        <i
                          className={
                            needsHelp || (movie && task.phase === "failed") || (draftId && quick !== "ready")
                              ? "dot draft"
                              : "dot joined"
                          }
                        />
                        {macLabel}
                      </p>
                    </div>
                  </div>
                  <button
                    aria-label="刷新连接"
                    title="刷新连接"
                    disabled={busy}
                    className="plain"
                    onClick={() => void act(refresh)}
                  >
                    <RefreshCw size={16} />
                  </button>
                </div>
                {needsHelp && <p className="help">{needsHelp}</p>}
                {!task && quick && <p className="small">快速建会 · {quickText[quick]}</p>}
              </section>
              <Records rows={rows} />
            </aside>
          </div>
          <p className="foot">
            <ShieldCheck size={15} />
            执行记录已脱敏，仅保留在本机
          </p>
        </main>
      )}
      <dialog ref={dialog} aria-labelledby="warning">
        <button className="close" aria-label="关闭" onClick={() => dialog.current?.close()}>
          <X size={18} />
        </button>
        <AlertCircle color="#e65541" />
        <h2 id="warning">无法识别，请重试</h2>
        <p>可以说「播放热门电影」「创建腾讯会议」，或「加入会议」加上会议号。</p>
        <button
          className="primary"
          onClick={() => {
            dialog.current?.close();
            editor.current?.focus();
          }}
        >
          重新输入
        </button>
      </dialog>
    </div>
  );
}
