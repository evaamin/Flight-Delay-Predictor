from packages.predict import predict_delay_rate

prediction = predict_delay_rate(
    airport="IND",
    carrier="DL",
    month=7,
    year=2026
)

print(f"Predicted delay rate: {prediction:.2%}")
