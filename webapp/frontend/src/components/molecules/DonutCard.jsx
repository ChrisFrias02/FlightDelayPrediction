import Card from "./Card.jsx";
import Donut from "./Donut.jsx";
import LegendTable from "./LegendTable.jsx";

// Card with a donut on top and its legend table below (same data for both).
export default function DonutCard({ title, sub, data, center, centerLabel, head, valueHead }) {
  return (
    <Card title={title} sub={sub}>
      <Donut size={150} center={center} centerLabel={centerLabel} data={data} />
      <LegendTable head={head} valueHead={valueHead} data={data} />
    </Card>
  );
}
