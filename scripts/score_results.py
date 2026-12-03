"""
score_results.py: LIVE TEST, step 2. Run this AFTER the flights have landed
(at least ~3 hours after the last scheduled arrival; the next day is safest).

What it does
------------
1. Reads a predictions file made by predict_upcoming.py (default: the newest one).
2. Asks AeroDataBox what actually happened: one call per origin airport for the
   same time window, so about 24 calls = 48 units.
3. Works out each flight's real arrival delay and whether it was late (15+ min),
   using the same definition as the training data.
4. Compares predictions with reality: ROC AUC, the threshold table, a confusion
   matrix, busy vs not-busy airports, and comparison to the test-set score.
5. Saves live_test/scored_<...>.csv and live_test/report_<...>.txt

Usage
-----
    python3 scripts/score_results.py                                    # highest-numbered test
    python3 scripts/score_results.py live_test/upcoming_test1_20261130_2107.csv
    python3 scripts/score_results.py --force                            # score even if some flights may not have landed

Notes for the report
--------------------
- Cancelled and diverted flights are left out, as in training.
- "Actual arrival" = AeroDataBox revisedTime (actual time) or, if missing, runwayTime
  (touchdown). BTS measures arrival at the GATE, so if only touchdown is known, the
  delay can be a few minutes (taxi-in) shorter than BTS would record.
"""

import argparse
import glob
import io
import os
import sys
from contextlib import redirect_stdout
from datetime import timedelta

import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
                             roc_auc_score, average_precision_score)

import aerodatabox
import weatherapi

# Run from the PROJECT folder (one level above scripts/), so paths like
# model/, Data/, live_test/ and weather_cache/ work wherever you start the script.
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(PROJECT_DIR)
from predict_upcoming import LIVE_DIR, MODEL_FILE, load_lookups, test_number

TEST_SET_ROC_AUC = 0.742      # notebook result (full data + weather); update if it changes


def actual_outcomes(pred, key):
    """Download what happened to each predicted flight."""
    lk = load_lookups()
    states = {a: lk["city"][a].split(", ")[-1] for a in pred["origin"].unique()}
    tz = weatherapi.get_station_timezones(states)
    frames = []
    for i, (a, g) in enumerate(pred.groupby("origin"), 1):
        # Same window as the predictions (+/- 30 min), split into <= 12 h pieces
        start = g["dep_sched_utc"].min() - timedelta(minutes=30)
        end = g["dep_sched_utc"].max() + timedelta(minutes=30)
        while start < end:
            stop = min(start + timedelta(hours=12), end)
            f_loc = start.tz_convert(tz[a]).tz_localize(None)
            t_loc = stop.tz_convert(tz[a]).tz_localize(None)
            frames.append(aerodatabox.flights_to_frame(
                aerodatabox.fetch_departures(a, f_loc, t_loc, key), a))
            start = stop
        print(f"[{i}/{pred['origin'].nunique()}] {a}: checked {len(g)} flights")
    return pd.concat(frames, ignore_index=True).drop_duplicates(["flight_number", "dep_sched_utc"])


def threshold_table(y, proba):
    rows = []
    for t in [0.3, 0.4, 0.5, 0.6, 0.7]:
        p = (proba >= t).astype(int)
        tn, fp, fn, tp = confusion_matrix(y, p, labels=[0, 1]).ravel()
        rows.append({"threshold": t, "accuracy": accuracy_score(y, p),
                     "late caught (recall)": tp / (tp + fn) if tp + fn else np.nan,
                     "precision": tp / (tp + fp) if tp + fp else np.nan,
                     "F1": f1_score(y, p, zero_division=0)})
    return pd.DataFrame(rows).round(3)


def report(s, threshold):
    """Print the scorecard (it's also saved to a .txt file)."""
    y, proba, pred = s["actual_late"], s["pred_proba"], s["pred_late"]
    print("=" * 70)
    print("LIVE TEST RESULTS")
    print("=" * 70)
    print(f"Flights scored: {len(s)}   |   actually late: {y.sum()} ({y.mean():.1%})")
    print(f"Predictions correct: {int(s['prediction_correct'].sum())} of {len(s)} ({s['prediction_correct'].mean():.1%})")
    print("Result types:")
    print(s["result_type"].value_counts().to_string())
    print()
    print(f"Average predicted chance of late: {proba.mean():.1%}")
    print(f"Baseline 'always on time' accuracy: {1 - y.mean():.1%}\n")

    if y.nunique() == 2:
        auc = roc_auc_score(y, proba)
        print(f"ROC AUC (live):      {auc:.3f}")
        print(f"ROC AUC (test set):  {TEST_SET_ROC_AUC:.3f}   -> difference {auc - TEST_SET_ROC_AUC:+.3f}")
        print(f"Average precision:   {average_precision_score(y, proba):.3f}   (baseline = {y.mean():.3f})\n")
    else:
        print("ROC AUC: not available (all flights had the same outcome)\n")

    print("Threshold table:")
    print(threshold_table(y, proba).to_string(index=False))

    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    print(f"\nConfusion matrix at threshold {threshold}:")
    print(f"                     predicted on time   predicted late")
    print(f"  actually on time   {tn:>17}   {fp:>14}")
    print(f"  actually late      {fn:>17}   {tp:>14}")

    print("\nBy airport group:")
    rows = []
    for grp, g in s.groupby("group"):
        auc = roc_auc_score(g["actual_late"], g["pred_proba"]) if g["actual_late"].nunique() == 2 else np.nan
        rows.append({"group": grp, "flights": len(g), "actual late %": round(100 * g["actual_late"].mean(), 1),
                     "predicted late %": round(100 * g["pred_late"].mean(), 1), "ROC AUC": round(auc, 3),
                     "recall": round(g.loc[g["actual_late"] == 1, "pred_late"].mean(), 3),
                     "accuracy": round(accuracy_score(g["actual_late"], g["pred_late"]), 3)})
    print(pd.DataFrame(rows).to_string(index=False))

    print("\nBy origin airport:")
    by_ap = (s.groupby(["group", "origin"])
              .agg(flights=("actual_late", "size"), actual_late_pct=("actual_late", "mean"),
                   avg_pred=("pred_proba", "mean"), avg_delay_min=("arr_delay", "mean"))
              .round(3).sort_values("actual_late_pct", ascending=False))
    print(by_ap.to_string())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("predictions", nargs="?", help="upcoming_*.csv file (default: newest)")
    ap.add_argument("--force", action="store_true", help="score even if some flights may not have landed")
    args = ap.parse_args()

    # Default: the highest-numbered test (upcoming_test2_... beats upcoming_test1_...)
    path = args.predictions or max(glob.glob(os.path.join(LIVE_DIR, "**", "upcoming_*.csv"), recursive=True),
                                   key=lambda p: (test_number(p), os.path.getmtime(p)), default=None)
    if not path:
        sys.exit("No predictions file found. Run predict_upcoming.py first.")
    pred = pd.read_csv(path, parse_dates=["dep_sched_utc", "arr_sched_utc"])
    for col in ["dep_sched_utc", "arr_sched_utc"]:
        pred[col] = pd.to_datetime(pred[col], utc=True)
    print(f"Scoring {path} ({len(pred)} flights)")
    if "pred_proba" not in pred:
        sys.exit("This file has no predictions (the model wasn't exported when it was made).")

    now = pd.Timestamp.now(tz="UTC")
    ready = pred["arr_sched_utc"].max() + timedelta(hours=3)
    if now < ready and not args.force:
        sys.exit(f"Too early: some flights haven't landed yet. Run after "
                 f"{ready.tz_convert('America/New_York'):%a %b %d %I:%M %p} ET (or use --force).")

    # Download what happened ONCE and save it, so re-scoring never spends API units again
    stem = os.path.basename(path).replace("upcoming_", "").replace(".csv", "")
    out_dir = os.path.dirname(path) or LIVE_DIR          # save results next to the predictions file
    actuals_file = os.path.join(out_dir, f"actuals_{stem}.csv")
    time_cols = ["dep_sched_utc", "dep_revised_utc", "dep_runway_utc",
                 "arr_sched_utc", "arr_revised_utc", "arr_runway_utc"]
    if os.path.exists(actuals_file):
        print(f"Using saved results from {actuals_file} (no API calls)")
        actual = pd.read_csv(actuals_file)
        for col in time_cols:
            actual[col] = pd.to_datetime(actual[col], utc=True)
    else:
        key = aerodatabox.get_api_key()
        actual = actual_outcomes(pred, key)
        actual.to_csv(actuals_file, index=False)

    s = pred.merge(actual[["flight_number", "dep_sched_utc", "status", "dep_revised_utc",
                           "arr_revised_utc", "arr_runway_utc", "arr_quality"]],
                   on=["flight_number", "dep_sched_utc"], how="left", suffixes=("_at_prediction", ""))

    # Real arrival time: revisedTime = gate arrival (what BTS measures); touchdown as backup.
    # NOTE: on a DEPARTURE board the status stays "Departed" even after landing, so we decide
    # "landed" from the arrival times themselves: real ("Live") times, at least 30 min in the past.
    s["actual_arrival_utc"] = s["arr_revised_utc"].fillna(s["arr_runway_utc"])
    s["arr_delay"] = (s["actual_arrival_utc"] - s["arr_sched_utc"]).dt.total_seconds() / 60
    landed = (s["arr_delay"].notna()
              & s["arr_quality"].fillna("").str.contains("Live")
              & (s["actual_arrival_utc"] < now - timedelta(minutes=30))
              & s["status"].isin(["Arrived", "Departed", "EnRoute", "Approaching", "Delayed", "Unknown"]))
    # Sanity check: an arrival before the flight even departed (e.g. the API attached the previous
    # day's arrival) or more than 3 h early is impossible -> treat as bad data, not "on time"
    impossible = landed & ((s["actual_arrival_utc"] < s["dep_sched_utc"]) | (s["arr_delay"] < -180))
    s["outcome"] = np.select(
        [s["status"].isin(["Canceled", "CanceledUncertain"]), s["status"] == "Diverted",
         s["status"].isna(), impossible, landed],
        ["cancelled", "diverted", "not found", "bad data", "arrived"], default="no arrival time")
    print("\nOutcomes:", s["outcome"].value_counts().to_dict())

    # Truth + was the prediction right? (only for flights that arrived; others stay blank)
    arrived = s["outcome"] == "arrived"
    s.loc[arrived, "actual_late"] = (s.loc[arrived, "arr_delay"] >= 15).astype(int)
    s.loc[arrived, "prediction_correct"] = (s.loc[arrived, "pred_late"] == s.loc[arrived, "actual_late"]).astype(int)
    s.loc[arrived, "result_type"] = np.select(
        [(s["pred_late"] == 1) & (s["actual_late"] == 1),
         (s["pred_late"] == 1) & (s["actual_late"] == 0),
         (s["pred_late"] == 0) & (s["actual_late"] == 1)],
        ["caught delay (true positive)", "false alarm (false positive)", "missed delay (false negative)"],
        default="correct on time (true negative)")[arrived.values]

    scored = s[arrived].copy()
    scored["actual_late"] = scored["actual_late"].astype(int)
    if scored.empty:
        sys.exit("No flights with a known arrival time yet. Try again later.")

    import joblib
    threshold = joblib.load(MODEL_FILE).get("threshold", 0.4) if os.path.exists(MODEL_FILE) else 0.4
    buf = io.StringIO()
    with redirect_stdout(buf):
        print(f"Predictions file: {path}")
        print(f"Outcomes of all {len(s)} predicted flights: {s['outcome'].value_counts().to_dict()}\n")
        report(scored, threshold)
    print(buf.getvalue())

    stem = os.path.basename(path).replace("upcoming_", "").replace(".csv", "")
    s.to_csv(os.path.join(out_dir, f"scored_{stem}.csv"), index=False)
    with open(os.path.join(out_dir, f"report_{stem}.txt"), "w") as f:
        f.write(buf.getvalue())
    print(f"Saved {os.path.join(out_dir, f'scored_{stem}.csv')} and {os.path.join(out_dir, f'report_{stem}.txt')}")
    print(f"API calls this run: {aerodatabox.calls_made} (= {aerodatabox.calls_made * aerodatabox.UNITS_PER_CALL} units)")


if __name__ == "__main__":
    main()
