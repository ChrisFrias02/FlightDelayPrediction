import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartTip } from "../atoms";
import { axis, hoverCursor, THRESHOLD } from "../../lib/chart.js";
import { C } from "../../lib/colors.js";
import { pct } from "../../lib/format.js";

// How many flights got each risk score. Bars past the 40% line are "predicted late".
export default function RiskHistogram({ histogram }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={histogram} margin={{ top: 8, right: 6, left: -18, bottom: 0 }} barCategoryGap={1}>
        <CartesianGrid vertical={false} stroke={C.line} />
        <XAxis dataKey="bin" tickFormatter={(v) => pct(v)} interval={3} {...axis} />
        <YAxis {...axis} />
        <Tooltip cursor={hoverCursor} content={<ChartTip render={(d) => <>{pct(d.bin)}–{pct(d.bin + 0.025, 1)} risk: <b>{d.count}</b> flights</>} />} />
        <ReferenceLine x={THRESHOLD} stroke={C.coral} strokeDasharray="3 3" />
        <Bar dataKey="count" isAnimationActive={false}>
          {histogram.map((h) => <Cell key={h.bin} fill={h.bin >= THRESHOLD ? C.coral : C.teal} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
