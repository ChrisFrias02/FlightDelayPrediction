import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartTip } from "../atoms";
import { axis, hoverCursor } from "../../lib/chart.js";
import { C } from "../../lib/colors.js";
import { pct } from "../../lib/format.js";

// Average predicted risk per airport (dark = busy airport, light = small airport).
export default function AirportRisk({ airports }) {
  return (
    <ResponsiveContainer width="100%" height={Math.max(260, airports.length * 21)}>
      <BarChart data={airports} layout="vertical" margin={{ top: 0, right: 34, left: -6, bottom: 0 }} barCategoryGap={3}>
        <XAxis type="number" hide domain={[0, "dataMax"]} />
        <YAxis type="category" dataKey="code" width={44} interval={0} {...axis} tick={{ fontSize: 10.5, fill: C.ink2 }} />
        <Tooltip cursor={hoverCursor} content={<ChartTip render={(d) => <><b>{d.code}</b> {d.name} ({d.group === "busy" ? "busy" : "small"})<br />{d.flights} flights, average risk {pct(d.avg_risk)}</>} />} />
        <Bar dataKey="avg_risk" isAnimationActive={false}>
          {airports.map((a) => <Cell key={a.code} fill={a.group === "busy" ? C.tealDark : C.tealLight} />)}
          <LabelList dataKey="avg_risk" position="right" formatter={(v) => pct(v)} style={{ fontSize: 10.5, fill: C.ink2 }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
