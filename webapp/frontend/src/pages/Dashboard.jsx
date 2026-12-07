// The one and only page. It gets the data from useDashboard() and hands it to the sections.
//
// Folder layout (atomic design):
//   atoms/      smallest pieces: Button, Delta, StatRow, Caption, ChartTip, Spark
//   molecules/  small groups: Card, Kpi, Donut, TestTabs, and each chart
//   organisms/  page sections: Header, ModelPanel, ScoredResults, PredictionOverview, ScriptOutput
//   templates/  layout with empty slots: DashboardLayout
//   pages/      this file: layout + data
import { StatusStrip } from "../components/molecules";
import { Header, ModelPanel, PredictionOverview, ScoredResults, ScriptOutput } from "../components/organisms";
import { DashboardLayout } from "../components/templates";
import useDashboard from "../hooks/useDashboard.js";
import { et } from "../lib/format.js";

export default function Dashboard() {
  const { summary, tests, n, setN, detail, job, showJob, closeJob, error, now, run } = useDashboard();

  if (!summary || !tests) return <div className="loading">Loading…</div>;

  const list = tests.tests;
  const t = list.find((x) => x.n === n);
  const pending = list.filter((x) => x.status !== "scored").at(-1);   // test waiting to be scored
  const running = job?.running;
  const ready = pending && new Date(pending.unlock_at) <= now;
  const p = detail?.prediction, r = detail?.results;

  // Scored tests, for the trend lines and "vs previous test" numbers
  const scored = list.filter((x) => x.status === "scored" && x.auc != null);
  const prev = t ? scored.filter((x) => x.n < t.n).at(-1) : null;

  let hint = "";
  if (pending && !ready) hint = `Test ${pending.n} can be scored after ${et(pending.unlock_at)}`;
  else if (pending) hint = `Test ${pending.n}: all flights have landed`;

  return (
    <DashboardLayout
      header={
        <Header tests={list} current={n} onSelect={setN} hint={hint} pending={pending}
          canPredict={!running && !pending} canScore={!running && !!pending && ready}
          onPredict={() => run("/predict")} onScore={() => run(`/score/${pending.n}`)} />
      }
      error={!running && error}
      side={<ModelPanel summary={summary} />}
      overlay={showJob && job?.kind && <ScriptOutput job={job} onClose={closeJob} />}
    >
      {!t || !p ? (
        <div className="loading">{list.length ? "Loading test…" : "No live tests yet. Press “Predict upcoming flights”."}</div>
      ) : (
        <div className="main">
          <StatusStrip test={t} prediction={p} results={r} now={now} />
          {r
            ? <ScoredResults test={t} results={r} testSet={summary.test_set} prev={prev} scored={scored} combined={tests.combined} />
            : <PredictionOverview prediction={p} ready={ready} now={now} />}
        </div>
      )}
    </DashboardLayout>
  );
}
