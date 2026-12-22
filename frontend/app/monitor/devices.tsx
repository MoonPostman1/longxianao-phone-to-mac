import { Lobster } from "../brand";
import { Check, Ellipsis, Wifi, WifiOff } from "lucide-react";
import s from "./monitor.module.css";

function Phone({ connected, muted }: { connected: boolean; muted: boolean }) {
  return (
    <svg viewBox="0 0 130 120" fill="none" width="130" aria-hidden="true">
      <ellipse cx="63" cy="111" rx="38" ry="4" fill="#57382a" opacity=".09" />
      <g transform="rotate(-7 62 57)">
        <rect
          x="38"
          y="7"
          width="57"
          height="101"
          rx="13"
          fill="#86838a"
          stroke="#373640"
          strokeWidth="2"
        />
        <rect x="35" y="6" width="56" height="101" rx="13" fill="#373640" />
        <rect x="39" y="10" width="48" height="93" rx="9" fill="#fff" />
        <rect x="53" y="13" width="19" height="5" rx="3" fill="#373640" />
        <circle cx="63" cy="51" r="17" fill={connected ? "#159973" : muted ? "#9da0a2" : "#dc8e21"} />
        {connected ? (
          <Check x="52" y="40" width="22" height="22" color="white" strokeWidth="3" />
        ) : (
          <Ellipsis x="52" y="40" width="22" height="22" color="white" strokeWidth="3" />
        )}
        <path d="M49 79h27M55 86h15" stroke="#dddcd9" strokeWidth="4" strokeLinecap="round" />
        <path d="M53 99h19" stroke="#3e3d44" strokeWidth="2.5" strokeLinecap="round" />
      </g>
      <path
        d="m99 13 4-8m2 15 9-4M24 74h-9m11 8-7 4"
        stroke="#e1a484"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

function Computer({ ready }: { ready: boolean }) {
  return (
    <svg viewBox="0 0 156 120" fill="none" width="156" aria-hidden="true">
      <ellipse cx="78" cy="107" rx="68" ry="5" fill="#57382a" opacity=".1" />
      <path d="M18 94V33q0-9 9-9h102q9 0 9 9v61" fill="#36353e" />
      <rect x="23" y="29" width="110" height="64" rx="4" fill="#eff5ff" />
      <path d="M23 77Q72 39 133 66V93H23Z" fill="#d3e2ff" />
      <path d="M23 85Q65 94 133 53V93H23Z" fill="#abc9ff" />
      <path d="M67 29h22q0 5-4 5H71q-4 0-4-5" fill="#36353e" />
      <rect x="59" y="42" width="38" height="38" rx="10" fill={ready ? "#3675ed" : "#969ba6"} />
      <path d="M69 54h10q3 0 3 3v8q0 3-3 3H69q-3 0-3-3v-8q0-3 3-3M84 59l6-4v12l-6-4z" fill="white" />
      <path d="M6 94h144q-2 10-13 10H19Q8 104 6 94" fill="#eae9ea" stroke="#373640" strokeWidth="3" />
      <path d="M64 97h28" stroke="#9f9fa6" strokeWidth="3" strokeLinecap="round" />
      <path d="M130 14V3m-5 5h10M12 46H3m4-5v10" stroke="#749bdd" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}

function Link({ ok }: { ok: boolean }) {
  return (
    <div className={s.wire} data-ok={ok} aria-hidden="true">
      {ok ? <Wifi size={20} strokeWidth={2.4} /> : <WifiOff size={19} />}
    </div>
  );
}
export function Devices({
  online,
  alive,
  phone,
  waiting,
}: {
  online: boolean;
  alive: boolean;
  phone: string;
  waiting: boolean;
}) {
  return (
    <div className={s.diagram}>
      <div className={s.node}>
        <div className={s.drawing}>
          <Phone connected={online} muted={!alive} />
        </div>
        <b>手机</b>
        <span data-tone={online ? "green" : alive ? "amber" : ""}>{phone}</span>
      </div>
      <Link ok={online} />
      <div className={s.node}>
        <div className={s.mascot}>
          <Lobster />
        </div>
        <b>龙虾脑</b>
        <span data-tone={alive ? "green" : ""}>{alive ? "运行中" : waiting ? "检测中" : "未连接"}</span>
      </div>
      <Link ok={alive} />
      <div className={s.node}>
        <div className={s.drawing}>
          <Computer ready={alive} />
        </div>
        <b>这台 Mac</b>
        <span data-tone={alive ? "green" : ""}>{alive ? "已连接" : waiting ? "检测中" : "未连接"}</span>
      </div>
    </div>
  );
}
