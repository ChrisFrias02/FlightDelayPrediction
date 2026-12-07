// Hover box for Recharts charts. `render` gets the hovered data row and returns what to show.
export default function ChartTip({ active, payload, render }) {
  if (!active || !payload?.length) return null;
  return <div className="tip">{render(payload[0].payload)}</div>;
}
