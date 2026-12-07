import { fmtDelta } from "../../lib/format.js";

// "Previous test  +3.4 pts", green if it moved the good way, red if not.
// good = which direction is an improvement ("up", "down", or null for neutral).
export default function Delta({ label, diff, kind, good }) {
  const text = fmtDelta(kind, diff);
  if (text == null) return <div className="delta" />;
  const dir = diff > 0 ? "up" : diff < 0 ? "down" : "flat";
  const tone = good == null || dir === "flat" ? "flat" : dir === good ? "pos" : "neg";
  return (
    <div className="delta">
      <span>{label}</span>
      <b className={tone}>{text}</b>
    </div>
  );
}
