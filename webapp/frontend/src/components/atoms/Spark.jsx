import { Area, AreaChart, ResponsiveContainer, YAxis } from "recharts";

// Tiny trend line inside a KPI card (one point per scored test).
export default function Spark({ values, color }) {
  const data = values.map((v, i) => ({ i, v }));
  return (
    <ResponsiveContainer width="100%" height={46}>
      <AreaChart data={data} margin={{ top: 4, right: 2, left: 2, bottom: 0 }}>
        <YAxis hide domain={[(lo) => lo - Math.abs(lo) * 0.12, (hi) => hi + Math.abs(hi) * 0.12]} />
        <Area type="monotone" dataKey="v" stroke={color} strokeWidth={1.8} fill={color} fillOpacity={0.16}
          dot={false} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}
