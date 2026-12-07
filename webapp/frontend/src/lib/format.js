// Turn numbers and dates into short text for the page.

export const pct = (x, d = 0) => (x == null || Number.isNaN(x) ? "–" : `${(x * 100).toFixed(d)}%`);
export const num = (x) => (x == null ? "–" : x.toLocaleString("en-US"));
export const auc = (x) => (x == null ? "–" : x.toFixed(3));

// Change between two values: "+0.012" for AUC, "−3.4 pts" for rates (0-1 scale).
export function fmtDelta(kind, diff) {
  if (diff == null || Number.isNaN(diff)) return null;
  const sign = diff > 0 ? "+" : diff < 0 ? "−" : "";
  const a = Math.abs(diff);
  return kind === "auc" ? `${sign}${a.toFixed(3)}` : `${sign}${(a * 100).toFixed(1)} pts`;
}

// "Mon Dec 7 12:56 PM ET"
export function et(iso) {
  if (!iso) return "–";
  return new Date(iso).toLocaleString("en-US", {
    timeZone: "America/New_York", weekday: "short", month: "short", day: "numeric",
    hour: "numeric", minute: "2-digit",
  }).replace(/,(?=[^,]*$)/, "") + " ET";
}

// Time left until `iso`, e.g. "3 h 12 min". null once that time has passed.
export function countdown(iso, now) {
  const ms = new Date(iso) - now;
  if (ms <= 0) return null;
  const h = Math.floor(ms / 3.6e6), m = Math.floor((ms % 3.6e6) / 6e4);
  return h ? `${h} h ${m} min` : `${m} min`;
}
