// All the data for the dashboard: loads it from the Python server, runs the
// predict / score scripts, and reloads when a script finishes.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, post } from "../lib/api.js";

export default function useDashboard() {
  const [summary, setSummary] = useState(null); // the model + 2024 results
  const [tests, setTests] = useState(null);     // list of live tests
  const [n, setN] = useState(null);             // test number being shown
  const [detail, setDetail] = useState(null);   // details of test n
  const [job, setJob] = useState(null);         // the script that is running (or last ran)
  const [showJob, setShowJob] = useState(false);
  const [error, setError] = useState(null);
  const [now, setNow] = useState(new Date());   // ticks every 15 s for the countdowns
  const wasRunning = useRef(false);

  const loadTests = useCallback(async (pickNewest) => {
    const t = await api("/tests");
    setTests(t);
    if (t.tests.length && pickNewest) setN(t.tests[t.tests.length - 1].n);
    return t;
  }, []);

  // First load.
  useEffect(() => {
    api("/summary").then(setSummary).catch((e) => setError(e.message));
    loadTests(true).catch((e) => setError(e.message));
    api("/job").then((j) => { setJob(j); if (j.running) setShowJob(true); });
    const id = setInterval(() => setNow(new Date()), 15000);
    return () => clearInterval(id);
  }, [loadTests]);

  // Load the chosen test.
  const loadDetail = useCallback(() => {
    if (n != null) api(`/tests/${n}`).then(setDetail).catch((e) => setError(e.message));
  }, [n]);
  useEffect(loadDetail, [loadDetail]);

  // Check on a running script once a second.
  useEffect(() => {
    if (!job?.running) return;
    const id = setInterval(() => api("/job").then(setJob), 1000);
    return () => clearInterval(id);
  }, [job]);

  // When a script finishes, reload everything and show the new / scored test.
  useEffect(() => {
    if (!job) return;
    if (wasRunning.current && !job.running) {
      loadTests(job.kind === "predict").then(() => {
        if (job.kind === "score") { setN(job.test); api(`/tests/${job.test}`).then(setDetail); }
        else loadDetail();
      });
      if (job.returncode === 0) setTimeout(() => setShowJob(false), 1500);
    }
    wasRunning.current = job.running;
  }, [job, loadTests, loadDetail]);

  // Start a script on the server (path = "/predict" or "/score/<n>").
  async function run(path) {
    setError(null);
    try { await post(path, { hours_ahead: 12 }); setJob(await api("/job")); setShowJob(true); }
    catch (e) { setError(e.message); }
  }

  return {
    summary, tests, n, setN, detail: detail && detail.n === n ? detail : null,
    job, showJob, closeJob: () => setShowJob(false), error, now, run,
  };
}
