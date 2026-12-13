
import joblib
import pandas as pd

from pathlib import Path
from functools import lru_cache


BASE_DIR = Path(__file__).resolve().parent.parent

DATA_PATH = BASE_DIR / "delays_by_airport_month.parquet"

MODEL_PATHS = {
    "linear": BASE_DIR / "flight_delay_model.joblib",
    "random_forest": BASE_DIR / "flight_delay_rf_model.joblib"
}


# Load each trained model only once
@lru_cache(maxsize=2)
def load_model(model_type):
    return joblib.load(MODEL_PATHS[model_type])


# Load historical flight data
@lru_cache(maxsize=1)
def load_historical_data():
    return pd.read_parquet(DATA_PATH)


# Retrieve the previous year's delay rate
def get_lag_delay_rate(airport, carrier, month, year):

    df = load_historical_data()

    historical = df[
        (df["airport"] == airport)
        & (df["carrier"] == carrier)
        & (df["month"] == month)
        & (df["year"] == year - 1)
        & (df["flights"] > 0)
    ]

    if historical.empty:
        return None

    lag_delay_rate = (
        historical["del15"].sum()
        / historical["flights"].sum()
    )

    return lag_delay_rate


# Generate a prediction using the selected model
def predict_delay_rate(
    airport,
    carrier,
    month,
    year,
    model_type="linear"
):

    model = load_model(model_type)

    # Retrieve the previous year's delay rate
    lag_delay_rate = get_lag_delay_rate(
        airport,
        carrier,
        month,
        year
    )

    # Do not generate a prediction without historical data
    if lag_delay_rate is None:
        return None

    # Prepare explanatory variables
    input_data = pd.DataFrame({
        "airport": [airport],
        "carrier": [carrier],
        "month": [month],
        "year": [year],
        "lag_delay_rate": [lag_delay_rate]
    })

    # Generate prediction
    prediction = model.predict(input_data)[0]

    # Keep prediction between 0% and 100%
    prediction = max(0, min(1, prediction))

    return prediction
