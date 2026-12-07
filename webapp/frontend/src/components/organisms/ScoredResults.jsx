import { Caption, Delta } from "../atoms";
import { AirportCompare, AucByTest, Card, DonutCard, Kpi, LateByRisk, Verdict } from "../molecules";
import { THRESHOLD } from "../../lib/chart.js";
import { C } from "../../lib/colors.js";
import { auc, num, pct } from "../../lib/format.js";

// Plain-English summary under the verdict.
function summaryText(r, ts) {
  const lo = r.levels[0]?.late, hi = r.levels[r.levels.length - 1]?.late;
  const ranked = lo != null && hi != null && hi > lo;
  return `${pct(r.late_rate)} of these flights were late (2024: ${pct(ts.late_rate)}). ` +
    (ranked
      ? `The ranking held up: high-risk flights were late ${pct(hi)} of the time vs ${pct(lo)} for low-risk ones. `
      : `The risk score did not separate flights on this day (high-risk ${pct(hi)} vs low-risk ${pct(lo)} late). `) +
    `AUC ${auc(r.auc)} vs ${auc(ts.auc)} on 2024 test days.`;
}

// Shown once a test is scored: did the model get it right?
// r = this test's results, ts = 2024 test-set results, prev = previous scored test (or null)
export default function ScoredResults({ test, results: r, testSet: ts, prev, scored, combined }) {
  // Trend line for a KPI: one value per scored test (only if there are 2+).
  const trend = (key) => {
    const v = scored.map((x) => x[key]).filter((x) => x != null);
    return v.length > 1 ? v : null;
  };
  const vsPrev = (key) => (prev && r[key] != null && prev[key] != null ? r[key] - prev[key] : null);
  const vs2024 = (key) => (r[key] != null ? r[key] - ts[key] : null);

  const outcomes = [
    { name: "Caught delays", value: r.tp, color: C.teal },
    { name: "Correct on time", value: r.tn, color: C.blue },
    { name: "False alarms", value: r.fp, color: C.orange },
    { name: "Missed delays", value: r.fn, color: C.coral },
  ];

  return (
    <>
      <Verdict tone={r.verdict.tone} title={r.verdict.text}>{summaryText(r, ts)}</Verdict>

      <div className="kpis">
        <Kpi label="ROC AUC" value={auc(r.auc)} note="ranks late above on-time flights" spark={trend("auc")} color={C.teal}>
          <Delta label="Previous test" kind="auc" good="up" diff={vsPrev("auc")} />
          <Delta label="2024 test days" kind="auc" good="up" diff={vs2024("auc")} />
        </Kpi>
        <Kpi label="Actually late" value={pct(r.late_rate, 1)} note={`${r.late} of ${num(r.n)} flights`} spark={trend("late_rate")} color={C.coral}>
          <Delta label="Previous test" kind="pts" good={null} diff={vsPrev("late_rate")} />
          <Delta label="2024 test days" kind="pts" good={null} diff={vs2024("late_rate")} />
        </Kpi>
        <Kpi label="Late flights caught" value={pct(r.recall)} note={`${r.tp} of ${r.tp + r.fn} (recall)`} spark={trend("recall")} color={C.blue}>
          <Delta label="Previous test" kind="pts" good="up" diff={vsPrev("recall")} />
          <Delta label="2024 test days" kind="pts" good="up" diff={vs2024("recall")} />
        </Kpi>
        <Kpi label="Alarms right" value={pct(r.precision)} note={`${r.tp} of ${r.tp + r.fp} flagged (precision)`} spark={trend("precision")} color={C.purple}>
          <Delta label="Previous test" kind="pts" good="up" diff={vsPrev("precision")} />
          <Delta label="2024 test days" kind="pts" good="up" diff={vs2024("precision")} />
        </Kpi>
        <Kpi label="Accuracy" value={pct(r.accuracy, 1)} note={`always “on time”: ${pct(r.baseline_acc, 1)}`}>
          <Delta label="vs always on time" kind="pts" good="up" diff={r.accuracy - r.baseline_acc} />
          <Delta label="2024 test days" kind="pts" good="up" diff={vs2024("accuracy")} />
        </Kpi>
      </div>

      <div className="row3">
        <DonutCard title="Prediction vs reality" sub={`threshold ${pct(THRESHOLD)}`} data={outcomes}
          center={pct(r.accuracy)} centerLabel="accuracy" head="Outcome" valueHead="Flights" />
        <Card title="Late rate by risk score" sub="should rise →">
          <div className="chart"><LateByRisk levels={r.levels} lateRate={r.late_rate} /></div>
          <Caption>Flights grouped by the risk the model gave before takeoff. If the model works, bars rise left to right. Dashed line: average ({pct(r.late_rate)}).</Caption>
        </Card>
        <Card title="Model score by live test" sub="ROC AUC">
          <div className="chart"><AucByTest scored={scored} combined={combined} testSetAuc={ts.auc} current={test.n} /></div>
          <Caption>Dark bar: the test shown. Purple: all scored tests pooled. A model with no skill scores 0.5.</Caption>
        </Card>
      </div>

      <div className="row2">
        <Card title="Actual vs predicted late rate by airport" sub="where the model was off">
          <AirportCompare airports={r.airports} />
        </Card>
        <Card title="Busy vs small airports">
          <table className="plain">
            <thead><tr><th></th><th className="r">Flights</th><th className="r">Late</th><th className="r">Avg risk</th><th className="r">AUC</th></tr></thead>
            <tbody>
              {r.groups.map((g) => (
                <tr key={g.label}><td>{g.label}</td><td className="r">{g.n}</td><td className="r">{pct(g.late_rate, 1)}</td>
                  <td className="r">{pct(g.avg_risk, 1)}</td><td className="r">{auc(g.auc)}</td></tr>
              ))}
            </tbody>
          </table>
          <Caption>“Late” is how often flights really were late; “avg risk” is what the model expected. The two should be close.</Caption>
        </Card>
      </div>
    </>
  );
}
