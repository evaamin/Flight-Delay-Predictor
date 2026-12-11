
import numpy as np
import pandas as pd
import joblib
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, root_mean_squared_error


# --------------------------------------------------
# 1. Load and prepare data
# --------------------------------------------------

df = pd.read_parquet("delays_by_airport_month.parquet")

# Remove observations with zero flights
df = df[df["flights"] > 0].copy()

# Calculate delay and cancellation rates
df["delay_rate"] = df["del15"] / df["flights"]
df["cancel_rate"] = df["cancelled"] / df["flights"]

# Keep observations with at least 50 flights
model_df = df[df["flights"] >= 50].copy()


# --------------------------------------------------
# 2. Define features and target
# --------------------------------------------------

features = ["airport", "carrier", "month", "year"]
target = "delay_rate"

# Train on 2021-2024 and test on 2025
train_df = model_df[model_df["year"] <= 2024].copy()
test_df = model_df[model_df["year"] == 2025].copy()

X_train = train_df[features]
y_train = train_df[target]

X_test = test_df[features]
y_test = test_df[target]

print("Training observations:", len(X_train))
print("Testing observations:", len(X_test))


# --------------------------------------------------
# 3. Build regression pipeline
# --------------------------------------------------

preprocessor = ColumnTransformer(
    transformers=[
        (
            "categorical",
            OneHotEncoder(handle_unknown="ignore"),
            ["airport", "carrier", "month"]
        )
    ],
    remainder="passthrough"
)

model = Pipeline([
    ("preprocessor", preprocessor),
    ("regression", LinearRegression())
])


# --------------------------------------------------
# 4. Ordinary linear regression
# --------------------------------------------------

model.fit(X_train, y_train)

predictions = model.predict(X_test)


# --------------------------------------------------
# 5. Weighted linear regression
# --------------------------------------------------

weighted_model = clone(model)

weighted_model.fit(
    X_train,
    y_train,
    regression__sample_weight=train_df["flights"]
)

weighted_predictions = weighted_model.predict(X_test)


# --------------------------------------------------
# 6. Baseline model
# --------------------------------------------------

baseline_rate = y_train.mean()

baseline_predictions = np.full(
    len(y_test),
    baseline_rate
)


# --------------------------------------------------
# 7. Evaluate models
# --------------------------------------------------

test_weights = test_df["flights"]

results = {
    "Baseline": baseline_predictions,
    "Ordinary regression": predictions,
    "Weighted regression": weighted_predictions
}

print("\n--- Model Comparison (2025) ---")

for name, pred in results.items():

    mae = mean_absolute_error(y_test, pred)
    rmse = root_mean_squared_error(y_test, pred)

    flight_weighted_mae = mean_absolute_error(
        y_test,
        pred,
        sample_weight=test_weights
    )

    print(f"\n{name}")
    print(f"MAE: {mae * 100:.2f} percentage points")
    print(f"RMSE: {rmse * 100:.2f} percentage points")
    print(
        f"Flight-weighted MAE: "
        f"{flight_weighted_mae * 100:.2f} percentage points"
    )


# --------------------------------------------------
# 8. Check predicted delay rates
# --------------------------------------------------

print("\n--- Prediction Ranges ---")

for name, pred in results.items():
    print(
        f"{name}: "
        f"{pred.min():.2%} to {pred.max():.2%}"
    )
# --------------------------------------------------
# 9. Train and save final prediction model
# --------------------------------------------------

# Use all available historical data through 2026
X_final = model_df[features]
y_final = model_df[target]

final_model = clone(model)

final_model.fit(
    X_final,
    y_final,
    regression__sample_weight=model_df["flights"]
)

# Save the trained model
joblib.dump(final_model, "flight_delay_model.joblib")

print("\nFinal model saved successfully!")