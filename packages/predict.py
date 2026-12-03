
import joblib
import pandas as pd
from pathlib import Path

MODEL_PATH = Path(__file__).resolve().parent.parent / "flight_delay_model.joblib"


def predict_delay_rate(airport, carrier, month, year):
    """
    Predict the percentage of arrivals delayed
    by at least 15 minutes.
    """

    # Load the trained regression model
    model = joblib.load(MODEL_PATH)

    # Prepare one observation for prediction
    input_data = pd.DataFrame({
        "airport": [airport],
        "carrier": [carrier],
        "month": [month],
        "year": [year]
    })

    # Generate predicted delay rate
    prediction = model.predict(input_data)[0]

    # Keep the estimated rate between 0 and 1
    prediction = max(0, min(1, prediction))

    return prediction
