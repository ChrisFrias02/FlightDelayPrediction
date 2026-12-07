// A titled block inside the side panel.
export default function Section({ title, children }) {
  return (
    <div className="sec">
      <div className="sec-t">{title}</div>
      {children}
    </div>
  );
}
