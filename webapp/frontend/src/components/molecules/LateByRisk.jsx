import { Bar, BarChart, CartesianGrid, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartTip } from "../atoms";
import { axis, hoverCursor } from "../../lib/chart.js";
import { C } from "../../lib/colors.js";
import { pct } from "../../lib/format.js";

const LEVEL_COLORS = [C.tealLight, C.teal, C.orange, C.coral];

// How often flights were really late, grouped by the risk the model gave them.
// If the model works, the bars rise from left to right.
export default function LateByRisk({ levels, lateRate }) {
  const data = levels.map((l) => ({ ...l, v: l.late ?? 0 }));
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={{ top: 22, right: 6, left: -18, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={C.line} />
        <XAxis dataKey="label" interval={0} {...axis} />
        <YAxis tickFormatter={(v) => pct(v)} {...axis} />
        <Tooltip cursor={hoverCursor} content={<ChartTip render={(d) => <>{d.label}: <b>{pct(d.late, 1)}</b> late of {d.flights} flights</>} />} />
        <ReferenceLine y={lateRate} stroke={C.ink3} strokeDasharray="3 3" />
        <Bar dataKey="v" isAnimationActive={false} barSize={44}>
          {data.map((d, i) => <Cell key={d.label} fill={LEVEL_COLORS[i % LEVEL_COLORS.length]} />)}
          <LabelList dataKey="v" position="top" formatter={(v) => pct(v)} style={{ fontSize: 12, fontWeight: 700, fill: C.ink }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
