import plotly.graph_objects as go
import streamlit as st

from model import compute_taylor_rule, load_macro_data

# Must be the very first Streamlit command in the script
st.set_page_config(
    page_title="Bank of Canada Taylor Rule Simulator",
    layout="wide",
)


@st.cache_data(ttl="6h", show_spinner="Fetching live Bank of Canada data...")
def get_macro_data() -> "pd.DataFrame":
    """Download historical data once and cache it for 6 hours."""
    return load_macro_data(start_date="2010-01-01")


st.title("Bank of Canada Taylor Rule Simulator")
st.caption(
    "Compare the Bank of Canada's actual overnight target rate against "
    "Taylor (1993) policy rate prescriptions using live Valet API data."
)

raw_df = get_macro_data()

with st.sidebar:
    st.header("Model Parameters")

    inflation_options = {
        "Headline CPI (YoY %)": "cpi_yoy",
        "CPI-Trim (Core)": "cpi_trim",
        "CPI-Median (Core)": "cpi_median",
    }
    inflation_label = st.selectbox(
        "Inflation Measure",
        options=list(inflation_options.keys()),
    )
    inflation_col = inflation_options[inflation_label]

    start_year = st.slider(
        "Start Year",
        min_value=2010,
        max_value=2024,
        value=2015,
    )

    st.divider()
    st.subheader("Taylor Rule Weights & Benchmarks")

    r_star = st.slider(
        "Neutral Real Rate (r*)",
        min_value=-1.0,
        max_value=3.0,
        value=0.75,
        step=0.25,
        help="Real interest rate consistent with full employment and stable inflation.",
    )
    pi_target = st.slider(
        "Inflation Target (π*)",
        min_value=1.0,
        max_value=4.0,
        value=2.0,
        step=0.25,
    )
    alpha_pi = st.slider(
        "Inflation Gap Weight (α_π)",
        min_value=0.0,
        max_value=2.0,
        value=0.5,
        step=0.1,
        help="How aggressively rates respond when inflation deviates from target.",
    )
    alpha_y = st.slider(
        "Output Gap Weight (α_y)",
        min_value=0.0,
        max_value=2.0,
        value=0.5,
        step=0.1,
    )
    output_gap = st.slider(
        "Assumed Output Gap (y_t, %)",
        min_value=-5.0,
        max_value=5.0,
        value=0.0,
        step=0.25,
        help="Positive = overheating economy; Negative = recessionary slack.",
    )
    apply_zlb = st.checkbox(
        "Enforce Zero Lower Bound (0% floor)",
        value=True,
    )
    
# Slice the cached DataFrame to the selected start year
df = raw_df.loc[f"{start_year}-01-01":].copy()

# Run your verified Taylor Rule function from model.py
df["taylor_rate"] = compute_taylor_rule(
    inflation=df[inflation_col],
    output_gap=output_gap,
    r_star=r_star,
    pi_target=pi_target,
    alpha_pi=alpha_pi,
    alpha_y=alpha_y,
    apply_zlb=apply_zlb,
)
df["policy_gap"] = df["policy_rate"] - df["taylor_rate"]

# Show the exact formula with the user's current slider values
st.latex(
    rf"i_t = {r_star:.2f} + \pi_t + {alpha_pi:.1f}(\pi_t - {pi_target:.2f}) + {alpha_y:.1f}({output_gap:+.2f})"
)

# Top-line KPI cards using the most recent month of data
latest = df.iloc[-1]
latest_month = df.index[-1].strftime("%B %Y")
stance = "Tighter (Hawkish)" if latest["policy_gap"] >= 0 else "Looser (Dovish)"

col1, col2, col3, col4 = st.columns(4)
col1.metric(f"Actual BoC Rate ({latest_month})", f"{latest['policy_rate']:.2f}%")
col2.metric("Taylor Rule Prescription", f"{latest['taylor_rate']:.2f}%")
col3.metric(
    "Policy Gap (Actual - Rule)",
    f"{latest['policy_gap']:+.2f} pp",
    delta=stance,
    delta_color="off",
)
col4.metric(inflation_label, f"{latest[inflation_col]:.2f}%")

fig = go.Figure()

fig.add_trace(
    go.Scatter(
        x=df.index,
        y=df["policy_rate"],
        mode="lines",
        name="Actual BoC Policy Rate",
        line=dict(color="#1f77b4", width=3),
        hovertemplate="%{y:.2f}%<extra>Actual BoC Rate</extra>",
    )
)

fig.add_trace(
    go.Scatter(
        x=df.index,
        y=df["taylor_rate"],
        mode="lines",
        name="Taylor Rule Prescribed Rate",
        line=dict(color="#d62728", width=2.5, dash="dash"),
        hovertemplate="%{y:.2f}%<extra>Taylor Rule</extra>",
    )
)

fig.update_layout(
    title=f"Actual Overnight Rate vs. Taylor Rule ({inflation_label})",
    xaxis_title="Date",
    yaxis_title="Interest Rate (%)",
    hovermode="x unified",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    margin=dict(l=20, r=20, t=60, b=20),
    height=480,
)

st.plotly_chart(fig, width="stretch")

with st.expander("View Underlying Monthly Data"):
    display_df = df[["policy_rate", inflation_col, "taylor_rate", "policy_gap"]].round(2)
    display_df.columns = [
        "Actual Policy Rate (%)",
        inflation_label,
        "Taylor Rule Rate (%)",
        "Policy Gap (pp)",
    ]
    st.dataframe(display_df.sort_index(ascending=False), width="stretch")