"""7-day PM2.5 forecast using last year's same-date data as stand-in inputs.

Reads DFWForecastHistory.csv and pm25_xgb.json from the same folder as this script.
Run:    python forecast.py
Import: from forecast import get_forecast
"""
from pathlib import Path
import numpy as np
import pandas as pd
import xgboost as xgb
from functools import lru_cache

HERE = Path(__file__).resolve().parent
_ZIPS = pd.read_csv(Path(__file__).parent / "dfw_zips.csv", dtype={"postal_code": str}).set_index("postal_code")
CSV_PATH = HERE / "DFWForecastHistory.csv"
MODEL_PATH = HERE / "xgb_results.json"
AQI_DAILY_PATH = HERE / "data" / "aqidaily2025.csv"


def load_actual_aqi():
    if not AQI_DAILY_PATH.exists():
        return pd.Series(dtype=float)
    fi = pd.read_csv(AQI_DAILY_PATH, na_values=".")
    fi.index = pd.to_datetime(fi["Date"], format ="mixed")
    return pd.to_numeric(fi["Overall AQI Value"], errors="coerce")

HISTORY_START = "2025-09-01"  # the CSV's DATE column is broken, so dates are rebuilt from here
DAYS = 7
OTHER_POLLUTANTS =["Ozone", "NO2", "CO", "PM10"]

# EPA AQI categories: (upper bound, name, color)
AQI_index = [
    (50, "Good", "#00E400"),
    (100, "Moderate", "#FFFF00"),
    (150, "Unhealthy for Sensitive Groups", "#FF7E00"),
    (200, "Unhealthy", "#FF0000"),
    (300, "Very Unhealthy", "#8F3F97"),
    (float("inf"), "Hazardous", "#7E0023"),
]


def lookup_zip(zip_code: str):
    if zip_code not in _ZIPS.index:
        return None
    r = _ZIPS.loc[zip_code]
    return float(r["latitude"]), float(r["longitude"]), r["place_name"]


def aqi_category(v):
    for cap, name, color in AQI_index:
        if v <= cap:
            return name, color


def loadHistorical():
    d = pd.read_csv(CSV_PATH, na_values=".")
    d.index = pd.date_range(HISTORY_START, periods=len(d))
    return pd.DataFrame({
        "PM25": d["PM25"],
        "HighºF": d["TMAX_avg"],
        "LowºF": d["TMIN_avg"],
        "Precip.inch": d["PRCP_avg"],
        "wind_speed": d["wind_speed_avg"],
        "humidity": d["humidity_avg"],
        "wind_dir": d["wind_dir_avg"],
        "pressure":d["pressure_avg"],
        **{p: pd.to_numeric(d[p], errors="coerce") for p in OTHER_POLLUTANTS if p in d.columns},
    })


def feature_cols(pm25_hist, w, target_day, historical_day, feature_names):
    r = w.loc[historical_day]
    p = w.loc[historical_day - pd.Timedelta(days=1)]
    last7 = pm25_hist.iloc[-7:]
    x = {
        "day_of_week": target_day.dayofweek,
        "sin_day": np.sin(2 * np.pi * target_day.dayofyear / 365.25),
        "cos_day": np.cos(2 * np.pi * target_day.dayofyear / 365.25),
        "PM25_lag1": last7.iloc[-1],
        "PM25_lag2": last7.iloc[-2],
        "pm25_roll_mean_3d": last7.iloc[-3:].mean(),
        "pm25_roll_mean_7d": last7.mean(),
        "pm25_roll_std_7d": last7.std(),
        "pm25_trend": last7.iloc[-1] - last7.iloc[-2],
        "HighºF": r["HighºF"],
        "LowºF": r["LowºF"],
        "Precip.inch": r["Precip.inch"],
        "is_raining": int(r["Precip.inch"] > .118),
        "high_lag1": p["HighºF"],
        "low_lag1": p["LowºF"],
        "wind_speed": r["wind_speed"],
        "humidity": r["humidity"],
        "wind_sin": np.sin(np.radians(r["wind_dir"])),
        "wind_cos": np.cos(np.radians(r["wind_dir"])),
        "wind_speed_lag1": p["wind_speed"],
        "humidity_lag1": p["humidity"],
        "pressure":r["pressure"],
        "pressure_lag1":p["pressure"],
        "pressure_change":r["pressure"]-p["pressure"],

    }
    return pd.DataFrame([x])[feature_names]


@lru_cache(maxsize=1)
def loadBooster():
    booster = xgb.Booster()
    booster.load_model(str(MODEL_PATH))
    return booster

def checkHistory(d, start):
    firstDay = start - pd.DateOffset(years=1)
    whereFrom = firstDay - pd.Timedelta(days=7)
    whereTo = firstDay + pd.Timedelta(days=DAYS-1)
    if whereFrom < d.index[0] or whereTo > d.index[-1]:
        raise ValueError(
            f"Missing the data from {whereFrom.date()}  to {whereTo.date()}"
        )
    return firstDay

def predictPM25(weather, booster, targets, analogs):
    # Recursive forecast: based on each day prediction being fed to next
    historical = weather["PM25"].loc[: analogs[0] - pd.Timedelta(days=1)].copy()
    for target, analog in zip(targets, analogs):
        X = feature_cols(historical, weather,target,analog,booster.feature_names)
        historical.loc[analog] = float(booster.inplace_predict(X)[0])
    return historical.loc[analogs].rename("PM2.5")

def clean(v, ndigits=None):
    if pd.isna(v):
        return None
    return round(float(v), ndigits)

def getForecast(start=None):
    start = pd.Timestamp(start if start is not None else "today").normalize()
    weather = loadHistorical()
    first_analog = checkHistory(weather, start)

    targets = pd.date_range(start, periods=DAYS)
    analogs = pd.date_range(first_analog, periods=DAYS)

    # predict the pm25 one day at a time
    pm25 = predictPM25(weather, loadBooster(),targets, analogs)

    rest = (weather.reindex(columns=OTHER_POLLUTANTS)
            .rolling(7, center=True, min_periods=1).mean()
            .reindex(analogs))
    subs = pd.concat([pm25, rest],axis=1)

    mainPollutant = subs.idxmax(axis=1)
    aqi = subs.max(axis=1).round().astype(int)

    lastYearPM25 = weather["PM25"].reindex(analogs)
    lastYearAQI = load_actual_aqi().reindex(analogs)
    output =[]
    for target, analog in zip(targets, analogs):
        category, color = aqi_category(int(aqi[analog]))
        output.append({ "date": target.strftime("%Y-%m-%d"),
                       "aqi": int(aqi[analog]),
                       "category": category,
                       "color": color,
                       "main_pollutant": mainPollutant[analog],
                       "pm25": round (pm25[analog],1),
                       **{p.lower():clean(subs.at[analog,p]) for p in OTHER_POLLUTANTS},
                       "lastYearActual": clean(lastYearPM25[analog],1),
                       "lastYearAQI": clean(lastYearAQI[analog]),

        })
    return output

if __name__ == "__main__":
    for row in getForecast():
        print(f"{row['date']}  AQI {row['aqi']:>3}  {row['category']:<9} (last year: {row['lastYearActual']})")