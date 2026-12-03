"""
aerodatabox.py: small helper for the AeroDataBox flight API (via RapidAPI).
Used by predict_upcoming.py and score_results.py.

Setup (one time)
----------------
1. Sign up at https://rapidapi.com and subscribe to the free "Basic" plan of AeroDataBox.
2. Copy your RapidAPI key and either:
     - put it in a file named  aerodatabox_key.txt  in this folder (just the key), or
     - set an environment variable:  export AERODATABOX_API_KEY="your-key"
   Never paste the key into the notebook or share it.

Free plan budget: 400 units/month. One airport-board call costs 2 units,
so about 200 calls/month. Max 12 hours per call, about 1 call per second.
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

API_HOST = "aerodatabox.p.rapidapi.com"
UNITS_PER_CALL = 2          # the airport board (FIDS) endpoint is "Tier 2"
KEY_FILE = "aerodatabox_key.txt"

calls_made = 0              # counted so the scripts can report units used


def get_api_key():
    key = os.environ.get("AERODATABOX_API_KEY")
    if not key and os.path.exists(KEY_FILE):
        with open(KEY_FILE) as f:
            key = f.read().strip()
    if not key:
        raise SystemExit(
            "No AeroDataBox API key found.\n"
            f"Put your RapidAPI key in a file named {KEY_FILE} in this folder,\n"
            "or run:  export AERODATABOX_API_KEY='your-key'")
    return key


def fetch_departures(airport, from_local, to_local, key, retries=4):
    """
    All departures from `airport` (IATA code) between two LOCAL times (max 12 hours apart).
    Uses withLeg=true so each flight also includes its arrival airport and arrival times.
    Returns the list of flight dicts from the API (empty list if none).
    """
    global calls_made
    path = (f"/flights/airports/iata/{airport}/"
            f"{from_local:%Y-%m-%dT%H:%M}/{to_local:%Y-%m-%dT%H:%M}")
    params = {"withLeg": "true", "direction": "Departure", "withCancelled": "true",
              "withCodeshared": "false",     # one row per real flight (no marketing duplicates)
              "withCargo": "false", "withPrivate": "false", "withLocation": "false"}
    url = f"https://{API_HOST}{path}?{urllib.parse.urlencode(params)}"
    headers = {"X-RapidAPI-Key": key, "X-RapidAPI-Host": API_HOST}

    for attempt in range(retries):
        try:
            calls_made += 1
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read().decode("utf-8")
            time.sleep(1.1)                  # free plan: about 1 request per second
            if not body.strip():             # empty reply = no flights in this window
                return []
            return json.loads(body).get("departures") or []
        except urllib.error.HTTPError as err:
            if err.code in (401, 403):
                detail = err.read(300).decode("utf-8", "replace")   # server's reason (never contains the key)
                raise SystemExit(f"API key rejected (HTTP {err.code}).\nServer says: {detail}\n"
                                 "Check your key and that you subscribed to the AeroDataBox Basic plan on RapidAPI.")
            if err.code == 204:              # no flights in this window
                return []
            wait = 10 * (attempt + 1) if err.code == 429 else 3 * (attempt + 1)
            print(f"    {airport}: HTTP {err.code}, retrying in {wait}s...")
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError) as err:
            print(f"    {airport}: {err}, retrying...")
            time.sleep(3 * (attempt + 1))
    print(f"    {airport}: giving up after {retries} tries")
    return []


def _t(movement, which, kind):
    """Read e.g. departure.scheduledTime.utc safely (None if missing)."""
    return ((movement or {}).get(which) or {}).get(kind)


def flights_to_frame(flights, origin):
    """Turn the API's flight dicts into a tidy table, one row per flight."""
    rows = []
    for f in flights:
        dep, arr = f.get("departure") or {}, f.get("arrival") or {}
        rows.append({
            "flight_number": (f.get("number") or "").replace(" ", ""),   # e.g. "DL4814"
            "airline_iata": (f.get("airline") or {}).get("iata"),
            "airline_name": (f.get("airline") or {}).get("name"),
            "status": f.get("status"),
            "codeshare_status": f.get("codeshareStatus"),
            "is_cargo": f.get("isCargo", False),
            "origin": origin,
            "dest": (arr.get("airport") or {}).get("iata"),
            "dep_sched_utc": _t(dep, "scheduledTime", "utc"),
            "dep_sched_local": _t(dep, "scheduledTime", "local"),
            "dep_revised_utc": _t(dep, "revisedTime", "utc"),
            "dep_runway_utc": _t(dep, "runwayTime", "utc"),
            "arr_sched_utc": _t(arr, "scheduledTime", "utc"),
            "arr_sched_local": _t(arr, "scheduledTime", "local"),
            "arr_revised_utc": _t(arr, "revisedTime", "utc"),
            "arr_runway_utc": _t(arr, "runwayTime", "utc"),
            "arr_quality": ",".join(arr.get("quality") or []),   # "Live" = real observed times
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    for col in ["dep_sched_utc", "dep_revised_utc", "dep_runway_utc",
                "arr_sched_utc", "arr_revised_utc", "arr_runway_utc"]:
        df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    # Local times come like "2026-11-30 12:52-05:00": keep the wall-clock part only
    for col in ["dep_sched_local", "arr_sched_local"]:
        df[col] = pd.to_datetime(df[col].astype(str).str[:16], format="%Y-%m-%d %H:%M", errors="coerce")
    return df
