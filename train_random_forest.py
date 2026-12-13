
import numpy as np
import pandas as pd
import joblib

from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error


# --------------------------------------------------
# 1. Load and prepare data
# --------------------------------------------------

df = pd.read_parquet("delays_by_airport_month.parquet")

# Remove observations with zero flights
df = df[df["flights"] > 0].copy()

# Calculate delay rate
df["delay_rate"] = df["del15"] / df["flights"]


# --------------------------------------------------
# 2. Create previous-year delay-rate feature
# --------------------------------------------------

# Sort observations chronologically within each
# airport/carrier/month combination
df = df.sort_values(
    ["airport", "carrier", "month", "year"]
)

# Previous observation for the same airport/carrier/month
df["lag_delay_rate"] = (
    df.groupby(
        ["airport", "carrier", "month"]
    )["delay_rate"]
    .shift(1)
)

# Identify the year of the previous observation
df["lag_year"] = (
    df.groupby(
        ["airport", "carrier", "month"]
    )["year"]
    .shift(1)
)

# Ensure the previous observation is exactly one year earlier
df.loc[
    df["year"] - df["lag_year"] != 1,
    "lag_delay_rate"
] = np.nan

# Keep observations with at least 50 flights
model_df = df[df["flights"] >= 50].copy()

# Remove observations without a valid lag
model_df = model_df.dropna(
    subset=["lag_delay_rate"]
).copy()


# --------------------------------------------------
# 3. Define features and target
# --------------------------------------------------

features = [
    "airport",
    "carrier",
    "month",
    "year",
    "lag_delay_rate"
]

target = "delay_rate"

# Train on 2021-2024 and test on 2025
train_df = model_df[
    model_df["year"] <= 2024
].copy()

test_df = model_df[
    model_df["year"] == 2025
].copy()

X_train = train_df[features]
y_train = train_df[target]

X_test = test_df[features]
y_test = test_df[target]

print("Training observations:", len(X_train))
print("Testing observations:", len(X_test))


# --------------------------------------------------
# 4. Prepare categorical variables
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


# --------------------------------------------------
# 5. Build Random Forest model
# --------------------------------------------------

model = Pipeline([
    ("preprocessor", preprocessor),
    ("regression", RandomForestRegressor(
        n_estimators=100,
        max_depth=20,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1
    ))
])


# --------------------------------------------------
# 6. Train flight-weighted Random Forest
# --------------------------------------------------

print("\nTraining Random Forest...")

model.fit(
    X_train,
    y_train,
    regression__sample_weight=train_df["flights"]
)

print("Training completed!")


# --------------------------------------------------
# 7. Generate predictions
# --------------------------------------------------

predictions = model.predict(X_test)


# --------------------------------------------------
# 8. Evaluate model
# --------------------------------------------------

mae = mean_absolute_error(
    y_test,
    predictions
)

rmse = root_mean_squared_error(
    y_test,
    predictions
)

weighted_mae = mean_absolute_error(
    y_test,
    predictions,
    sample_weight=test_df["flights"]
)

print("\n--- Random Forest Results (2025) ---")

print(f"MAE: {mae * 100:.2f} percentage points")
print(f"RMSE: {rmse * 100:.2f} percentage points")

print(
    f"Flight-weighted MAE: "
    f"{weighted_mae * 100:.2f} percentage points"
)


# --------------------------------------------------
# 9. Evaluate errors by flight-volume group
# --------------------------------------------------

test_df["prediction"] = predictions

test_df["volume_group"] = pd.qcut(
    test_df["flights"],
    q=3,
    labels=["Low", "Medium", "High"]
)

print("\n--- Flight Volume Group Definitions ---")

print(
    test_df.groupby(
        "volume_group",
        observed=True
    )["flights"].agg(
        ["min", "max", "median", "count"]
    )
)

print("\n--- Random Forest Error by Flight Volume ---")

for group in ["Low", "Medium", "High"]:

    group_df = test_df[
        test_df["volume_group"] == group
    ]

    group_mae = mean_absolute_error(
        group_df["delay_rate"],
        group_df["prediction"]
    )

    print(
        f"{group} volume: "
        f"MAE = {group_mae * 100:.2f} "
        f"percentage points "
        f"(n={len(group_df)})"
    )


# --------------------------------------------------
# 10. Check prediction range
# --------------------------------------------------

print("\n--- Prediction Range ---")

print(f"Minimum: {predictions.min():.2%}")
print(f"Maximum: {predictions.max():.2%}")


# --------------------------------------------------
# 11. Train and save final Random Forest model
# --------------------------------------------------

# Use all available historical observations
# with a valid previous-year delay rate
X_final = model_df[features]
y_final = model_df[target]

final_model = clone(model)

print("\nTraining final Random Forest model...")

final_model.fit(
    X_final,
    y_final,
    regression__sample_weight=model_df["flights"]
)

# Save the trained Random Forest model
joblib.dump(
    final_model,
    "flight_delay_rf_model.joblib",
    compress=3
)

print("\nFinal Random Forest model saved successfully!")
