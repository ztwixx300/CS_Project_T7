import io
import time
import numpy as np
import pandas as pd
import requests

INV_URL = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-inventory.txt"
API = "https://www.ncei.noaa.gov/access/services/data/v1"
N, W, S, E = 33.5, -98.0, 32.2, -96.3          # rough DFW metroplex box
TYPES = ["AWND", "WSF2", "WDF2", "RHAV", "RHMN", "RHMX"]

# ---- Step 1: find stations in the box that report these elements ----
txt = requests.get(INV_URL, timeout=120).text
inv = pd.read_fwf(
    io.StringIO(txt),
    colspecs=[(0, 11), (12, 20), (21, 30), (31, 35), (36, 40), (41, 45)],
    names=["station", "lat", "lon", "element", "first", "last"],
)
box = inv[inv.lat.between(S, N) & inv.lon.between(W, E) & inv.element.isin(TYPES)]
box = box[(box["first"] <= 2016) & (box["last"] >= 2024)]   # decent coverage of 2015-2025

print("Stations per element:")
print(box.groupby("element")["station"].nunique())
stations = sorted(box["station"].unique())
print("Total stations:", len(stations))
if not stations:
    raise SystemExit("No stations found. Loosen the year filter or the box.")

# ---- Step 2: pull data, a few stations at a time, one year at a time ----
frames = []
for year in range(2015, 2026):
    for i in range(0, len(stations), 15):
        chunk = stations[i:i + 15]
        params = {
            "dataset": "daily-summaries",
            "stations": ",".join(chunk),
            "dataTypes": ",".join(TYPES),
            "startDate": f"{year}-01-01",
            "endDate": f"{year}-12-31",
            "units": "metric",
            "format": "json",
        }
        r = requests.get(API, params=params, timeout=180)
        if not r.ok:
            print("ERROR", year, r.status_code, r.text[:300])
            continue
        data = r.json()
        if data:
            frames.append(pd.DataFrame(data))
        time.sleep(1)
    print(year, "done")

df = pd.concat(frames, ignore_index=True)
df["DATE"] = pd.to_datetime(df["DATE"])
for c in TYPES:
    if c not in df.columns:
        df[c] = np.nan
    df[c] = pd.to_numeric(df[c], errors="coerce")

print("\nNon-null values per variable:")
print(df[TYPES].notna().sum())
df.to_csv("dfw_noaa_daily_raw.csv", index=False)

# ---- Metro-wide daily values ----
rad = np.deg2rad(df["WDF2"])
df["u"] = -df["WSF2"] * np.sin(rad)
df["v"] = -df["WSF2"] * np.cos(rad)
df["humidity"] = df["RHAV"].fillna((df["RHMN"] + df["RHMX"]) / 2)

metro = (df.groupby("DATE")
           .agg(wind_speed=("AWND", "mean"), u=("u", "mean"),
                v=("v", "mean"), humidity=("humidity", "mean"))
           .reset_index())
metro["wind_dir"] = np.rad2deg(np.arctan2(-metro["u"], -metro["v"])) % 360
metro.to_csv("dfw_metro_wind_humidity_2015_2025.csv", index=False)
print(metro.describe())