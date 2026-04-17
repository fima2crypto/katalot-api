import psycopg2
from fastapi import FastAPI, Query

app = FastAPI()


# ========================
# DB CONNECTION
# ========================
def get_conn():
    return psycopg2.connect(
        host="localhost", database="katalot", user="postgres", password="bin"
    )


# ========================
# FETCH DATA
# ========================
def fetch_data(limit):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        f"""
        SELECT 
            ky::int,
            ngay,
            thu,
            n1::int, n2::int, n3::int,
            n4::int, n5::int, n6::int,
            n7::int
        FROM kq655
        ORDER BY ky::int DESC
        LIMIT {limit}
    """
    )

    cols = [d[0] for d in cur.description] if cur.description else []

    rows = []
    for r in cur.fetchall():
        row = dict(zip(cols, r))
        row["nums"] = [row[f"n{i}"] for i in range(1, 7)]
        rows.append(row)

    cur.close()
    conn.close()

    return rows


# ========================
# CALC FUNCTIONS
# ========================
def calc_sc(n):
    return sum(1 for x in n if x % 2 == 0)


def calc_sum(n):
    return sum(n)


def calc_dd(n):
    def cl(x):
        return "C" if x % 2 == 0 else "L"

    return cl(n[0]) + cl(n[5])


# ========================
# MAIN PROCESS
# ========================
def process(rows, slk, ktc):
    result = []

    for i in range(slk):
        current = rows[i]
        n = current["nums"]

        # build prev_set
        prev_set = set()
        for j in range(1, ktc + 1):
            if i + j < len(rows):
                prev_set.update(rows[i + j]["nums"])

        item = {
            "ky": current["ky"],
            "ngay": str(current["ngay"]),
            "thu": current["thu"],
            "day_so": "-".join(map(str, n)) + f" ({current['n7']})",
            # basic
            "sum": calc_sum(n),
            "sc": calc_sc(n),
            "dd": calc_dd(n),
            # KTC-based
            "g0": len(set(n) & prev_set),
            "t1": sum(1 for x in n if (x - 1) in prev_set),
            "p1": sum(1 for x in n if (x + 1) in prev_set),
        }

        result.append(item)

    return result


# ========================
# API
# ========================
@app.get("/kq655")
def get_kq655(
    slk: int = Query(10, description="Số kỳ hiển thị"),
    ktc: int = Query(1, description="Số kỳ tham chiếu"),
):
    total = slk + ktc

    rows = fetch_data(total)

    data = process(rows, slk, ktc)

    return {"slk": slk, "ktc": ktc, "data": data}
