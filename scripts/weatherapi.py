import io
import json
import os
import time
import urllib.request
import urllib.parse

import numpy as np
import pandas as pd

IEM_ASOS_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
IEM_NETWORK_URL = "https://mesonet.agron.iastate.edu/geojson/network/{network}.geojson"

# Raw fields we request from IEM (see the IEM docs for the full list)
RAW_FIELDS = ["tmpf", "sknt", "gust", "vsby", "p01i",
              "skyc1", "skyl1", "skyc2", "skyl2", "skyc3", "skyl3", "skyc4", "skyl4",
              "wxcodes"]

# The cleaned weather features added to each flight (prefixed origin_wx_ / dest_wx_)
# 1)the latest single report before the flight
SNAPSHOT_FEATURES = ["temp_f", "wind_kt", "gust_kt", "visibility_mi", "ceiling_ft",
                     "precip_in", "thunder", "snow", "rain", "fog", "freezing"]

# 2) Last 3 hours: worst conditions in the 3 hours up to that report. A storm that just
ROLLING_FEATURES = ["max_precip_3h",   
                    "max_gust_3h",   
                    "min_vis_3h",      
                    "min_ceiling_3h",   
                    "thunder_3h",       
                    "snow_3h"]   

WEATHER_FEATURES = SNAPSHOT_FEATURES + ROLLING_FEATURES

EXTRA_NETWORKS = {"TT": ["GU_ASOS", "AS_ASOS"]}

# Airports whose weather-station ID at IEM differs from the BTS airport code.
#  - Alaska, Hawaii, Puerto Rico and the territories use 4-letter ICAO codes (HNL -> PHNL)
#  - some airports were renamed or recoded and BTS still uses the old code (HHH -> HXD)
#  - PBI has no 2024 data at IEM, so the nearby Lantana station (~8 miles away) stands in
STATION_ALIASES = {
    # Hawaii
    "HNL": "PHNL", "OGG": "PHOG", "KOA": "PHKO", "LIH": "PHLI", "ITO": "PHTO",
    # Alaska
    "ANC": "PANC", "JNU": "PAJN", "FAI": "PAFA", "KTN": "PAKT", "SIT": "PASI",
    "ADQ": "PADQ", "WRG": "PAWG", "PSG": "PAPG", "YAK": "PAYA", "CDV": "PACV",
    "BET": "PABE", "SCC": "PASC", "OTZ": "PAOT", "OME": "PAOM", "BRW": "PABR",
    "AKN": "PAKN", "DLG": "PADL", "ADK": "PADK", "GST": "PAGS",
    # Puerto Rico, US Virgin Islands, Guam, American Samoa
    "SJU": "TJSJ", "BQN": "TJBQ", "PSE": "TJPS", "STT": "TIST", "STX": "TISX",
    "GUM": "PGUM", "PPG": "NSTU",
    # Recoded or renamed airports, plus the PBI stand-in
    "HHH": "HXD",   # Hilton Head
    "AZA": "IWA",   # Phoenix-Mesa Gateway (former Williams AFB)
    "FCA": "GPI",   # Kalispell / Glacier Park
    "MQT": "SAW",   # Marquette / Sawyer
    "USA": "JQF",   # Concord, NC
    "SCE": "UNV",   # State College
    "PBI": "LNA",   # West Palm Beach -> Lantana (nearest station with 2024 data)
}

# IEM lists the Virgin Islands as Atlantic/Bermuda, which has daylight saving time;
# the Virgin Islands don't.
TZ_OVERRIDES = {"STT": "America/St_Thomas", "STX": "America/St_Thomas"}


#calls weather api to download airport data
def _download(url, retries=6, timeout=300):
    """Download a URL as text, waiting and retrying if the server is busy."""
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "school-flight-delay-project"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8")
        except Exception as err:
            # HTTP 429 = "too many requests": the free server wants us to slow down
            too_many = getattr(err, "code", None) == 429
            wait = (30 if too_many else 5) * (attempt + 1)
            print(f"    download failed ({err}); retrying in {wait}s...")
            time.sleep(wait)
    raise RuntimeError(f"Could not download: {url}")


def get_station_timezones(airport_states, cache_dir="weather_cache"):
    """
    airport_states: dict like {'JFK': 'NY', 'LAX': 'CA', ...}
    Returns a dict like {'JFK': 'America/New_York', ...}. Airports that IEM
    doesn't know are left out, so they just get missing weather.
    """
    os.makedirs(cache_dir, exist_ok=True)
    cache_file = os.path.join(cache_dir, "station_timezones_v2.json")
    if os.path.exists(cache_file):
        with open(cache_file) as f:
            tz = json.load(f)                 # airports with no station are stored as null
        if all(a in tz for a in airport_states):
            return {a: z for a, z in tz.items() if z}

    # Download each state's station list once
    states = sorted(set(airport_states.values()))
    network_tz = {}
    for st in states:
        for network in EXTRA_NETWORKS.get(st, [f"{st}_ASOS"]):
            try:
                geo = json.loads(_download(IEM_NETWORK_URL.format(network=network), retries=2))
            except RuntimeError:
                continue
            for feat in geo.get("features", []):
                p = feat["properties"]
                network_tz[p["sid"]] = p.get("tzname")

    tz = {}
    for a in airport_states:
        station = STATION_ALIASES.get(a, a)
        tz[a] = TZ_OVERRIDES.get(a) or network_tz.get(station)
    missing = sorted(a for a, z in tz.items() if not z)
    if missing:
        print(f"No IEM station found for {len(missing)} airports (they get missing weather): {missing}")
    with open(cache_file, "w") as f:
        json.dump(tz, f, indent=1)            # save the misses too, so we don't look them up again
    return {a: z for a, z in tz.items() if z}




def download_station_weather(airport, start, end, cache_dir="weather_cache"):
    """Raw IEM readings for one airport between two dates (times in UTC).
    The cache file is named by the BTS airport code; the request uses IEM's station ID."""
    os.makedirs(cache_dir, exist_ok=True)
    cache_file = os.path.join(cache_dir, f"{airport}_{start:%Y%m%d}_{end:%Y%m%d}.csv")
    if os.path.exists(cache_file):
        return pd.read_csv(cache_file, low_memory=False)

    station = STATION_ALIASES.get(airport, airport)
    params = [("station", station)] + [("data", f) for f in RAW_FIELDS] + [
        ("year1", start.year), ("month1", start.month), ("day1", start.day),
        ("year2", end.year), ("month2", end.month), ("day2", end.day),
        ("tz", "Etc/UTC"), ("format", "onlycomma"), ("latlon", "no"), ("elev", "no"),
        ("missing", "empty"), ("trace", "0.0001"), ("direct", "no"),
        ("report_type", 3), ("report_type", 4),   # 3 = routine hourly, 4 = specials
    ]
    text = _download(IEM_ASOS_URL + "?" + urllib.parse.urlencode(params))
    if not text.startswith("station"):
        raise RuntimeError(f"Unexpected reply for {station}: {text[:200]}")
    with open(cache_file, "w") as f:
        f.write(text)
    time.sleep(3)   # be polite to the free IEM server (it rate-limits fast clients)
    return pd.read_csv(io.StringIO(text), low_memory=False)


#cleaning the weather data we got
def clean_weather(raw):
    """Turn raw ASOS columns into the features listed in WEATHER_FEATURES."""
    w = pd.DataFrame({"station": raw["station"]})
    w["obs_time_utc"] = pd.to_datetime(raw["valid"])    # IEM times are already UTC (tz=Etc/UTC)
    num = lambda col: pd.to_numeric(raw[col], errors="coerce")

    w["temp_f"] = num("tmpf")
    w["wind_kt"] = num("sknt")
    w["gust_kt"] = num("gust").fillna(w["wind_kt"])     # no gust reported = just the wind
    w["visibility_mi"] = num("vsby")
    w["precip_in"] = num("p01i").fillna(0)              # precipitation in the last hour

    # Cloud ceiling = height of the lowest BROKEN/OVERCAST layer (or obscured sky).
    # Low ceilings force slower instrument approaches, so they cause delays.
    ceiling = pd.Series(np.nan, index=raw.index)
    for i in range(1, 5):
        is_ceiling = raw[f"skyc{i}"].isin(["BKN", "OVC", "VV"])
        height = num(f"skyl{i}").where(is_ceiling)
        ceiling = ceiling.fillna(height)                # layers are listed lowest first
    w["ceiling_ft"] = ceiling.fillna(20000)             # no ceiling = clear / high clouds

    # Weather codes from the METAR, e.g. "-RA BR", "+TSRA", "FZRA", "SN"
    codes = raw["wxcodes"].fillna("").astype(str)
    w["thunder"] = codes.str.contains("TS").astype(np.int8)
    w["snow"] = codes.str.contains("SN|SG|PL").astype(np.int8)
    w["rain"] = codes.str.contains("RA|DZ").astype(np.int8)
    w["fog"] = codes.str.contains("FG").astype(np.int8)
    w["freezing"] = codes.str.contains("FZ").astype(np.int8)

    w = w.dropna(subset=["obs_time_utc"])

    # "Last 3 hours" features. Each raw file is one station, so we can roll over time
    # directly. The window is (report time - 3h, report time], so it only looks back.
    w = w.sort_values("obs_time_utc")
    roll = w.rolling("3h", on="obs_time_utc")
    w["max_precip_3h"] = roll["precip_in"].max()   # max, not sum: special reports overlap hourly ones
    w["max_gust_3h"] = roll["gust_kt"].max()
    w["min_vis_3h"] = roll["visibility_mi"].min()
    w["min_ceiling_3h"] = roll["ceiling_ft"].min()
    w["thunder_3h"] = roll["thunder"].max()
    w["snow_3h"] = roll["snow"].max()

    w[WEATHER_FEATURES] = w[WEATHER_FEATURES].astype(np.float32)
    return w



def load_all_weather(airports, start, end, cache_dir="weather_cache"):
    """Download (or read from cache) and clean weather for every airport."""
    frames = []
    for i, station in enumerate(sorted(airports), 1):
        cached = os.path.exists(os.path.join(cache_dir, f"{station}_{start:%Y%m%d}_{end:%Y%m%d}.csv"))
        print(f"[{i}/{len(airports)}] {station} {'(cache)' if cached else 'downloading...'}", flush=True)
        try:
            raw = download_station_weather(station, start, end, cache_dir)
        except RuntimeError as err:
            print(f"    skipped {station}: {err}")
            continue
        if len(raw):
            w = clean_weather(raw)
            w["station"] = station      # label with the BTS airport code (e.g. PHNL -> HNL)
            frames.append(w)
    return pd.concat(frames, ignore_index=True)


def _hhmm_to_timedelta(hhmm):
    """1508 -> 15h08m. 2400 means midnight at the end of the day."""
    hhmm = pd.to_numeric(hhmm, errors="coerce").fillna(0).astype(int)
    return pd.to_timedelta(hhmm // 100, unit="h") + pd.to_timedelta(hhmm % 100, unit="m")


def _local_to_utc(local_times, airports, station_tz):
    """Convert naive local times to UTC, one airport (time zone) at a time."""
    out = pd.Series(pd.NaT, index=local_times.index, dtype="datetime64[ns, UTC]")
    for airport, idx in local_times.groupby(airports).groups.items():
        tz = station_tz.get(airport)
        if tz is None:
            continue
        out.loc[idx] = (local_times.loc[idx]
                        .dt.tz_localize(tz, ambiguous="NaT", nonexistent="shift_forward")
                        .dt.tz_convert("UTC"))
    return out


def add_weather(df, dest_time="departure", max_gap_hours=3, cache_dir="weather_cache"):
    """
    Add origin and destination airport weather to every flight.

    df            : flights with fl_date, origin, dest, origin_city_name,
                    dest_city_name, crs_dep_time, crs_arr_time
    dest_time     : 'departure' (no leakage, default) or 'arrival' (see top of file)
    max_gap_hours : ignore a weather report older than this (station offline, etc.)

    Returns a copy of df with new columns origin_wx_<feature> and
    dest_wx_<feature> for every feature in WEATHER_FEATURES. Flights at airports
    with no station, or with no recent report, get NaN. scikit-learn's
    RandomForest and HistGradientBoosting handle NaN on their own.
    """
    if dest_time not in ("departure", "arrival"):
        raise ValueError("dest_time must be 'departure' or 'arrival'")
    df = df.copy()
    fl_date = pd.to_datetime(df["fl_date"])

    # Which state is each airport in? (needed to find its IEM station list)
    airport_states = {}
    for code_col, city_col in [("origin", "origin_city_name"), ("dest", "dest_city_name")]:
        pairs = df[[code_col, city_col]].drop_duplicates(code_col)
        airport_states.update(zip(pairs[code_col], pairs[city_col].str.split(", ").str[-1]))

    station_tz = get_station_timezones(airport_states, cache_dir)

    # Always download whole calendar years (+ a day or two either side), so the cache is
    # reused whether you pass 1 flight or all 7 million.
    start = pd.Timestamp(year=fl_date.min().year, month=1, day=1) - pd.Timedelta(days=1)
    end = pd.Timestamp(year=fl_date.max().year, month=12, day=31) + pd.Timedelta(days=2)
    weather = load_all_weather(station_tz.keys(), start, end, cache_dir)
    weather = weather.sort_values("obs_time_utc")

    # Scheduled departure and arrival, local clock -> UTC
    dep_local = fl_date + _hhmm_to_timedelta(df["crs_dep_time"])
    arr_local = fl_date + _hhmm_to_timedelta(df["crs_arr_time"])
    # Arrival clock earlier than departure clock means the flight lands the next day
    arr_local = arr_local.where(df["crs_arr_time"] >= df["crs_dep_time"],
                                arr_local + pd.Timedelta(days=1))
    dep_utc = _local_to_utc(dep_local, df["origin"], station_tz)
    arr_utc = _local_to_utc(arr_local, df["dest"], station_tz)
    dest_lookup_time = dep_utc if dest_time == "departure" else arr_utc

    def attach(airport_col, when, prefix):
        """Latest weather report at `airport_col`, at or before `when`."""
        # .dt.tz_localize(None) keeps the UTC clock time but drops the label, to match `weather`
        left = pd.DataFrame({"row": np.arange(len(df)), "station": df[airport_col].values,
                             "t": when.dt.tz_localize(None).values}).dropna(subset=["t"]).sort_values("t")
        right = weather.rename(columns={"obs_time_utc": "t"})
        merged = pd.merge_asof(left, right, on="t", by="station", direction="backward",
                               tolerance=pd.Timedelta(hours=max_gap_hours))
        merged = merged.set_index("row").reindex(np.arange(len(df)))
        for feat in WEATHER_FEATURES:
            df[f"{prefix}_{feat}"] = merged[feat].values

    print("Matching weather to flights (origin)...", flush=True)
    attach("origin", dep_utc, "origin_wx")
    print(f"Matching weather to flights (destination at {dest_time} time)...", flush=True)
    attach("dest", dest_lookup_time, "dest_wx")

    found = df["origin_wx_temp_f"].notna().mean()
    print(f"Done. Origin weather found for {found:.1%} of flights.")
    return df


# ---------------------------------------------------------------------------
# LIVE mode (used by predict_upcoming.py): latest weather for upcoming flights
# ---------------------------------------------------------------------------
def load_recent_weather(airports, airport_states, hours_back=30, cache_dir="weather_cache"):
    """
    Download the most recent reports for many airports at once (NOT cached,
    because live weather changes). IEM accepts many stations in one request,
    so we ask for 40 at a time.
    """
    station_tz = get_station_timezones(airport_states, cache_dir)
    airports = sorted(a for a in set(airports) if a in station_tz)
    to_airport = {STATION_ALIASES.get(a, a): a for a in airports}   # PHNL -> HNL
    now = pd.Timestamp.now(tz="UTC")
    start = (now - pd.Timedelta(hours=hours_back)).date()
    end = (now + pd.Timedelta(days=1)).date()

    frames = []
    for i in range(0, len(airports), 40):
        chunk = [STATION_ALIASES.get(a, a) for a in airports[i:i + 40]]
        params = [("station", s) for s in chunk] + [("data", f) for f in RAW_FIELDS] + [
            ("year1", start.year), ("month1", start.month), ("day1", start.day),
            ("year2", end.year), ("month2", end.month), ("day2", end.day),
            ("tz", "Etc/UTC"), ("format", "onlycomma"), ("latlon", "no"), ("elev", "no"),
            ("missing", "empty"), ("trace", "0.0001"), ("direct", "no"),
            ("report_type", 3), ("report_type", 4)]
        text = _download(IEM_ASOS_URL + "?" + urllib.parse.urlencode(params))
        raw = pd.read_csv(io.StringIO(text), low_memory=False)
        for station, raw_one in raw.groupby("station"):
            w = clean_weather(raw_one.reset_index(drop=True))   # rolling 3h needs one station
            w["station"] = to_airport.get(station, station)
            frames.append(w)
        time.sleep(3)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["station", "obs_time_utc"])


def attach_live_weather(df, as_of_utc, max_gap_hours=3, cache_dir="weather_cache"):
    """
    Add origin_wx_* and dest_wx_* using the latest report at or before `as_of_utc`
    (the moment we make the prediction) at each flight's origin and destination.
    df needs: origin, dest, origin_city_name, dest_city_name.
    """
    df = df.copy()
    airport_states = {}
    for code_col, city_col in [("origin", "origin_city_name"), ("dest", "dest_city_name")]:
        pairs = df[[code_col, city_col]].dropna().drop_duplicates(code_col)
        airport_states.update(zip(pairs[code_col], pairs[city_col].str.split(", ").str[-1]))

    weather = load_recent_weather(set(df["origin"]) | set(df["dest"]), airport_states,
                                  cache_dir=cache_dir)
    as_of = pd.Timestamp(as_of_utc).tz_convert("UTC").tz_localize(None)
    recent = weather[(weather["obs_time_utc"] <= as_of) &
                     (weather["obs_time_utc"] > as_of - pd.Timedelta(hours=max_gap_hours))]
    latest = recent.sort_values("obs_time_utc").groupby("station").last()   # newest report per airport

    for col, prefix in [("origin", "origin_wx"), ("dest", "dest_wx")]:
        for feat in WEATHER_FEATURES:
            df[f"{prefix}_{feat}"] = df[col].map(latest[feat]).astype(np.float32)
    found = df["origin_wx_temp_f"].notna().mean()
    print(f"Live weather found for {found:.1%} of origins, "
          f"{df['dest_wx_temp_f'].notna().mean():.1%} of destinations.")
    return df


if __name__ == "__main__":
    sample = pd.read_csv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Data", "flight_data_2024_sample.csv"))
    few = sample[sample["origin"].isin(["JFK", "ORD"]) & sample["dest"].isin(["LAX", "ATL", "DEN", "LGA", "BOS"])]
    out = add_weather(few)
    cols = ["fl_date", "origin", "dest", "crs_dep_time"] + [c for c in out.columns if "_wx_" in c][:6]
    print(out[cols].head(10).to_string())
