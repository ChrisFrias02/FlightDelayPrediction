import { Caption } from "../atoms";
import { AirportRisk, Card, DonutCard, Kpi, RiskHistogram } from "../molecules";
import { THRESHOLD } from "../../lib/chart.js";
import { C } from "../../lib/colors.js";
import { countdown, num, pct } from "../../lib/format.js";

// Shown before a test is scored: what the model predicted for the upcoming flights.
export default function PredictionOverview({ prediction: p, ready, now }) {
  return (
    <>
      <div className="kpis">
        <Kpi label="Flights predicted" value={num(p.flights)} note={`next 12 hours, ${p.airports} airports`} />
        <Kpi label="Predicted late" value={num(p.flagged)} note={`${pct(p.flagged / p.flights)} at risk ≥ ${pct(THRESHOLD)}`} />
        <Kpi label="Average risk" value={pct(p.avg_risk)} note={`highest ${pct(p.max_risk)}`} />
        <Kpi label="Bad weather" value={num(p.wet)} note="flights with rain, snow or storms" />
        <Kpi label="Scoring" value={ready ? "Ready" : (countdown(p.unlock_at, now) || "Ready")}
          note={ready ? "all flights have landed" : "until all flights have landed"} />
      </div>

      <div className="row3">
        <DonutCard title="Predicted late vs on time" sub={`threshold ${pct(THRESHOLD)}`}
          center={pct(p.flagged / p.flights)} centerLabel="late" head="Prediction" valueHead="Flights" data={[
            { name: "Predicted late", value: p.flagged, color: C.coral },
            { name: "Predicted on time", value: p.flights - p.flagged, color: C.teal },
          ]} />
        <DonutCard title="Busy vs small airports" sub="where the flights are"
          center={p.airports} centerLabel="airports" head="Airport group" valueHead="Flights" data={[
            { name: "Busy airports", value: p.busy, color: C.tealDark },
            { name: "Small airports", value: p.small, color: C.tealLight },
          ]} />
        <Card title="Risk scores" sub="flights per risk level">
          <div className="chart"><RiskHistogram histogram={p.histogram} /></div>
          <Caption>Each flight gets a risk score. Red bars, right of the dashed line (40%), are predicted late. The score ranks flights; it is not an exact probability.</Caption>
        </Card>
      </div>

      <Card title="Average risk by airport" sub="dark = busy, light = small">
        <AirportRisk airports={p.airports_list} />
      </Card>
    </>
  );
}
