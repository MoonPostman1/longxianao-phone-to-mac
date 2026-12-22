export function Lobster({ small = false }: { small?: boolean }) {
  return (
    <svg
      viewBox="0 0 160 128"
      width={small ? 44 : 160}
      height={small ? 35 : 128}
      fill="none"
      aria-hidden="true"
    >
      <g stroke="#d94032" strokeWidth="5" strokeLinecap="round">
        <path d="M72 40Q63 9 39 14M87 40Q96 9 121 14" />
        <path d="M49 98Q21 112 19 78M111 98Q139 112 141 78" strokeWidth="10" />
      </g>
      <g fill="#fa5746">
        <path d="M6 53Q-5 87 20 90Q44 91 34 54L21 69 16 42Q10 44 6 53M154 53Q165 87 140 90Q116 91 126 54L139 69 144 42Q150 44 154 53" />
        <rect x="38" y="29" width="84" height="88" rx="40" />
        <circle cx="38" cy="14" r="6" />
        <circle cx="122" cy="14" r="6" />
      </g>
      <rect x="46" y="48" width="68" height="45" rx="22" fill="#242630" />
      <g fill="#fff8ec">
        <rect x="61" y="60" width="8" height="19" rx="4" />
        <rect x="91" y="60" width="8" height="19" rx="4" />
      </g>
      <path d="M77 79q3 4 6 0" stroke="#fff8ec" strokeWidth="2.5" strokeLinecap="round" />
      <path d="M59 104h42" stroke="#ff8872" strokeWidth="5" strokeLinecap="round" />
    </svg>
  );
}
export function Illustration() {
  return (
    <svg className="art" viewBox="0 0 372 278" aria-hidden="true">
      <defs>
        <linearGradient id="desk" x2=".1" y2="1">
          <stop stopColor="#fffdfa" />
          <stop offset="1" stopColor="#d5d6d6" />
        </linearGradient>
        <pattern id="dots" width="10" height="10" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r=".8" fill="#cb6650" opacity=".35" />
        </pattern>
      </defs>
      <circle cx="186" cy="144" r="121" fill="#ffd9c8" />
      <circle cx="186" cy="144" r="110" fill="url(#dots)" />
      <ellipse cx="186" cy="247" rx="144" ry="10" fill="#c47864" opacity=".17" />
      <g fill="none" stroke="#db7051" strokeWidth="2.5" strokeLinecap="round">
        <path d="M60 173C-10 119 65 54 165 74S362 163 308 199" strokeDasharray="4 7" />
        <path d="M80 83v20M70 93h20M318 126v14M311 133h14M232 22v14M225 29h14" />
      </g>
      <g transform="translate(105 32)">
        <Lobster />
      </g>
      <g transform="translate(21 116) rotate(-13 31 51)">
        <rect width="63" height="110" rx="13" fill="#33323b" />
        <rect x="4" y="4" width="55" height="101" rx="10" fill="#fffcf6" />
        <rect x="21" y="7" width="21" height="5" rx="3" fill="#33323b" />
        <circle cx="31" cy="49" r="17" fill="#ff5845" />
        <path
          d="m23 49 6 6 10-12"
          fill="none"
          stroke="white"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path d="M16 78h30M21 86h20" stroke="#e6dad1" strokeWidth="4" strokeLinecap="round" />
      </g>
      <g transform="translate(259 42) rotate(10 24 21)">
        <path d="M13 0h34q13 0 13 13v22q0 13-13 13H24L12 59V48Q0 48 0 35V13Q0 0 13 0" fill="#2765da" />
        <rect x="14" y="15" width="22" height="18" rx="5" fill="white" />
        <path d="m39 21 9-5v16l-9-5z" fill="white" />
      </g>
      <path
        d="M84 154q-2-12 10-12h184q12 0 10 12l-12 84H96z"
        fill="url(#desk)"
        stroke="#413c40"
        strokeWidth="3"
        strokeLinejoin="round"
      />
      <path d="M74 234h224q-1 12-16 12H90q-15 0-16-12Z" stroke="#413c40" strokeWidth="3" fill="#eee" />
      <path d="M164 236h44" stroke="#969394" strokeWidth="4" strokeLinecap="round" />
      <g transform="translate(186 191)">
        <circle r="17" fill="#fff" opacity=".83" />
        <path
          d="M-8 0h3l3-7L2 7l3-7h3"
          stroke="#f65742"
          strokeWidth="3"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </g>
    </svg>
  );
}
