// Colored banner with the one-line verdict for a scored test. tone = good | bad | mixed | warn
export default function Verdict({ tone, title, children }) {
  return (
    <div className="verdict" data-tone={tone}>
      <b>{title}</b>
      <span>{children}</span>
    </div>
  );
}
