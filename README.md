# FlightDelayPrediction

Predict, **before a flight leaves**, whether it will arrive **15 or more minutes late**, using 2024 US domestic flight data (about 7 million flights), airport weather, and a Random Forest model. The model is also checked on real upcoming flights (a "live test").

## What is in this repo

| Path | What it is |
|---|---|
| `project.ipynb` | Main notebook: exploration (Plotly charts), leakage removal, feature engineering, weather features, model training and evaluation |
| `scripts/weatherapi.py` | Downloads airport weather (Iowa State IEM) and matches it to each flight by airport and time |
| `scripts/aerodatabox.py` | Helper for the AeroDataBox flight API (live schedules and actual arrivals) |
| `scripts/predict_upcoming.py` | Live test step 1: predict upcoming flights and save them to `live_test/` |
| `scripts/score_results.py` | Live test step 2: after the flights land, compare predictions with what happened |
| `live_test/TEST1DATA`, `live_test/TEST2DATA` | Saved predictions, scored results and reports for each live test |
| `Data/flight_data_2024_sample.csv` | Small sample of the flight data |
| `webapp/server.py` | Python (Flask) backend for the dashboard: reads the model and live-test files, runs the predict / score scripts |
| `webapp/frontend/src` | React dashboard, organized by atomic design: `components/atoms`, `molecules`, `organisms`, `templates`, then `pages/Dashboard.jsx` |

## Not included (too large or private)

- `Data/flight_data_2024.csv` (about 1.2 GB): the full 2024 BTS on-time flight data. Place it in `Data/` to run the notebook on all flights.
- `model/flight_model.joblib` (about 440 MB): the trained model used by the live-test scripts.
- `weather_cache/`: weather downloads, re-created automatically the first time the weather step runs.
- `aerodatabox_key.txt`: your own AeroDataBox (RapidAPI) key. Create a file with this name containing only the key, or set the `AERODATABOX_API_KEY` environment variable.

## How the model is evaluated

- Train/test split **by day**, so a whole day is either in training or in testing.
- Only information known before departure is used. Columns known only after the plane leaves the gate are removed (leakage).
- Reported with ROC AUC, recall, precision and F1 at several thresholds, and compared with an "always on time" baseline.

## Running the live test

```bash
python3 scripts/predict_upcoming.py --hours-ahead 12     # step 1: save predictions
python3 scripts/score_results.py                         # step 2: after the flights have landed
```

The AeroDataBox free plan has a monthly unit limit, and each run uses units, so check your balance first.

## Running the dashboard

Needs Node.js 18+ and Python 3 with Flask.

```bash
npm --prefix webapp/frontend install   # first time only
npm run dev                            # opens http://localhost:3000 (also starts the Python backend on port 5050)
```
