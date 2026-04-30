# ==========================================================
# final_lotto535_xgboost_v2.py
# Lotto 5/35 + Bonus 1/12
# PostgreSQL -> Train -> Backtest -> Predict next round
#
# pip install pandas numpy sqlalchemy psycopg2-binary xgboost scikit-learn
# ==========================================================

import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from xgboost import XGBClassifier

# ==========================================================
# CONFIG DB
# ==========================================================
DB_HOST = "localhost"
DB_PORT = "5432"
DB_NAME = "katalot"
DB_USER = "postgres"
DB_PASS = "bin"

TABLE_NAME = "kql535"

# ==========================================================
# CONFIG MODEL
# ==========================================================
WINDOW = 20
TOTAL_MAIN = 35
TOTAL_BONUS = 12

TOP_MAIN = 10
TOP_BONUS = 3

BACKTEST_LAST = 100

# ==========================================================
# CONNECT DB
# ==========================================================
engine = create_engine(
    f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

# ==========================================================
# LOAD DATA
# ==========================================================
sql = f"SELECT * FROM {TABLE_NAME} ORDER BY ky ASC"
df = pd.read_sql(sql, engine)

print("Rows loaded:", len(df))

# ==========================================================
# CLEAN DATA
# ==========================================================
for c in ["ky", "n1", "n2", "n3", "n4", "n5", "n6"]:
    df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype(int)

# bonus hợp lệ 1-12
df = df[(df["n6"] >= 1) & (df["n6"] <= TOTAL_BONUS)].reset_index(drop=True)

# ==========================================================
# CREATE TARGET MAIN 35 NUMBERS
# ==========================================================
for i in range(1, TOTAL_MAIN + 1):
    df[f"num_{i:02d}"] = 0

for idx, row in df.iterrows():

    nums = {row["n1"], row["n2"], row["n3"], row["n4"], row["n5"]}

    for n in nums:
        if 1 <= n <= TOTAL_MAIN:
            df.loc[idx, f"num_{n:02d}"] = 1

main_cols = [f"num_{i:02d}" for i in range(1, TOTAL_MAIN + 1)]


# ==========================================================
# FEATURE FUNCTION
# ==========================================================
def build_feature(hist):

    feat = {}

    # -----------------------------
    # frequency
    # -----------------------------
    for n in range(1, TOTAL_MAIN + 1):
        col = f"num_{n:02d}"
        feat[f"freq_{n:02d}"] = int(hist[col].sum())

    # -----------------------------
    # overdue / delay
    # -----------------------------
    for n in range(1, TOTAL_MAIN + 1):

        col = f"num_{n:02d}"
        arr = hist[col].values[::-1]

        delay = WINDOW

        for i, v in enumerate(arr):
            if v == 1:
                delay = i
                break

        feat[f"delay_{n:02d}"] = delay

    # -----------------------------
    # bonus frequency
    # -----------------------------
    for b in range(1, TOTAL_BONUS + 1):
        feat[f"bonus_freq_{b:02d}"] = int((hist["n6"] == b).sum())

    # -----------------------------
    # total sum average
    # -----------------------------
    sums = hist[["n1", "n2", "n3", "n4", "n5"]].sum(axis=1)
    feat["sum_mean"] = float(sums.mean())

    # -----------------------------
    # odd-even ratio
    # -----------------------------
    odd_count = []

    for _, row in hist.iterrows():
        nums = [row["n1"], row["n2"], row["n3"], row["n4"], row["n5"]]
        odd = sum([1 for x in nums if x % 2 == 1])
        odd_count.append(odd)

    feat["odd_mean"] = float(np.mean(odd_count))

    return feat


# ==========================================================
# BUILD TRAIN DATASET
# ==========================================================
rows_main = []
rows_bonus = []

for i in range(WINDOW, len(df) - 1):

    hist = df.iloc[i - WINDOW : i]

    feat = build_feature(hist)

    y_main = df.iloc[i + 1][main_cols].values.tolist()
    y_bonus = int(df.iloc[i + 1]["n6"]) - 1  # 0..11

    rows_main.append((feat, y_main))
    rows_bonus.append((feat, y_bonus))

X = pd.DataFrame([r[0] for r in rows_main])
Y_MAIN = np.array([r[1] for r in rows_main])
Y_BONUS = np.array([r[1] for r in rows_bonus])

print("Train rows:", len(X))

# ==========================================================
# TRAIN MAIN MODELS
# ==========================================================
main_models = {}

for idx, col in enumerate(main_cols):

    y = Y_MAIN[:, idx]

    if len(np.unique(y)) < 2:
        continue

    model = XGBClassifier(
        n_estimators=180,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        eval_metric="logloss",
        random_state=42,
        n_jobs=-1,
    )

    model.fit(X, y)

    main_models[col] = model

print("Main models trained:", len(main_models))

# ==========================================================
# TRAIN BONUS MODEL
# ==========================================================
bonus_model = XGBClassifier(
    n_estimators=220,
    max_depth=4,
    learning_rate=0.05,
    subsample=0.8,
    colsample_bytree=0.8,
    objective="multi:softprob",
    num_class=TOTAL_BONUS,
    eval_metric="mlogloss",
    random_state=42,
    n_jobs=-1,
)

bonus_model.fit(X, Y_BONUS)

print("Bonus model trained")

# ==========================================================
# BACKTEST LAST N ROUNDS
# ==========================================================
print("\nBACKTEST LAST", BACKTEST_LAST, "ROUNDS")
print("-" * 60)

hit_total = 0
bonus_hit = 0
tested = 0

start_idx = max(WINDOW, len(df) - BACKTEST_LAST)

for i in range(start_idx, len(df) - 1):

    hist = df.iloc[i - WINDOW : i]
    feat = build_feature(hist)
    X_pred = pd.DataFrame([feat])

    # MAIN
    probs = []

    for n in range(1, TOTAL_MAIN + 1):

        col = f"num_{n:02d}"

        if col in main_models:
            p = main_models[col].predict_proba(X_pred)[0][1]
        else:
            p = 0

        probs.append((n, p))

    probs = sorted(probs, key=lambda x: x[1], reverse=True)

    pred_main = set([x[0] for x in probs[:5]])

    real_main = {
        int(df.iloc[i + 1]["n1"]),
        int(df.iloc[i + 1]["n2"]),
        int(df.iloc[i + 1]["n3"]),
        int(df.iloc[i + 1]["n4"]),
        int(df.iloc[i + 1]["n5"]),
    }

    hit_total += len(pred_main & real_main)

    # BONUS
    bp = bonus_model.predict_proba(X_pred)[0]
    pred_bonus = int(np.argmax(bp)) + 1
    real_bonus = int(df.iloc[i + 1]["n6"])

    if pred_bonus == real_bonus:
        bonus_hit += 1

    tested += 1

print("Rounds tested:", tested)
print("Avg main hit / round:", round(hit_total / tested, 3))
print("Bonus exact hit rate:", round(bonus_hit / tested, 3))

# ==========================================================
# PREDICT NEXT ROUND
# ==========================================================
hist = df.iloc[-WINDOW:]
feat = build_feature(hist)
X_pred = pd.DataFrame([feat])

# MAIN
probs = []

for n in range(1, TOTAL_MAIN + 1):

    col = f"num_{n:02d}"

    if col in main_models:
        p = main_models[col].predict_proba(X_pred)[0][1]
    else:
        p = 0

    probs.append((n, p))

probs = sorted(probs, key=lambda x: x[1], reverse=True)

# BONUS
bp = bonus_model.predict_proba(X_pred)[0]
bonus_probs = []

for i in range(TOTAL_BONUS):
    bonus_probs.append((i + 1, bp[i]))

bonus_probs = sorted(bonus_probs, key=lambda x: x[1], reverse=True)

# ==========================================================
# FINAL RESULT
# ==========================================================
print("\nTOP MAIN NUMBERS")
print("-" * 60)

for n, p in probs[:TOP_MAIN]:
    print(f"{n:02d} => {p:.4f}")

main_pick = sorted([x[0] for x in probs[:5]])

print("\nGOI Y BO MAIN:")
print(" ".join([f"{x:02d}" for x in main_pick]))

print("\nTOP BONUS")
print("-" * 60)

for n, p in bonus_probs[:TOP_BONUS]:
    print(f"{n:02d} => {p:.4f}")

print("=" * 60)
