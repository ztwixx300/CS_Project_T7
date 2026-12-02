import numpy as np

def make_features(df):
    df = df.copy()
    doy = df['Date'].dt.dayofyear
    df['day_of_week'] = df['Date'].dt.day_of_week
    df['sin_day'] = np.sin(2 * np.pi * doy / 365.25)
    df['cos_day'] = np.cos(2 * np.pi * doy / 365.25)
    df['is_raining'] = (df['Precip.inch'] > 0).astype(int)
    df['wind_sin'] = np.sin(np.radians(df['wind_dir']))
    df['wind_cos'] = np.cos(np.radians(df['wind_dir']))

    df['PM25_lag1'] = df['PM25'].shift(1)
    df['PM25_lag2'] = df['PM25'].shift(2)
    df['pm25_roll_mean_3d'] = df['PM25_lag1'].rolling(3).mean()
    df['pm25_roll_mean_7d'] = df['PM25_lag1'].rolling(7).mean()
    df['pm25_roll_std_7d'] = df['PM25_lag1'].rolling(7).std()
    df['pm25_trend'] = df['PM25_lag1'] - df['PM25_lag2']

    df['high_lag1'] = df['HighºF'].shift(1)
    df['low_lag1'] = df['LowºF'].shift(1)
    df['wind_speed_lag1'] = df['wind_speed'].shift(1)
    df['humidity_lag1'] = df['humidity'].shift(1)
    return df
