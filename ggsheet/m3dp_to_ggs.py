import gspread
import pandas as pd
from google.oauth2.service_account import Credentials

from core.database import get_db

SPREADSHEET_ID = "14aaJp6qMJUKmyESentgdlbWsw5r_UyEjBz8mSGcWCdY"
WORKSHEET_NAME = "KQM3DP"
CREDENTIALS_FILE = "credentials.json"


# ======================
# CONNECT SHEET
# ======================
def connect_gsheet():
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
    client = gspread.authorize(creds)

    sheet = client.open_by_key(SPREADSHEET_ID)
    worksheet = sheet.worksheet(WORKSHEET_NAME)
    return worksheet


# ======================
# GET MAX KY IN SHEET
# ======================
def get_max_ky(worksheet):
    data = worksheet.get_all_records()

    if not data:
        return None

    df = pd.DataFrame(data)

    col = "ky" if "ky" in df.columns else "KY" if "KY" in df.columns else None
    if not col:
        return None

    print(str(df[col].max()).strip())
    return str(df[col].max()).strip()


# ======================
# FETCH NEW DATA
# ======================
def fetch_new_data(max_ky):
    conn = get_db()

    columns = """
        thu, ngay, ky, db,
        g1, g2, g3,
        db_cnt, db_amt,
        gp_cnt, gp_amt
        g1_cnt, g1_amt,
        g2_cnt, g2_amt,
        g3_cnt, g3_amt,
        g4_cnt, g4_amt,
        g5_cnt, g5_amt,
        g6_cnt, g6_amt
    """

    if max_ky:
        print("vo day")
        query = f"""
            SELECT {columns}
            FROM kqm3dp
            WHERE ky > '{max_ky}'
            ORDER BY TRIM(ky) DESC
        """

    else:
        query = f"""
            SELECT {columns}
            FROM kqm3dp
            ORDER BY TRIM(ky) ASC
        """

    df = pd.read_sql(query, conn)
    conn.close()
    ## print(df)
    return df


# ======================
# APPEND TO SHEET
# ======================
def append_to_sheet(df, worksheet):
    if df.empty:
        print("No new data.")
        return

    # 🔥 sort DESC (cao → thấp)
    df = df.sort_values(by="ky", ascending=False)

    # 🔥 fix date + null + json
    df = df.fillna("").astype(str)

    rows = df.values.tolist()
    worksheet.append_rows(rows, value_input_option="USER_ENTERED")

    print(f"Inserted {len(rows)} rows.")


# ======================
# MAIN
# ======================
def main():
    worksheet = connect_gsheet()

    ##max_ky = get_max_ky(worksheet)
    max_ky = worksheet.acell("C2").value
    print("Max KY in sheet:", max_ky)

    df = fetch_new_data(max_ky)
    print("New rows:", len(df))

    append_to_sheet(df, worksheet)


if __name__ == "__main__":
    main()
