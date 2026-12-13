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

# Check that the previous observation is exactly one year earlier
df["lag_year"] = (
    df.groupby(
        ["airport", "carrier", "month"]
    )["year"]
    .shift(1)
)

# If the previous available observation was not the previous year,
# do not use it as a lag
df.loc[
    df["year"] - df["lag_year"] != 1,
    "lag_delay_rate"
] = np.nan

# Keep observations with at least 50 flights
model_df = df[df["flights"] >= 50].copy()

# A regression row needs a known lag value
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
# 4. Build regression pipeline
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
# 5. Ordinary linear regression
# --------------------------------------------------

model.fit(X_train, y_train)

predictions = model.predict(X_test)


# --------------------------------------------------
# 6. Flight-weighted linear regression
# --------------------------------------------------

weighted_model = clone(model)

weighted_model.fit(
    X_train,
    y_train,
    regression__sample_weight=train_df["flights"]
)

weighted_predictions = weighted_model.predict(X_test)


# --------------------------------------------------
# 6b. Square-root weighted regression
# --------------------------------------------------

sqrt_weighted_model = clone(model)

sqrt_weighted_model.fit(
    X_train,
    y_train,
    regression__sample_weight=np.sqrt(train_df["flights"])
)

sqrt_weighted_predictions = sqrt_weighted_model.predict(
    X_test
)


# --------------------------------------------------
# 7. Baseline model
# --------------------------------------------------

baseline_rate = y_train.mean()

baseline_predictions = np.full(
    len(y_test),
    baseline_rate
)


# --------------------------------------------------
# 8. Evaluate models
# --------------------------------------------------

test_weights = test_df["flights"]

results = {
    "Baseline": baseline_predictions,
    "Ordinary regression": predictions,
    "Weighted regression": weighted_predictions,
    "Sqrt-weighted regression": sqrt_weighted_predictions
}

print("\n--- Model Comparison (2025) ---")

for name, pred in results.items():

    mae = mean_absolute_error(
        y_test,
        pred
    )

    rmse = root_mean_squared_error(
        y_test,
        pred
    )

    flight_weighted_mae = mean_absolute_error(
        y_test,
        pred,
        sample_weight=test_weights
    )

    print(f"\n{name}")

    print(
        f"MAE: "
        f"{mae * 100:.2f} percentage points"
    )

    print(
        f"RMSE: "
        f"{rmse * 100:.2f} percentage points"
    )

    print(
        f"Flight-weighted MAE: "
        f"{flight_weighted_mae * 100:.2f} "
        f"percentage points"
    )


# --------------------------------------------------
# 9. Evaluate errors by flight-volume group
# --------------------------------------------------

test_df = test_df.copy()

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


for name, pred in results.items():

    test_df["prediction"] = pred

    print(
        f"\n--- {name}: "
        f"Error by Flight Volume ---"
    )

    for group in ["Low", "Medium", "High"]:

        group_df = test_df[
            test_df["volume_group"] == group
        ]

        mae = mean_absolute_error(
            group_df["delay_rate"],
            group_df["prediction"]
        )

        print(
            f"{group} volume: "
            f"MAE = {mae * 100:.2f} "
            f"percentage points "
            f"(n={len(group_df)})"
        )


# --------------------------------------------------
# 10. Check prediction ranges
# --------------------------------------------------

print("\n--- Prediction Ranges ---")

for name, pred in results.items():

    print(
        f"{name}: "
        f"{pred.min():.2%} to {pred.max():.2%}"
    )


# --------------------------------------------------
# 11. Train and save final prediction model
# --------------------------------------------------

X_final = model_df[features]
y_final = model_df[target]

final_model = clone(model)

final_model.fit(
    X_final,
    y_final,
    regression__sample_weight=model_df["flights"]
)

joblib.dump(
    final_model,
    "flight_delay_model.joblib"
)

print("\nFinal model saved successfully!")