import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Caption, ChartTip } from "../atoms";
import { axis, hoverCursor } from "../../lib/chart.js";
import { C } from "../../lib/colors.js";
import { pct } from "../../lib/format.js";

// For each airport: how often flights were really late vs what the model expected.
export default function AirportCompare({ airports }) {
  const data = airports.filter((a) => a.flights >= 15).slice(0, 16);
  if (!data.length) return <div className="note">Not enough flights per airport to compare.</div>;
  return (
    <>
      <div className="key">
        <span><i style={{ background: C.coral }} />Actually late</span>
        <span><i style={{ background: C.teal }} />Average predicted risk</span>
      </div>
      <ResponsiveContainer width="100%" height={data.length * 30 + 10}>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 38, left: -6, bottom: 0 }} barCategoryGap={4} barGap={1}>
          <XAxis type="number" hide domain={[0, "dataMax"]} />
          <YAxis type="category" dataKey="code" width={40} interval={0} {...axis} tick={{ fontSize: 11, fill: C.ink2 }} />
          <Tooltip cursor={hoverCursor} content={<ChartTip render={(d) => <><b>{d.code}</b>: {d.flights} flights<br />Actually late {pct(d.actual, 1)} · predicted risk {pct(d.risk, 1)}</>} />} />
          <Bar dataKey="actual" fill={C.coral} isAnimationActive={false} barSize={9}>
            <LabelList dataKey="actual" position="right" formatter={(v) => pct(v)} style={{ fontSize: 10, fill: C.ink2 }} />
          </Bar>
          <Bar dataKey="risk" fill={C.teal} isAnimationActive={false} barSize={9} />
        </BarChart>
      </ResponsiveContainer>
      <Caption>Airports with 15+ scored flights, sorted by how late they really were.</Caption>
    </>
  );
}
