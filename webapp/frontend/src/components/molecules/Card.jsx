// A white card with a small uppercase title (and an optional hint on the right).
export default function Card({ title, sub, children, className = "" }) {
  return (
    <section className={`card ${className}`.trim()}>
      {title && (
        <header className="card-h">
          <h3>{title}</h3>
          {sub && <span>{sub}</span>}
        </header>
      )}
      <div className="card-b">{children}</div>
    </section>
  );
}
