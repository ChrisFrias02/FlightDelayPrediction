import { auc } from "../../lib/format.js";

// The live-test switcher in the banner: "Test 1 / 0.643", "Test 3 / pending", ...
export default function TestTabs({ tests, current, onSelect }) {
  return (
    <nav className="tests">
      {tests.map((x) => (
        <button key={x.n} className={x.n === current ? "on" : ""} onClick={() => onSelect(x.n)}>
          Test {x.n}<small>{x.status === "scored" ? auc(x.auc) : "pending"}</small>
        </button>
      ))}
    </nav>
  );
}
