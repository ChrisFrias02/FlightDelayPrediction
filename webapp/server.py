"""
Backend for the React dashboard.

Start everything with ONE command from the project folder:
    python3 webapp/server.py

Then open http://localhost:5050 (it opens automatically).

What this file does:
  - Serves the React page (the built files in webapp/frontend/dist).
  - Gives the page its data through small "API" addresses, e.g. /api/summary.
  - Runs scripts/predict_upcoming.py and scripts/score_results.py when you
    press the Predict / Score buttons, and streams their printed output
    back to the page so the audience can watch them work.
"""

import glob
import json
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request, send_from_directory
from sklearn.metrics import roc_auc_score, roc_curve

# Always work from the project folder, no matter where the command was run.
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(PROJECT_DIR)

DIST_DIR = os.path.join(PROJECT_DIR, "webapp", "frontend", "dist")
MODEL_INFO_FILE = os.path.join("model", "model_info.json")
PORT = 5050

# ---------------------------------------------------------------------------
# Results from the notebook (2024 data; test set = days the model never saw)
# ---------------------------------------------------------------------------
TEST_SET = {"auc": 0.742, "f1": 0.470, "recall": 0.675, "precision": 0.361,
            "accuracy": 0.804, "late_rate": 0.211, "train_flights": "5.56M", "all_flights": "7M"}
MODEL_STEPS = [
    {"name": "Basic flight info", "auc": 0.683},
    {"name": "+ Airport traffic & holidays", "auc": 0.701},
    {"name": "+ Weather (1M sample)", "auc": 0.731},
    {"name": "+ Weather, all 5.56M flights", "auc": 0.742},
]
OTHER_MODELS = [{"name": "Gradient boosting", "auc": 0.705},
                {"name": "Separate weather model (stacking)", "auc": 0.698}]
LITERATURE = [
    {"name": "Published: schedule + weather only", "low": 0.68, "high": 0.73, "ours": False},
    {"name": "Our random forest", "low": 0.742, "high": 0.742, "ours": True},
    {"name": "Published: + plane's previous delay", "low": 0.85, "high": 0.88, "ours": False},
    {"name": "Published: with after-takeoff info (leakage)", "low": 0.90, "high": 0.95, "ours": False},
]
AIRPORT_NAMES = {
    "ATL": "Atlanta", "DFW": "Dallas/Fort Worth", "DEN": "Denver", "ORD": "Chicago O'Hare",
    "CLT": "Charlotte", "LAX": "Los Angeles", "PHX": "Phoenix", "LAS": "Las Vegas", "SEA": "Seattle",
    "LGA": "New York LaGuardia", "MCO": "Orlando", "BOS": "Boston", "KOA": "Kona, HI", "LIH": "Lihue, HI",
    "SYR": "Syracuse", "AVL": "Asheville", "MSN": "Madison", "SFB": "Orlando Sanford",
    "ECP": "Panama City, FL", "EYW": "Key West", "FSD": "Sioux Falls", "FAR": "Fargo",
    "TLH": "Tallahassee", "STT": "St. Thomas, USVI",
}
RISK_BINS = [0, 0.25, 0.35, 0.45, 1.01]
RISK_LABELS = ["<25%", "25–35%", "35–45%", "45%+"]

# ---------------------------------------------------------------------------
# Plain-English feature names (for the importance chart)
# ---------------------------------------------------------------------------
PLAIN = {
    "dep_hour": "Departure hour", "arr_hour": "Arrival hour", "day_of_year": "Day of year",
    "day_of_month": "Day of month", "day_of_week": "Day of week", "month": "Month",
    "crs_dep_time": "Scheduled departure time", "crs_arr_time": "Scheduled arrival time",
    "crs_elapsed_time": "Scheduled flight length", "distance": "Distance",
    "days_to_holiday": "Days to nearest holiday", "op_unique_carrier": "Airline",
    "origin": "Origin airport", "dest": "Destination airport", "origin_state": "Origin state",
    "dest_state": "Destination state", "origin_city_name": "Origin city", "dest_city_name": "Destination city",
    "te_carrier_origin": "Airline's past delays at this airport", "te_route": "Route's past delays",
    "te_dest": "Destination's past delays", "te_origin": "Origin's past delays",
    "carrier_day_flights": "Airline's flights that day", "origin_day_flights": "Origin's flights that day",
    "origin_hour_flights": "Origin's flights that hour", "dest_hour_flights": "Destination's flights that hour",
}
WX = {"temp_f": "temperature", "wind_kt": "wind speed", "gust_kt": "wind gusts",
      "visibility_mi": "visibility", "ceiling_ft": "cloud ceiling", "precip_in": "precipitation",
      "thunder": "thunderstorm", "snow": "snow", "rain": "rain", "fog": "fog", "freezing": "freezing rain",
      "max_precip_3h": "heaviest precip (3h)", "max_gust_3h": "strongest gust (3h)",
      "min_vis_3h": "lowest visibility (3h)", "min_ceiling_3h": "lowest clouds (3h)",
      "thunder_3h": "thunder (3h)", "snow_3h": "snow (3h)"}


def plain_name(f):
    for side, label in [("origin_wx_", "Origin"), ("dest_wx_", "Destination")]:
        if f.startswith(side):
            return f"{label} {WX.get(f[len(side):], f[len(side):])}"
    return PLAIN.get(f, f.replace("_", " ").capitalize())


def category(f):
    if "_wx_" in f:
        return "Weather"
    if f.startswith("te_"):
        return "Delay history"
    if f.endswith("_flights"):
        return "Airport traffic"
    return "Schedule & route"


# ---------------------------------------------------------------------------
# Reading the live test files
# ---------------------------------------------------------------------------
_csv_cache = {}


def read_csv(path):
    """Read a CSV once and remember it until the file changes."""
    key = (path, os.path.getmtime(path))
    if key not in _csv_cache:
        df = pd.read_csv(path)
        for col in ["prediction_time_utc", "dep_sched_utc", "arr_sched_utc"]:
            if col in df:
                df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
        _csv_cache[key] = df
    return _csv_cache[key]


def find_tests():
    """Every live test in live_test/ (any sub-folder): its predictions and scored files."""
    tests = {}
    for path in glob.glob(os.path.join("live_test", "**", "*.csv"), recursive=True):
        name = os.path.basename(path).lower()
        m = re.search(r"test(\d+)", name)
        if not m:
            continue
        t = tests.setdefault(int(m.group(1)), {"n": int(m.group(1)), "pred": None, "scored": None})
        if name.startswith("scored"):
            t["scored"] = path
        elif name.startswith(("upcoming", "predictions")):
            t["pred"] = path
    return {n: t for n, t in sorted(tests.items()) if t["pred"]}


def iso(ts):
    return None if ts is None or pd.isna(ts) else pd.Timestamp(ts).isoformat()


def now_utc():
    return pd.Timestamp(datetime.now(timezone.utc))


def unlock_time(pred_df):
    return pred_df["arr_sched_utc"].max() + pd.Timedelta(hours=3)


def flight_label(df):
    num = df["flight_number"].astype(str).str.replace(r"^[A-Z0-9]{2}\s*", "", regex=True)
    return df["airline_iata"].astype(str) + " " + num


def metrics(d, threshold):
    y, p = d["actual_late"], d["pred_proba"]
    pred = (p >= threshold).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    auc = float(roc_auc_score(y, p)) if y.nunique() == 2 else None
    return {"n": int(len(d)), "late": int(y.sum()), "late_rate": float(y.mean()), "auc": auc,
            "recall": tp / (tp + fn) if tp + fn else None,
            "precision": tp / (tp + fp) if tp + fp else None,
            "accuracy": (tp + tn) / len(d), "baseline_acc": float(1 - y.mean()),
            "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def verdict(auc):
    if auc is None:
        return {"text": "Not enough data", "tone": "warn"}
    if auc >= 0.70:
        return {"text": "Strong: as good as on 2024 data", "tone": "good"}
    if auc >= 0.60:
        return {"text": "Useful: clearly better than guessing", "tone": "good"}
    if auc >= 0.55:
        return {"text": "Weak: only slightly better than guessing", "tone": "warn"}
    return {"text": "No better than guessing on this day", "tone": "bad"}


def scored_rows(df):
    d = df[df["actual_late"].notna()].copy()
    d["actual_late"] = d["actual_late"].astype(int)
    return d


def test_status(t):
    if t["scored"]:
        return "scored"
    return "ready" if now_utc() >= unlock_time(read_csv(t["pred"])) else "waiting"


# ---------------------------------------------------------------------------
# Background job: runs a script and keeps its printed output for the page
# ---------------------------------------------------------------------------
JOB = {"running": False, "kind": None, "test": None, "log": [], "returncode": None,
       "started": None, "finished": None}
JOB_LOCK = threading.Lock()


def start_job(kind, args, test=None):
    with JOB_LOCK:
        if JOB["running"]:
            return False
        JOB.update(running=True, kind=kind, test=test, log=[], returncode=None,
                   started=time.time(), finished=None)

    def run():
        proc = subprocess.Popen([sys.executable, "-u"] + args, cwd=PROJECT_DIR,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:
            JOB["log"].append(line.rstrip())
        proc.wait()
        JOB.update(running=False, returncode=proc.returncode, finished=time.time())

    threading.Thread(target=run, daemon=True).start()
    return True


# ---------------------------------------------------------------------------
# The web server
# ---------------------------------------------------------------------------
app = Flask(__name__, static_folder=None)


@app.get("/api/summary")
def summary():
    with open(MODEL_INFO_FILE) as f:
        info = json.load(f)
    imp = sorted(info["importance"].items(), key=lambda kv: -kv[1])
    features = [{"feature": k, "name": plain_name(k), "category": category(k), "importance": v} for k, v in imp]
    cats = {}
    for f in features:
        c = cats.setdefault(f["category"], {"category": f["category"], "share": 0.0, "count": 0})
        c["share"] += f["importance"]; c["count"] += 1
    return jsonify({
        "model": {"params": info["params"], "threshold": info["threshold"],
                  "n_features": info["n_features"], "tree_depth_avg": info["tree_depth_avg"]},
        "test_set": TEST_SET, "steps": MODEL_STEPS, "other_models": OTHER_MODELS,
        "literature": LITERATURE, "features": features[:15],
        "categories": sorted(cats.values(), key=lambda c: -c["share"]),
    })


@app.get("/api/tests")
def list_tests():
    threshold = json.load(open(MODEL_INFO_FILE))["threshold"]
    out = []
    for n, t in find_tests().items():
        p = read_csv(t["pred"])
        row = {"n": n, "status": test_status(t), "predicted_at": iso(p["prediction_time_utc"].min()),
               "flights": int(len(p)), "unlock_at": iso(unlock_time(p))}
        if t["scored"]:
            m = metrics(scored_rows(read_csv(t["scored"])), threshold)
            row.update(scored=m["n"], auc=m["auc"], late_rate=m["late_rate"],
                       recall=m["recall"], precision=m["precision"])
        out.append(row)
    pooled = [scored_rows(read_csv(t["scored"])) for t in find_tests().values() if t["scored"]]
    combined = metrics(pd.concat(pooled), threshold) if pooled else None
    return jsonify({"tests": out, "combined": combined, "now": iso(now_utc())})


@app.get("/api/tests/<int:n>")
def test_detail(n):
    threshold = json.load(open(MODEL_INFO_FILE))["threshold"]
    tests = find_tests()
    if n not in tests:
        return jsonify({"error": f"Test {n} not found"}), 404
    t = tests[n]
    p = read_csv(t["pred"])

    hist_counts, edges = np.histogram(p["pred_proba"], bins=np.arange(0, 0.8001, 0.025))
    per = p.groupby("origin").agg(flights=("pred_proba", "size"), avg_risk=("pred_proba", "mean"),
                                  flagged=("pred_late", "sum"), group=("group", "first")).reset_index()
    flights = pd.DataFrame({
        "flight": flight_label(p), "origin": p["origin"], "dest": p["dest"],
        "to": p.get("dest_city_name", p["dest"]), "group": p["group"],
        "departs": pd.to_datetime(p["dep_sched_local"]).dt.strftime("%a %-I:%M %p"),
        "dep_utc": p["dep_sched_utc"].map(iso), "risk": p["pred_proba"].round(4),
        "temp": p.get("origin_wx_temp_f"), "wind": p.get("origin_wx_wind_kt"),
        "rain": (p.filter(regex=r"_wx_(rain|snow|thunder)$").fillna(0) > 0).any(axis=1),
    }).sort_values("risk", ascending=False)
    wet = int(flights["rain"].sum())

    detail = {
        "n": n, "status": test_status(t),
        "prediction": {
            "predicted_at": iso(p["prediction_time_utc"].min()),
            "first_dep": iso(p["dep_sched_utc"].min()), "last_dep": iso(p["dep_sched_utc"].max()),
            "unlock_at": iso(unlock_time(p)), "flights": int(len(p)), "airports": int(p["origin"].nunique()),
            "busy": int((p["group"] == "busy").sum()), "small": int((p["group"] != "busy").sum()),
            "flagged": int((p["pred_proba"] >= threshold).sum()), "avg_risk": float(p["pred_proba"].mean()),
            "max_risk": float(p["pred_proba"].max()), "wet": wet,
            "histogram": [{"bin": round(float(e), 3), "count": int(c)} for e, c in zip(edges[:-1], hist_counts)],
            "airports_list": [{"code": r.origin, "name": AIRPORT_NAMES.get(r.origin, r.origin), "group": r.group,
                               "flights": int(r.flights), "avg_risk": float(r.avg_risk), "flagged": int(r.flagged)}
                              for r in per.sort_values("avg_risk", ascending=False).itertuples()],
            "flight_list": json.loads(flights.to_json(orient="records")),
        },
        "results": None,
    }

    if t["scored"]:
        s_all = read_csv(t["scored"])
        d = scored_rows(s_all)
        m = metrics(d, threshold)
        d["level"] = pd.cut(d["pred_proba"], RISK_BINS, labels=RISK_LABELS, right=False)
        lv = d.groupby("level", observed=False)["actual_late"].agg(["size", "mean"]).reset_index()
        fpr, tpr, _ = roc_curve(d["actual_late"], d["pred_proba"])
        idx = np.unique(np.linspace(0, len(fpr) - 1, min(120, len(fpr))).astype(int))
        groups = []
        for g, label in [("busy", "Busy airports"), ("not_busy", "Small airports")]:
            sub = d[d["group"] == g]
            if len(sub):
                gm = metrics(sub, threshold)
                gm.update(label=label, avg_risk=float(sub["pred_proba"].mean()))
                groups.append(gm)
        per_ap = d.groupby("origin").agg(flights=("actual_late", "size"), actual=("actual_late", "mean"),
                                         risk=("pred_proba", "mean"), delay=("arr_delay", "mean")).reset_index()
        fl = pd.DataFrame({
            "flight": flight_label(d), "route": d["origin"] + " → " + d["dest"], "origin": d["origin"],
            "risk": d["pred_proba"].round(4), "delay": d["arr_delay"].round(0),
            "result": d["result_type"].astype(str).str.replace(r"\s*\(.*\)", "", regex=True),
        }).sort_values("risk", ascending=False)
        detail["results"] = {
            **m, "predicted": int(len(s_all)),
            "outcomes": s_all["outcome"].value_counts().to_dict() if "outcome" in s_all else {},
            "verdict": verdict(m["auc"]),
            "levels": [{"label": r.level, "flights": int(r.size), "late": None if pd.isna(r.mean) else float(r.mean)}
                       for r in lv.rename(columns={"size": "size", "mean": "mean"}).itertuples()],
            "roc": [{"fpr": float(fpr[i]), "tpr": float(tpr[i])} for i in idx],
            "groups": groups,
            "airports": [{"code": r.origin, "flights": int(r.flights), "actual": float(r.actual),
                          "risk": float(r.risk), "delay": None if pd.isna(r.delay) else float(r.delay)}
                         for r in per_ap.sort_values("actual", ascending=False).itertuples()],
            "flights": json.loads(fl.to_json(orient="records")),
        }
    return jsonify(detail)


@app.post("/api/predict")
def predict():
    waiting = [n for n, t in find_tests().items() if not t["scored"]]
    if waiting:
        return jsonify({"error": f"Test {waiting[-1]} is already set up and waiting to be scored. "
                                 "Score it first, so you don't spend API units on a second test."}), 409
    hours = float((request.get_json(silent=True) or {}).get("hours_ahead", 12))
    hours = max(1.0, min(12.0, hours))
    if not start_job("predict", [os.path.join("scripts", "predict_upcoming.py"), "--hours-ahead", str(hours)]):
        return jsonify({"error": "Another job is already running."}), 409
    return jsonify({"ok": True})


@app.post("/api/score/<int:n>")
def score(n):
    tests = find_tests()
    if n not in tests:
        return jsonify({"error": f"Test {n} not found"}), 404
    t = tests[n]
    if t["scored"]:
        return jsonify({"error": f"Test {n} is already scored."}), 409
    unlock = unlock_time(read_csv(t["pred"]))
    if now_utc() < unlock:
        return jsonify({"error": "Too early: some flights may not have landed yet."}), 409
    if not start_job("score", [os.path.join("scripts", "score_results.py"), t["pred"]], test=n):
        return jsonify({"error": "Another job is already running."}), 409
    return jsonify({"ok": True})


@app.get("/api/job")
def job():
    return jsonify({**JOB, "log": JOB["log"][-300:]})


# Serve the React app (everything that is not /api/...)
@app.get("/", defaults={"path": ""})
@app.get("/<path:path>")
def frontend(path):
    if not os.path.isdir(DIST_DIR):
        return ("The React app is not built yet. Run:  cd webapp/frontend && npm install && npm run build", 500)
    if path and os.path.exists(os.path.join(DIST_DIR, path)):
        return send_from_directory(DIST_DIR, path)
    return send_from_directory(DIST_DIR, "index.html")


if __name__ == "__main__":
    url = f"http://localhost:{PORT}"
    print(f"\n  Flight delay dashboard running at {url}\n  Press Ctrl+C to stop.\n")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
