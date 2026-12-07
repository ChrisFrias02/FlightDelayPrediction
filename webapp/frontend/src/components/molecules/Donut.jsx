import { Cell, Pie, PieChart, ResponsiveContainer } from "recharts";

// Donut chart with a big number in the middle. data = [{ name, value, color }]
export default function Donut({ data, center, centerLabel, size = 150 }) {
  return (
    <div className="donut-wrap">
      <div className="donut" style={{ width: size, height: size }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius="64%" outerRadius="98%" paddingAngle={1}
              stroke="none" isAnimationActive={false}>
              {data.map((d) => <Cell key={d.name} fill={d.color} />)}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="donut-c"><b>{center}</b><span>{centerLabel}</span></div>
      </div>
    </div>
  );
}
