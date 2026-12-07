import { Spark } from "../atoms";

// KPI card: label, big number, a note, an optional trend line, then comparison rows (children).
export default function Kpi({ label, value, note, spark, color, children }) {
  return (
    <div className="card kpi">
      <div className="kpi-l">{label}</div>
      <div className="kpi-v">{value}</div>
      <div className="kpi-n">{note}</div>
      {spark ? <Spark values={spark} color={color} /> : <div className="spark-gap" />}
      <div className="kpi-d">{children}</div>
    </div>
  );
}
