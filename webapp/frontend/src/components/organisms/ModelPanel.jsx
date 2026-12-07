import { StatRow } from "../atoms";
import { Donut, LegendTable, Section } from "../molecules";
import { CAT_COLORS } from "../../lib/colors.js";
import { auc, pct } from "../../lib/format.js";

// Left column: what the model is and how it scored on 2024 test days.
export default function ModelPanel({ summary: s }) {
  const ts = s.test_set;
  const cats = s.categories.map((c, i) => ({ name: c.category, value: c.share, color: CAT_COLORS[i % CAT_COLORS.length] }));
  return (
    <aside className="card side">
      <header className="card-h dark"><h3>The model</h3><span>random forest</span></header>
      <div className="card-b">
        <p className="note">
          Predicts whether a US domestic flight arrives <b>15+ minutes late</b>, using only what is known
          before takeoff: schedule, airport traffic, past delays on the route, and weather at both airports.
        </p>

        <Section title="Score on unseen 2024 days">
          <div className="bigline"><span className="v">{auc(ts.auc)}</span><span className="note">ROC AUC (0.5 = coin flip, 1 = perfect)</span></div>
          <StatRow label="Late flights caught (recall)" value={pct(ts.recall, 1)} />
          <StatRow label="Alarms that were right (precision)" value={pct(ts.precision, 1)} />
          <StatRow label="F1 score" value={ts.f1.toFixed(3)} />
          <StatRow label="Flights that are late (base rate)" value={pct(ts.late_rate, 1)} />
        </Section>

        <Section title="Setup">
          <StatRow label="Training flights (2024)" value={ts.train_flights} />
          <StatRow label="Trees / features" value={`${s.model.params.n_estimators} / ${s.model.n_features}`} />
          <StatRow label="Called “late” at risk ≥" value={pct(s.model.threshold)} />
          <StatRow label="Train/test split" value="by day" />
        </Section>

        <Section title="What it relies on">
          <Donut data={cats} size={128} center={s.model.n_features} centerLabel="features" />
          <LegendTable data={cats} head="Feature group" valueHead="Weight" fmt={(v) => pct(v)} showShare={false} showTotal={false} />
          <div className="note" style={{ marginTop: 6 }}>
            Top features: {s.features.slice(0, 4).map((f) => f.name.toLowerCase()).join(", ")}.
          </div>
        </Section>

        <Section title="How we got here (ROC AUC)">
          {s.steps.map((st) => <StatRow key={st.name} label={st.name} value={auc(st.auc)} />)}
          <StatRow dim label="Gradient boosting (not better)" value={auc(s.other_models[0].auc)} />
          <StatRow dim label="Published, schedule + weather" value="0.68–0.73" />
        </Section>
      </div>
    </aside>
  );
}
