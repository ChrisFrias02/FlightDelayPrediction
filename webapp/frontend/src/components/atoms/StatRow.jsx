// One "label ........ value" line. dim = greyed out (for comparisons).
export default function StatRow({ label, value, dim = false }) {
  return (
    <div className={`row ${dim ? "dim" : ""}`.trim()}>
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );
}
