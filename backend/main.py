from fastapi import FastAPI, HTTPException

from peak_days import get_peak_days
from nws_forecast import get_forecast_records, lookup_zip
import re

app = FastAPI()

@app.get("/api/peak_days")
def peak_days_endpoint():
    return {"forecast": get_peak_days()}
@app.get("/api/forecast")
def forecast_endpoint(zip: str=""):

    if not re.fullmatch(r"\d{5}",zip):
        raise HTTPException(status_code=400, detail="Enter a 5 digit zipcode")
    area = lookup_zip(zip)
    if area is None:
        raise HTTPException(status_code=404, detail="Zipcode entered is not within DFW")
    lat,lon,place = area
    try:
        records = get_forecast_records(lat,lon)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Forecast unavailable: {e}")

    return{"zip": zip, "place": place, "forecast": records}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host ="127.0.0.1", port=8000, reload= True)