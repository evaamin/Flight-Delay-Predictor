from packages.predict import (
    predict_delay_rate,
    get_lag_delay_rate
)

airport = "IND"
carrier = "DL"
month = 7
year = 2026

lag = get_lag_delay_rate(
    airport, carrier, month, year
)

if lag is None:
    print("Previous-year data is unavailable.")

else:
    print(f"Previous-year delay rate: {lag:.2%}")

    linear_prediction = predict_delay_rate(
        airport, carrier, month, year,
        model_type="linear"
    )

    rf_prediction = predict_delay_rate(
        airport, carrier, month, year,
        model_type="random_forest"
    )

    print(f"Linear Regression: {linear_prediction:.2%}")
    print(f"Random Forest: {rf_prediction:.2%}")