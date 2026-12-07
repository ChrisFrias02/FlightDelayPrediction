// Page skeleton: banner on top, model panel on the left, test details on the right.
// It only places things; the page decides what goes in each slot.
export default function DashboardLayout({ header, error, side, children, overlay }) {
  return (
    <div className="app">
      {header}
      {error && <div className="err">{error}</div>}
      <div className="body">
        {side}
        {children}
      </div>
      {overlay}
    </div>
  );
}
