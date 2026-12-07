import { Button } from "../atoms";
import { TestTabs } from "../molecules";

// Top banner: title, test switcher, and the two demo buttons (Predict, Score).
export default function Header({ tests, current, onSelect, hint, canPredict, canScore, pending, onPredict, onScore }) {
  return (
    <header className="top">
      <div className="title">Flight Delay Dashboard<span>2024 US domestic flights · live tests</span></div>
      <TestTabs tests={tests} current={current} onSelect={onSelect} />
      <div className="actions">
        {hint && <div className="hint">{hint}</div>}
        <Button disabled={!canPredict} onClick={onPredict}
          title={pending ? `Score test ${pending.n} first` : "Fetch the next 12 hours of departures and predict them"}>
          Predict upcoming flights
        </Button>
        <Button variant="solid" disabled={!canScore} onClick={onScore}>
          {pending ? `Score test ${pending.n}` : "Score"}
        </Button>
      </div>
    </header>
  );
}
