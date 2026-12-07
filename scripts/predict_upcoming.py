"""
predict_upcoming.py: LIVE TEST, step 1. Run this BEFORE the flights depart.

What it does
------------
1. Picks 12 busy and 12 not-busy US airports (by 2024 departures per day).
2. Downloads their upcoming departures from AeroDataBox (1 call per airport).
3. Keeps domestic flights by the airlines the model was trained on, then samples
   up to --per-group flights from each group (default 500 busy + 500 not busy).
4. Builds the SAME features the model was trained on (schedule, congestion,
   holidays, weather as of right now).
5. If model/flight_model.joblib exists (exported from the notebook), it predicts
   the chance each flight arrives 15+ min late and locks the predictions in.
6. Saves everything to live_test/upcoming_<date>_<time>.csv

Later (after the flights land), run scripts/score_results.py to compare with what happened.

Usage
-----
    python3 scripts/predict_upcoming.py                     # flights departing in the next 6 hours
    python3 scripts/predict_upcoming.py --hours-ahead 10    # up to 12
    python3 scripts/predict_upcoming.py --per-group 300

API budget: about 24 calls = 48 of your 400 free units per month.

Approximations vs the training data (mention these in the report)
-------------------------------------------------------------------
- Congestion features (origin_hour_flights etc.) use the TYPICAL 2024 value for the
  same airport, weekday and hour, because the API doesn't give the full US schedule.
- Regional flights (e.g. "DL 4814" flown by Endeavor 9E) are mapped to their operating
  carrier using 2024 flight numbers. If unknown, the marketing airline is used.
- Weather is "as of prediction time", which may be a few hours before departure. In
  training it was the last report before departure.
"""

import argparse
import glob
import os
import pickle
import re
import sys
from datetime import timedelta

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

import aerodatabox
import weatherapi

# Run from the PROJECT folder (one level above scripts/), so paths like
# model/, Data/, live_test/ and weather_cache/ work wherever you start the script.
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(PROJECT_DIR)

LIVE_DIR = "live_test"
LOOKUPS_FILE = os.path.join(LIVE_DIR, "lookups_2024.pkl")
TRAINING_CSV = os.path.join("Data", "flight_data_2024.csv")
MODEL_FILE = os.path.join("model", "flight_model.joblib")

# Airlines in the training data (BTS reporting carriers)
BTS_CARRIERS = {"AA", "UA", "WN", "DL", "OO", "YX", "NK", "F9", "AS",
                "9E", "MQ", "OH", "B6", "G4", "HA"}
# Regional airlines that fly under a big airline's flight numbers
CARRIER_FAMILIES = {"DL": ["DL", "9E", "OO", "YX"],
                    "AA": ["AA", "MQ", "OH", "YX", "OO"],
                    "UA": ["UA", "OO", "YX"],
                    "AS": ["AS", "OO"]}


# ---------------------------------------------------------------------------
# One-time: lookup tables from the 2024 training data
# ---------------------------------------------------------------------------
def build_lookups():
    """Read the 2024 data once and save the tables the live script needs (~1-2 min)."""
    print("Building lookup tables from 2024 data (first run only, ~1-2 min)...")
    cols = ["fl_date", "day_of_week", "op_unique_carrier", "op_carrier_fl_num", "origin",
            "origin_city_name", "dest", "dest_city_name", "crs_dep_time", "crs_arr_time", "distance"]
    d = pd.read_csv(TRAINING_CSV, usecols=cols)
    d["dep_hour"] = (d["crs_dep_time"] // 100) % 24
    d["arr_hour"] = (d["crs_arr_time"] // 100) % 24
    dow = d.groupby("fl_date")["day_of_week"].first()

    def typical(keys, extra):
        """Average count per day for `keys`, then averaged across days with the same weekday."""
        per_day = d.groupby(["fl_date"] + keys).size().rename("n").reset_index()
        per_day["dow"] = per_day["fl_date"].map(dow)
        return per_day.groupby(extra).n.mean()

    lk = {
        "origin_hour": typical(["origin", "dep_hour"], ["origin", "dow", "dep_hour"]),
        "dest_hour": typical(["dest", "arr_hour"], ["dest", "dow", "arr_hour"]),
        "origin_day": typical(["origin"], ["origin", "dow"]),
        "carrier_day": typical(["op_unique_carrier"], ["op_unique_carrier", "dow"]),
        "distance": d.groupby(["origin", "dest"])["distance"].median(),
        "city": pd.concat([d.drop_duplicates("origin").set_index("origin")["origin_city_name"],
                           d.drop_duplicates("dest").set_index("dest")["dest_city_name"]]
                          ).groupby(level=0).first(),
        # which operating carrier flew flight number N from airport X in 2024
        "flight_carrier": (d.dropna(subset=["op_carrier_fl_num"])
                           .assign(num=lambda x: x["op_carrier_fl_num"].astype(int))
                           .groupby(["num", "origin", "op_unique_carrier"]).size()),
        "daily_departures": d.groupby("origin").size() / d["fl_date"].nunique(),
    }
    os.makedirs(LIVE_DIR, exist_ok=True)
    with open(LOOKUPS_FILE, "wb") as f:
        pickle.dump(lk, f)
    return lk


def test_number(path):
    """'live_test/upcoming_test2_20261202_1754.csv' -> 2 (0 if the name has no test number)."""
    m = re.search(r"upcoming_test(\d+)_", os.path.basename(path))
    return int(m.group(1)) if m else 0


def next_test_number():
    """Files are named upcoming_test1_..., upcoming_test2_..., so the next run gets the next number."""
    # also looks inside subfolders (e.g. live_test/TEST1DATA/), so moving old tests is fine
    existing = glob.glob(os.path.join(LIVE_DIR, "**", "upcoming_test*_*.csv"), recursive=True)
    numbers = [test_number(p) for p in existing]
    # also count organized folders like live_test/TEST1DATA, TEST2DATA (files inside may be renamed)
    for folder in glob.glob(os.path.join(LIVE_DIR, "TEST*DATA")):
        m = re.search(r"TEST(\d+)DATA", os.path.basename(folder), re.IGNORECASE)
        numbers.append(int(m.group(1)) if m else 0)
    return max(numbers, default=0) + 1


def load_lookups():
    if os.path.exists(LOOKUPS_FILE):
        with open(LOOKUPS_FILE, "rb") as f:
            return pickle.load(f)
    return build_lookups()


def pick_airports(lk, n_busy=12, n_quiet=12):
    """Busy = top airports by daily departures. Not busy = evenly spread picks among
    airports with 15-45 departures/day (enough flights to sample, but quiet)."""
    daily = lk["daily_departures"].sort_values(ascending=False)
    # skip the Pacific territories (no weather station / very few flights)
    daily = daily[~daily.index.isin(["GUM", "SPN", "PPG"])]
    busy = list(daily.index[:n_busy])
    quiet_pool = daily[(daily >= 15) & (daily <= 45)]
    idx = np.linspace(0, len(quiet_pool) - 1, n_quiet).round().astype(int)
    quiet = list(quiet_pool.index[idx])
    return busy, quiet


# ---------------------------------------------------------------------------
# Features: rebuild exactly what the notebook builds for each flight
# ---------------------------------------------------------------------------
def holiday_dates(years):
    cal = USFederalHolidayCalendar().holidays(f"{min(years) - 1}-12-01", f"{max(years) + 1}-01-31")
    fixed = [pd.Timestamp(f"{y}-{md}") for y in range(min(years) - 1, max(years) + 2)
             for md in ["01-01", "06-19", "07-04", "11-11", "12-25"]]   # actual days, not "observed"
    return pd.DatetimeIndex(sorted(set(cal) | set(fixed)))


def operating_carrier(row, lk):
    """'DL4814' from JFK -> '9E' if Endeavor flew DL4814 from JFK in 2024, else 'DL'."""
    airline = row["airline_iata"]
    family = CARRIER_FAMILIES.get(airline, [airline])
    try:
        num = int("".join(ch for ch in row["flight_number"][2:] if ch.isdigit()))
        seen = lk["flight_carrier"].loc[(num, row["origin"])]
        seen = seen[seen.index.isin(family)]
        if len(seen):
            return seen.idxmax()
    except (KeyError, ValueError):
        pass
    return airline


def build_features(f, lk):
    """f: flights table from aerodatabox.flights_to_frame (+ op_unique_carrier)."""
    dep_local, arr_local = f["dep_sched_local"], f["arr_sched_local"]
    out = pd.DataFrame(index=f.index)
    out["fl_date"] = dep_local.dt.strftime("%Y-%m-%d")
    out["month"] = dep_local.dt.month
    out["day_of_month"] = dep_local.dt.day
    out["day_of_week"] = dep_local.dt.dayofweek + 1            # BTS: 1 = Monday ... 7 = Sunday
    out["op_unique_carrier"] = f["op_unique_carrier"]
    out["origin"], out["dest"] = f["origin"], f["dest"]
    out["origin_city_name"] = f["origin"].map(lk["city"])
    out["dest_city_name"] = f["dest"].map(lk["city"])
    out["origin_state"] = out["origin_city_name"].str.split(", ").str[-1]
    out["crs_dep_time"] = dep_local.dt.hour * 100 + dep_local.dt.minute
    out["crs_arr_time"] = arr_local.dt.hour * 100 + arr_local.dt.minute
    out["dep_hour"] = dep_local.dt.hour
    out["arr_hour"] = arr_local.dt.hour
    out["crs_elapsed_time"] = (f["arr_sched_utc"] - f["dep_sched_utc"]).dt.total_seconds() / 60
    out["distance"] = [lk["distance"].get((o, d), np.nan) for o, d in zip(out["origin"], out["dest"])]

    # Congestion: typical 2024 value for the same airport / weekday / hour
    get = lambda table, keys: [table.get(k, np.nan) for k in keys]
    out["origin_hour_flights"] = get(lk["origin_hour"], zip(out["origin"], out["day_of_week"], out["dep_hour"]))
    out["dest_hour_flights"] = get(lk["dest_hour"], zip(out["dest"], out["day_of_week"], out["arr_hour"]))
    out["origin_day_flights"] = get(lk["origin_day"], zip(out["origin"], out["day_of_week"]))
    out["carrier_day_flights"] = get(lk["carrier_day"], zip(out["op_unique_carrier"], out["day_of_week"]))

    # Calendar
    dates = pd.to_datetime(out["fl_date"])
    hol = holiday_dates(dates.dt.year.unique())
    out["days_to_holiday"] = [int(np.abs((hol - d).days).min()) for d in dates]
    out["day_of_year"] = dates.dt.dayofyear

    # Combinations (turned into historical late rates by the saved target encoder)
    out["route"] = out["origin"] + "_" + out["dest"]
    out["carrier_origin"] = out["op_unique_carrier"] + "_" + out["origin"]
    return out


def predict(df, model_file):
    """Apply the model exported from the notebook (same steps as notebook cells 15-20)."""
    import joblib
    b = joblib.load(model_file)
    X = df[b["categorical_features"] + b["numeric_features"] + ["route", "carrier_origin"]].copy()
    te = b["target_enc"].transform(X[b["target_enc_features"]])
    for i, col in enumerate(b["target_enc_features"]):
        X["te_" + col] = te[:, i]
    X = X.drop(columns=["route", "carrier_origin"])
    X[b["categorical_features"]] = b["encoder"].transform(X[b["categorical_features"]])
    X = X[b["feature_columns"]]
    proba = b["model"].predict_proba(X)[:, 1]
    return proba, b.get("threshold", 0.4)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours-ahead", type=float, default=6, help="look this far ahead (max 12)")
    ap.add_argument("--per-group", type=int, default=500, help="flights to sample per group")
    ap.add_argument("--model", default=MODEL_FILE)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    hours = min(max(args.hours_ahead, 1), 12)

    key = aerodatabox.get_api_key()
    lk = load_lookups()
    busy, quiet = pick_airports(lk)
    group = {a: "busy" for a in busy} | {a: "not_busy" for a in quiet}
    print(f"Busy airports:     {', '.join(busy)}")
    print(f"Not-busy airports: {', '.join(quiet)}")

    # Each airport's time zone (the API wants LOCAL times)
    states = {a: lk["city"][a].split(", ")[-1] for a in group}
    tz = weatherapi.get_station_timezones(states)

    now = pd.Timestamp.now(tz="UTC").floor("min")
    start_utc, end_utc = now + timedelta(minutes=30), now + timedelta(hours=hours)
    frames = []
    for i, a in enumerate(group, 1):
        if a not in tz:
            print(f"[{i}/{len(group)}] {a}: no time zone, skipped")
            continue
        f_loc = start_utc.tz_convert(tz[a]).tz_localize(None)
        t_loc = end_utc.tz_convert(tz[a]).tz_localize(None)
        flights = aerodatabox.flights_to_frame(aerodatabox.fetch_departures(a, f_loc, t_loc, key), a)
        print(f"[{i}/{len(group)}] {a}: {len(flights)} departures listed")
        frames.append(flights)
    f = pd.concat(frames, ignore_index=True)

    # Keep flights the model can fairly predict
    f = f[~f["is_cargo"].astype(bool)
          & (f["codeshare_status"] != "IsCodeshared")
          & ~f["status"].isin(["Canceled", "CanceledUncertain", "Diverted"])   # training excluded these
          & f["dep_sched_utc"].between(start_utc, end_utc)
          & f["arr_sched_utc"].notna()
          & f["dep_sched_local"].notna() & f["arr_sched_local"].notna()       # need local clock times for features
          & f["dest"].isin(lk["city"].index)]                                 # domestic airports only
    f = f.drop_duplicates(["flight_number", "dep_sched_utc"])
    f["op_unique_carrier"] = f.apply(operating_carrier, axis=1, lk=lk)
    f = f[f["op_unique_carrier"].isin(BTS_CARRIERS)]
    f["group"] = f["origin"].map(group)

    # Sample up to --per-group flights from each group
    f = pd.concat([g.sample(min(len(g), args.per_group), random_state=args.seed)
                   for _, g in f.groupby("group")], ignore_index=True)
    print(f"\nSampled {len(f)} flights: {f['group'].value_counts().to_dict()}")
    if f.empty:
        sys.exit("No flights to predict. Try a larger --hours-ahead or a busier time of day.")

    feats = build_features(f, lk)
    print("Downloading live weather...")
    feats = weatherapi.attach_live_weather(feats, now)

    out = pd.concat([f[["group", "flight_number", "airline_iata", "status",
                        "dep_sched_utc", "arr_sched_utc", "dep_sched_local", "arr_sched_local"]],
                     feats], axis=1)
    out.insert(0, "prediction_time_utc", now)
    out["hours_before_departure"] = ((out["dep_sched_utc"] - now).dt.total_seconds() / 3600).round(2)

    if os.path.exists(args.model):
        proba, threshold = predict(out, args.model)
        out["pred_proba"] = proba.round(4)
        out["pred_late"] = (proba >= threshold).astype(int)
        print(f"Predicted late (threshold {threshold}): {out['pred_late'].sum()} of {len(out)} "
              f"({out['pred_late'].mean():.1%})")
    else:
        print(f"\nNOTE: {args.model} not found, so the CSV has features but NO predictions.\n"
              "Export the model from the notebook first (see the export cell), then rerun.")

    # Each test gets its own folder, e.g. live_test/TEST4DATA/ (scoring saves its results there too)
    n = next_test_number()
    test_dir = os.path.join(LIVE_DIR, f"TEST{n}DATA")
    os.makedirs(test_dir, exist_ok=True)
    path = os.path.join(test_dir, f"upcoming_test{n}_{now:%Y%m%d_%H%M}.csv")
    out.to_csv(path, index=False)
    print(f"\nSaved {len(out)} flights to {path}")
    print(f"API calls this run: {aerodatabox.calls_made} (= {aerodatabox.calls_made * aerodatabox.UNITS_PER_CALL} "
          f"of your 400 monthly units)")
    last_arr = out["arr_sched_utc"].max()
    print(f"Run score_results.py after {(last_arr + timedelta(hours=3)).tz_convert('America/New_York'):%a %b %d %I:%M %p} ET "
          "(3 h after the last scheduled arrival).")


if __name__ == "__main__":
    main()
