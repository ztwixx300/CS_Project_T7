import re, requests, numpy as np, pandas as pd, xgboost as xgb
from features import make_features
from functools import lru_cache
from pathlib import Path
import os
from dotenv import  load_dotenv

BASE = Path(__file__).parent
_ZIPS = pd.read_csv(Path(__file__).parent / "dfw_zips.csv", dtype={"postal_code": str}).set_index("postal_code")
HEADERS = {"User-Agent": "(air-pollution-analyzer, you@example.com)"}
TZ = "America/Chicago"
AQI_index =[
    (50, "Good", "#00E400"),
    (100, "Moderate", "#FFFF00"),
    (150, "Unhealthy for Sensitive Groups", "#FF7E00"),
    (200, "Unhealthy", "#FF0000"),
    (300, "Very Unhealthy", "#8F3F97"),
    (float("inf"), "Hazardous", "#7E0023")
]

load_dotenv(BASE /".env")

def airnow_key():
    key=os.environ.get("AIRNOW_API_KEY")
    if not key:
        raise RuntimeError ("AIRNOW_API_KEY is not set. Add it to backend/.env "
        "if no .env create new and add AIRNOW_API_KEY=<YourAPIKey> into the file")
    return key


def lookup_zip(zip_code:str):
    if zip_code not in _ZIPS.index:
        return None
    r = _ZIPS.loc[zip_code]
    return float(r["latitude"]), float(r["longitude"]), r["place_name"]

def aqi_category(v):
    for cap, name, color in AQI_index:
        if v<= cap:
            return name, color
        
def _hours(dur):                       
    d, h = (int(x) if x else 0 for x in
            re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?", dur).groups())
    return d * 24 + h

def _layer(layer, spread=True):
    """Gridpoint layer -> hourly Series in local time.
    spread=False puts the value at the interval start (use for precip totals)."""
    rows = []
    for item in layer["values"]:
        start, dur = item["validTime"].split("/")
        t0 = pd.Timestamp(start)
        n = _hours(dur) if spread else 1
        rows += [(t0 + pd.Timedelta(hours=k), item["value"]) for k in range(n)]
    s = pd.DataFrame(rows, columns=["t", "v"]).set_index("t")["v"].sort_index()
    return s.tz_convert(TZ)

def _aggregate(t, rh, ws, wd):
    vec_mean = lambda x: np.degrees(np.arctan2(
        np.sin(np.radians(x)).mean(), np.cos(np.radians(x)).mean())) % 360
    return pd.DataFrame({
        "HighºF": t.resample("D").max() * 9/5 + 32,
        "LowºF": t.resample("D").min() * 9/5 + 32,
        "humidity": rh.resample("D").mean(),
        "wind_speed": ws.resample("D").mean() / 3.6,   # km/h -> m/s, check your training units
        "wind_dir": wd.resample("D").apply(vec_mean),
    })

def get_nws_daily(lat=32.8998, lon=-97.0403):          # DFW Airport
    pts = requests.get(f"https://api.weather.gov/points/{lat},{lon}",
                       headers=HEADERS, timeout=20).json()
    grid = requests.get(pts["properties"]["forecastGridData"],
                        headers=HEADERS, timeout=20).json()["properties"]

    t   = _layer(grid["temperature"])                  # °C
    rh  = _layer(grid["relativeHumidity"])             # %
    ws  = _layer(grid["windSpeed"])                    # km/h
    wd  = _layer(grid["windDirection"])                # degrees
    qpf = _layer(grid["quantitativePrecipitation"], spread=False)  # mm

   
    d = _aggregate(t, rh, ws, wd)
    d["Precip.inch"] = qpf.resample("D").sum() / 25.4
    d.index = d.index.tz_localize(None)
    return d.rename_axis("Date").reset_index()

def forecast_7day(history, nws, model, feature_cols):
    """history: last ~14 days with Date, PM25, and the same weather columns
    as training (incl. wind_dir). nws: output of get_nws_daily()."""
    fut = nws[nws['Date'] > history['Date'].max()].head(7)
    df = pd.concat([history, fut.assign(PM25=np.nan)], ignore_index=True)
    n_hist = len(history)

    for i in range(n_hist, len(df)):
        feats = make_features(df)
        pred = model.predict(xgb.DMatrix(feats.loc[[i], feature_cols]))[0]
        df.loc[i, 'PM25'] = pred
                  # becomes PM25_lag1 for the next day
    out = df.iloc[n_hist:][['Date', 'PM25']].copy()
    out['AQI'] = out['PM25'].round().clip(lower=0).astype(int)
    cats = out['AQI'].apply(aqi_category)
    out['Category'] = cats.str[0]
    out['Color'] = cats.str[1]
    return out

def get_nws_history(days=8, station="KDFW"):
    end = pd.Timestamp.now(tz="UTC")
    start = end - pd.Timedelta(days=days)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    r = requests.get(f"https://api.weather.gov/stations/{station}/observations",
                     params={"start": start.strftime(fmt), "end": end.strftime(fmt),
                             "limit": 500},
                     headers=HEADERS, timeout=20)
    r.raise_for_status()

    rows = []
    for f in r.json()["features"]:
        p = f["properties"]
        rows.append({"t": pd.Timestamp(p["timestamp"]),
                     "temp": p["temperature"]["value"],
                     "rh": p["relativeHumidity"]["value"],
                     "ws": p["windSpeed"]["value"],
                     "wd": p["windDirection"]["value"]})
    o = pd.DataFrame(rows).set_index("t").sort_index()
    o = o.apply(pd.to_numeric, errors="coerce")
    o.index = o.index.tz_convert(TZ)

    d = _aggregate(o["temp"], o["rh"], o["ws"], o["wd"])
    d["Precip.inch"] = 0.0          # only affects is_raining on history rows, not the forecast
    d.index = d.index.tz_localize(None)
    today = pd.Timestamp.now(tz=TZ).tz_localize(None).normalize()
    d = d[d.index < today]          # drop today, it's partial
    return d.rename_axis("Date").reset_index()

feature_cols = [
   'day_of_week',
    'sin_day',
    'cos_day',
    'PM25_lag1',
    'PM25_lag2',
    'pm25_roll_mean_3d',
    'pm25_roll_mean_7d',
    'pm25_roll_std_7d',
    'pm25_trend',
    'HighºF', 
    'LowºF', 
    'Precip.inch', 
    'is_raining',
    'high_lag1',
    'low_lag1',
    'wind_speed',
    'humidity',
    'wind_sin',
    'wind_cos',
    'wind_speed_lag1',
    'humidity_lag1',
]

@lru_cache(maxsize=1)
def _load_model():
    m = xgb.Booster()
    m.load_model(str(BASE / "pm25_xgb.json"))
    return m

def get_forecast_records(lat=32.8998, lon=-97.0403):
    nws = get_nws_daily(lat,lon)
    history = pd.read_csv(BASE / "history_sample.csv", parse_dates=["Date"])
    # TEST ONLY: remove when the real history exists
    history["Date"] = pd.date_range(
        end=pd.Timestamp.today().normalize() - pd.Timedelta(days=1),
        periods=len(history))
    out = forecast_7day(history, nws, _load_model(), feature_cols)
    return [
        {"date": r.Date.strftime("%Y-%m-%d"),
         "pm25": round(float(r.PM25), 1),
         "aqi": int(r.AQI),
         "category": r.Category,
         "color": r.Color}
        for r in out.itertuples()
    ]

if __name__ == "__main__":
    model =xgb.Booster()
    model.load_model("pm25_xgb.json")
    nws = get_nws_daily()
    history = pd.read_csv("history_sample.csv", parse_dates=["Date"])
# TEST ONLY: move the dates to end yesterday so they connect to the NWS days
    history["Date"] = pd.date_range(
        end=pd.Timestamp.today().normalize() - pd.Timedelta(days=1), periods=len(history))
    print(forecast_7day(history,nws,model,feature_cols))
    