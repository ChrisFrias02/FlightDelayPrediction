import { Bar, BarChart, CartesianGrid, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartTip } from "../atoms";
import { axis, hoverCursor } from "../../lib/chart.js";
import { C } from "../../lib/colors.js";
import { auc } from "../../lib/format.js";

// ROC AUC of every scored live test next to the 2024 result.
export default function AucByTest({ scored, combined, testSetAuc, current }) {
  const data = scored.map((x) => ({ name: `Test ${x.n}`, v: x.auc, n: x.n }));
  if (combined?.auc != null && scored.length > 1) data.push({ name: "All tests", v: combined.auc, n: "all" });
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={{ top: 22, right: 8, left: -14, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={C.line} />
        <XAxis dataKey="name" interval={0} {...axis} />
        <YAxis domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} tickFormatter={(v) => v.toFixed(2)} {...axis} />
        <Tooltip cursor={hoverCursor} content={<ChartTip render={(d) => <>{d.name}: ROC AUC <b>{auc(d.v)}</b></>} />} />
        <ReferenceLine y={testSetAuc} stroke={C.tealDark} strokeDasharray="4 3"
          label={{ value: `2024 test days ${auc(testSetAuc)}`, position: "insideTopRight", fontSize: 11, fill: C.tealDark }} />
        <ReferenceLine y={0.5} stroke={C.coral} strokeDasharray="4 3"
          label={{ value: "coin flip 0.5", position: "insideBottomRight", fontSize: 11, fill: C.coral }} />
        <Bar dataKey="v" isAnimationActive={false} barSize={44}>
          {data.map((d) => <Cell key={d.name} fill={d.n === "all" ? C.purple : d.n === current ? C.tealDark : C.tealLight} />)}
          <LabelList dataKey="v" position="top" formatter={(v) => auc(v)} style={{ fontSize: 12, fontWeight: 700, fill: C.ink }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
