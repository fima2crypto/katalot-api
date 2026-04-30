# lotto535_train.py
# XGBoost + LightGBM
# PostgreSQL table: kql535

import pandas as pd
from lightgbm import LGBMClassifier
from sqlalchemy import create_engine
from xgboost import XGBClassifier

# =========================
# DATABASE CONFIG
# =========================
DB_URL = "postgresql+psycopg2://postgres:bin@localhost:5432/katalot"

engine = create_engine(DB_URL)

# =========================
# LOAD DATA
# =========================
sql = """
select
    ky::int as ky,
    ngay,
    thu,
    dot::int as dot,
    n1::int as n1,
    n2::int as n2,
    n3::int as n3,
    n4::int as n4,
    n5::int as n5,
    n6::int as n6
from kql535
order by ky::int
"""

df = pd.read_sql(sql, engine)


# =========================
# HELPER
# =========================
def appeared(row, num):
    return int(num in [row.n1, row.n2, row.n3, row.n4, row.n5])


# =========================
# BUILD TRAIN DATA
# =========================
rows = []

for i in range(30, len(df) - 1):

    hist = df.iloc[:i]
    next_row = df.iloc[i + 1]

    for num in range(1, 36):

        last10 = hist.tail(10)
        last20 = hist.tail(20)

        freq10 = sum(last10.apply(lambda r: appeared(r, num), axis=1))
        freq20 = sum(last20.apply(lambda r: appeared(r, num), axis=1))

        # gap
        gap = 999
        for j in range(i - 1, -1, -1):
            if appeared(df.iloc[j], num):
                gap = i - j
                break

        target = appeared(next_row, num)

        rows.append(
            {
                "num": num,
                "freq10": freq10,
                "freq20": freq20,
                "gap": gap,
                "dot": df.iloc[i]["dot"],
                "target": target,
            }
        )

train = pd.DataFrame(rows)

X = train[["num", "freq10", "freq20", "gap", "dot"]]
y = train["target"]

# =========================
# TIME SPLIT
# =========================
split = int(len(train) * 0.8)

X_train = X.iloc[:split]
X_test = X.iloc[split:]

y_train = y.iloc[:split]
y_test = y.iloc[split:]

# =========================
# MODELS
# =========================
xgb = XGBClassifier(
    n_estimators=300,
    max_depth=4,
    learning_rate=0.05,
    subsample=0.8,
    eval_metric="logloss",
)

lgb = LGBMClassifier(n_estimators=300, max_depth=4, learning_rate=0.05, num_leaves=15)

print("Training XGBoost...")
xgb.fit(X_train, y_train)

print("Training LightGBM...")
lgb.fit(X_train, y_train)

# =========================
# PREDICT NEXT DRAW
# =========================
hist = df

pred_rows = []

for num in range(1, 36):

    last10 = hist.tail(10)
    last20 = hist.tail(20)

    freq10 = sum(last10.apply(lambda r: appeared(r, num), axis=1))
    freq20 = sum(last20.apply(lambda r: appeared(r, num), axis=1))

    gap = 999
    for j in range(len(df) - 1, -1, -1):
        if appeared(df.iloc[j], num):
            gap = len(df) - j
            break

    row = pd.DataFrame(
        [{"num": num, "freq10": freq10, "freq20": freq20, "gap": gap, "dot": 1}]
    )

    p1 = xgb.predict_proba(row)[0][1]
    p2 = lgb.predict_proba(row)[0][1]  # type: ignore

    final_score = (p1 + p2) / 2

    pred_rows.append((num, final_score))

# sort desc
pred_rows.sort(key=lambda x: x[1], reverse=True)

# =========================
# OUTPUT
# =========================
print("\n===== TOP 10 MAIN NUMBERS (N1-N5) =====")
for num, score in pred_rows[:10]:
    print(f"{num:02d}   {score:.4f}")


# print("\n===== TOP 5 PICK =====")
# top5 = [str(x[0]).zfill(2) for x in pred_rows[:5]]
# print(" ".join(top5))
