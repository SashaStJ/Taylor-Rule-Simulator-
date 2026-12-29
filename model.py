import requests
import pandas as pd
VALET_BASE_URL = "https://www.bankofcanada.ca/valet/observations"

def fetch_boc_series(series_id: str, start_date: str = "2014-01-01") -> pd.Series:
    """Fetch a single series from the Bank of Canada Valet API."""
    url = f"{VALET_BASE_URL}/{series_id}/json"
    response = requests.get(url, params={"start_date": start_date}, timeout=15)
    response.raise_for_status()

    observations = response.json().get("observations", [])
    records = []
    for row in observations:
        if series_id in row and "v" in row[series_id]:
            records.append({"date": row["d"], "value": row[series_id]["v"]})

    df = pd.DataFrame(records)
    df["date"] = pd.to_datetime(df["date"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df.set_index("date")["value"].sort_index()

def load_macro_data(start_date: str = "2015-01-01") -> pd.DataFrame:
    """Download and align Bank of Canada policy rate and inflation series."""
    # Fetch CPI one year earlier so 12-month YoY % change has no missing start rows
    cpi_fetch_start = (pd.Timestamp(start_date) - pd.DateOffset(years=1)).strftime("%Y-%m-%d")

    policy_daily = fetch_boc_series("V39079", start_date=start_date)
    policy_monthly = policy_daily.resample("MS").mean()

    cpi_index = fetch_boc_series("V41690973", start_date=cpi_fetch_start)
    cpi_yoy = cpi_index.pct_change(12) * 100

    cpi_trim = fetch_boc_series("CPI_TRIM", start_date=start_date)
    cpi_median = fetch_boc_series("CPI_MEDIAN", start_date=start_date)

    df = pd.DataFrame({
        "policy_rate": policy_monthly,
        "cpi_yoy": cpi_yoy,
        "cpi_trim": cpi_trim,
        "cpi_median": cpi_median,
    })

    return df.loc[start_date:].dropna(subset=["policy_rate", "cpi_yoy"])

def compute_taylor_rule(
    inflation,
    output_gap=0.0,
    r_star: float = 0.75,
    pi_target: float = 2.0,
    alpha_pi: float = 0.5,
    alpha_y: float = 0.5,
    apply_zlb: bool = True,
):
    """Calculate the Taylor Rule prescribed nominal interest rate."""
    prescribed = r_star + inflation + alpha_pi * (inflation - pi_target) + alpha_y * output_gap

    if apply_zlb:
        if isinstance(prescribed, pd.Series):
            return prescribed.clip(lower=0.0)
        return max(0.0, prescribed)
    return prescribed

if __name__ == "__main__":
    # 1. Textbook sanity check:
    # r*=1.0, pi=4.0, pi*=2.0, y=1.0, weights=0.5 -> 1.0 + 4.0 + 0.5(2.0) + 0.5(1.0) = 6.5%
    test_rate = compute_taylor_rule(
        inflation=4.0, output_gap=1.0, r_star=1.0, pi_target=2.0, alpha_pi=0.5, alpha_y=0.5
    )
    assert abs(test_rate - 6.5) < 1e-9, f"Expected 6.5, got {test_rate}"
    print(f"Textbook sanity check passed: {test_rate:.2f}%")

    # 2. Live Bank of Canada API test
    data = load_macro_data(start_date="2020-01-01")
    data["taylor_rate"] = compute_taylor_rule(data["cpi_yoy"])
    data["policy_gap"] = data["policy_rate"] - data["taylor_rate"]

    print("\nLatest 5 monthly observations:")
    print(data.tail(5).round(2))