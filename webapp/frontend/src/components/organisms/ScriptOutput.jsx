import { useEffect, useRef } from "react";

// Dark "terminal" pop-up that shows the predict / score script output live.
export default function ScriptOutput({ job, onClose }) {
  const ref = useRef(null);
  // Keep the newest line in view.
  useEffect(() => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight; }, [job.log.length]);
  const name = job.kind === "predict" ? "predict_upcoming.py" : "score_results.py";
  return (
    <div className="overlay">
      <div className="term">
        <div className="term-h">
          <span>{job.running ? "Running" : job.returncode === 0 ? "Finished" : "Stopped"}: scripts/{name}</span>
          {!job.running && <button onClick={onClose}>Close</button>}
        </div>
        <pre ref={ref}>{job.log.length ? job.log.join("\n") : "Starting…"}</pre>
      </div>
    </div>
  );
}
