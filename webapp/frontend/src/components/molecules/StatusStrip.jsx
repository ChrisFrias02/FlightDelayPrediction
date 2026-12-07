import { countdown, et, num } from "../../lib/format.js";

// One line about the test shown: when it was predicted, how many flights, scored or not.
export default function StatusStrip({ test, prediction: p, results: r, now }) {
  return (
    <div className="card status">
      <span className="state">Test {test.n}</span>
      <span>Predicted {et(p.predicted_at)}, before takeoff</span>
      <span className="muted">{num(p.flights)} flights from {p.airports} airports, departing until {et(p.last_dep)}</span>
      {r ? <span className="state ok push">Scored: {num(r.n)} flights landed and checked</span>
        : <span className="state wait push">Not scored yet{new Date(p.unlock_at) > now ? ` · opens in ${countdown(p.unlock_at, now)}` : " · ready to score"}</span>}
    </div>
  );
}
