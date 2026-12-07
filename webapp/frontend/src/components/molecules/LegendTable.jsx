import { num, pct } from "../../lib/format.js";

// Legend under a donut: colored dot, name, value, share, and a total row.
export default function LegendTable({ data, head, valueHead, fmt = num, showShare = true, showTotal = true }) {
  const total = data.reduce((a, d) => a + d.value, 0);
  return (
    <table className="legend">
      <thead>
        <tr><th>{head}</th><th className="r">{valueHead}</th>{showShare && <th className="r">Share</th>}</tr>
      </thead>
      <tbody>
        {data.map((d) => (
          <tr key={d.name}>
            <td><i style={{ background: d.color }} />{d.name}</td>
            <td className="r">{fmt(d.value)}</td>
            {showShare && <td className="r">{pct(d.value / total, 1)}</td>}
          </tr>
        ))}
      </tbody>
      {showTotal && (
        <tfoot>
          <tr><td>Total</td><td className="r">{fmt(total)}</td>{showShare && <td className="r" />}</tr>
        </tfoot>
      )}
    </table>
  );
}
