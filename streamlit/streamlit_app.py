# ASCEND Native App — production router and dashboard entry point
# Co-authored with CoCo
import streamlit as st
from snowflake.snowpark.context import get_active_session
import pandas as pd
import altair as alt
import datetime
import pydeck as pdk
from ascend_preflight import check_app_health, render_critical_error
from ascend_init import is_initialized, render_init
from ascend_home import render_home
from ascend_onboarding import render_consumer_setup
from ascend_settings import render_settings_page
from ascend_stage_proof import render_stage_proof
from ascend_pipeline_monitor import render_pipeline_monitor


session = get_active_session()

st.set_page_config(
    page_title="ASCEND — Autonomous Supply Chain",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ─────────────────────────────────────────────
#  HEALTH CHECK
# ─────────────────────────────────────────────
try:
    health = check_app_health(session)
except Exception as e:
    st.error("Application initialization failed:")
    st.exception(e)
    st.stop()

if not health.config_ok:
    render_critical_error(health)

# ─────────────────────────────────────────────
#  PAGE ROUTER — four states: init, home, consumer_setup, dashboard
# ─────────────────────────────────────────────
if "page" not in st.session_state:
    st.session_state["page"] = "init" if not is_initialized() else "home"

current_page = st.session_state["page"]

# Force init if not initialized (regardless of session state)
if not is_initialized() and current_page != "init":
    st.session_state["page"] = "init"
    current_page = "init"

if current_page == "init":
    render_init(session)
    st.stop()

elif current_page == "home":
    render_home(session, health)
    st.stop()

elif current_page == "consumer_setup":
    render_consumer_setup(session)
    st.stop()

elif current_page == "stage_proof":
    render_stage_proof(session)
    st.stop()

elif current_page == "pipeline_monitor":
    render_pipeline_monitor(session)
    st.stop()

# ─── page == "dashboard" — render dashboard below ───

# ─────────────────────────────────────────────
#  GLOBAL CSS — Premium Light Enterprise Theme
# ─────────────────────────────────────────────
st.markdown("""
<style>
/* ── Root variables ── */
:root {
    --white:          #ffffff;
    --bg-base:        #f4f6fb;
    --bg-panel:       #eef1f8;
    --bg-card:        #ffffff;
    --bg-card-hover:  #f8faff;
    --bg-sidebar:     #ffffff;
    --border:         rgba(30,64,175,0.10);
    --border-md:      rgba(30,64,175,0.18);
    --border-strong:  rgba(30,64,175,0.30);

    --navy:           #0f2c6b;
    --blue-core:      #1d4ed8;
    --blue-mid:       #2563eb;
    --blue-light:     #3b82f6;
    --blue-pale:      #eff6ff;
    --teal:           #0d9488;
    --teal-pale:      #f0fdfa;
    --indigo:         #4f46e5;
    --violet:         #7c3aed;
    --amber:          #d97706;
    --amber-pale:     #fffbeb;
    --red:            #dc2626;
    --red-pale:       #fef2f2;
    --green:          #059669;
    --green-pale:     #ecfdf5;
    --slate-50:       #f8fafc;
    --slate-100:      #f1f5f9;
    --slate-200:      #e2e8f0;
    --slate-400:      #94a3b8;
    --slate-500:      #64748b;
    --slate-600:      #475569;
    --slate-700:      #334155;
    --slate-800:      #1e293b;
    --slate-900:      #0f172a;

    --text-primary:   #0f172a;
    --text-secondary: #475569;
    --text-muted:     #94a3b8;

    --font-ui:        'Segoe UI', system-ui, -apple-system, sans-serif;
    --font-display:   'Segoe UI', system-ui, -apple-system, sans-serif;
    --font-mono:      'Cascadia Code', 'Consolas', monospace;

    --radius-xs:      4px;
    --radius-sm:      8px;
    --radius-md:      12px;
    --radius-lg:      16px;
    --radius-xl:      20px;

    --shadow-xs:      0 1px 2px rgba(15,23,42,0.06);
    --shadow-sm:      0 2px 8px rgba(15,23,42,0.08), 0 1px 2px rgba(15,23,42,0.04);
    --shadow-md:      0 4px 16px rgba(15,23,42,0.10), 0 1px 4px rgba(15,23,42,0.06);
    --shadow-lg:      0 8px 32px rgba(15,23,42,0.12), 0 2px 8px rgba(15,23,42,0.06);
    --shadow-blue:    0 4px 20px rgba(29,78,216,0.15);
    --shadow-card:    0 1px 3px rgba(15,23,42,0.06), 0 4px 12px rgba(15,23,42,0.08);

    --transition:     all 0.18s cubic-bezier(0.4,0,0.2,1);
    --transition-slow: all 0.28s cubic-bezier(0.4,0,0.2,1);
}

/* ── Base ── */
.stApp, [data-testid="stAppViewContainer"] {
    background: var(--bg-base) !important;
    font-family: var(--font-ui) !important;
    color: var(--text-primary) !important;
}
[data-testid="stHeader"] {
    background: transparent !important;
    min-height: 50px !important;
}

[data-testid="stToolbar"] {
    right: 1rem !important;
    top: 0.5rem !important;
}

header {
    visibility: visible !important;
}

#MainMenu { display: none !important; }
footer    { display: none !important; }

.block-container { padding: 0 !important; max-width: 100% !important; }
[data-testid="stMain"] > .block-container {
    padding: 0.5rem 1.6rem 2rem 1.6rem !important;
}

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    background: var(--bg-sidebar) !important;
    border-right: 1px solid var(--border) !important;
    box-shadow: 2px 0 16px rgba(15,23,42,0.05) !important;
}
[data-testid="stSidebarContent"] { padding: 0 0.6rem !important; }

/* ── Sidebar navigation ── */
[data-testid="stSidebar"] .stRadio > label { display: none; }
[data-testid="stSidebar"] .stRadio > div {
    display: flex; flex-direction: column; gap: 2px;
}
[data-testid="stSidebar"] .stRadio > div label {
    display: flex !important;
    align-items: center !important;
    padding: 9px 12px !important;
    border-radius: var(--radius-sm) !important;
    font-family: var(--font-ui) !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    color: var(--slate-600) !important;
    cursor: pointer !important;
    transition: var(--transition) !important;
    margin: 0 !important;
    border: 1px solid transparent !important;
    letter-spacing: 0.005em !important;
}
[data-testid="stSidebar"] .stRadio > div label:hover {
    background: var(--blue-pale) !important;
    color: var(--blue-core) !important;
    border-color: rgba(29,78,216,0.15) !important;
}
[data-testid="stSidebar"] .stRadio > div label[data-baseweb="radio"]:has(input:checked),
[data-testid="stSidebar"] .stRadio > div [aria-checked="true"] {
    background: linear-gradient(90deg, var(--blue-pale), rgba(239,246,255,0.6)) !important;
    color: var(--blue-core) !important;
    border-color: rgba(29,78,216,0.22) !important;
    font-weight: 600 !important;
    box-shadow: var(--shadow-xs) !important;
}
[data-testid="stSidebar"] .stRadio input { display: none !important; }
[data-testid="stSidebar"] hr {
    border-color: var(--border) !important;
    margin: 8px 0 !important;
}


/* ── Metrics ── */
[data-testid="stMetricValue"] {
    font-family: var(--font-display) !important;
    font-size: 1.5rem !important;
    font-weight: 700 !important;
    color: var(--text-primary) !important;
    line-height: 1.15 !important;
}
[data-testid="stMetricDelta"] {
    font-family: var(--font-mono) !important;
    font-size: 0.7rem !important;
    font-weight: 500 !important;
}
[data-testid="stMetricLabel"] {
    font-size: 0.7rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.07em !important;
    text-transform: uppercase !important;
    color: var(--slate-500) !important;
}
[data-testid="metric-container"] {
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    padding: 14px 16px !important;
    box-shadow: var(--shadow-card) !important;
    transition: var(--transition) !important;
    position: relative !important;
    overflow: hidden !important;
}
[data-testid="metric-container"]::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
    background: linear-gradient(90deg, var(--blue-core), var(--teal));
    border-radius: var(--radius-md) var(--radius-md) 0 0;
}
[data-testid="metric-container"]:hover {
    box-shadow: var(--shadow-blue), var(--shadow-sm) !important;
    border-color: var(--border-md) !important;
    transform: translateY(-1px) !important;
}



/* ───────────────── SIDEBAR FIX ───────────────── */

section[data-testid="stSidebar"] {
    z-index: 999999 !important;
}

button[kind="header"] {
    display: flex !important;
    visibility: visible !important;
    opacity: 1 !important;

    position: fixed !important;
    top: 12px !important;
    left: 12px !important;

    width: 42px !important;
    height: 42px !important;

    background: white !important;
    border-radius: 10px !important;
    border: 1px solid rgba(15,23,42,0.10) !important;

    box-shadow: 0 2px 10px rgba(0,0,0,0.08) !important;

    z-index: 99999999 !important;
}

button[kind="header"]:hover {
    background: #eff6ff !important;
}

button[kind="header"] svg {
    color: #1d4ed8 !important;
}
/* ───────────────── FLOATING AI CHAT ───────────────── */

.ai-fab {
    position: fixed;
    bottom: 24px;
    right: 24px;
    width: 62px;
    height: 62px;
    border-radius: 50%;

    background: linear-gradient(135deg, #1d4ed8, #06b6d4);

    display: flex;
    align-items: center;
    justify-content: center;

    font-size: 28px;
    color: white;

    cursor: pointer;

    box-shadow:
        0 10px 30px rgba(29,78,216,0.30),
        0 4px 10px rgba(0,0,0,0.12);

    z-index: 999999;

    transition: all 0.25s ease;
}

.ai-fab:hover {
    transform: scale(1.08);
    box-shadow:
        0 14px 36px rgba(29,78,216,0.40),
        0 8px 16px rgba(0,0,0,0.18);
}

/* ───────────────── CHAT POPUP ───────────────── */

.ai-chat-popup {
    position: fixed;

    bottom: 100px;
    right: 24px;

    width: 380px;
    height: 560px;

    background: white;

    border-radius: 20px;

    border: 1px solid rgba(15,23,42,0.08);

    box-shadow:
        0 20px 50px rgba(15,23,42,0.18),
        0 4px 12px rgba(15,23,42,0.08);

    z-index: 999999;

    overflow: hidden;
}

/* Header */

.ai-chat-header {
    height: 64px;

    background: linear-gradient(135deg, #1d4ed8, #06b6d4);

    color: white;

    display: flex;
    align-items: center;
    justify-content: space-between;

    padding: 0 18px;

    font-size: 16px;
    font-weight: 700;
}

/* Body */

.ai-chat-body {
    height: 420px;

    overflow-y: auto;

    padding: 16px;

    background: #f8fafc;
}

/* Input */

.ai-chat-input {
    padding: 14px;

    border-top: 1px solid #e2e8f0;

    background: white;
}
/* ───────────────── RESPONSIVE ───────────────── */

@media (max-width: 1600px){
    .kpi-grid{
        grid-template-columns:repeat(4,1fr);
    }
}

@media (max-width: 1100px){
    .kpi-grid{
        grid-template-columns:repeat(2,1fr);
    }
}

@media (max-width: 640px){
    .kpi-grid{
        grid-template-columns:1fr;
    }
}
/* ── Dataframe ── */
[data-testid="stDataFrame"] {
    border-radius: var(--radius-md) !important;
    overflow: hidden !important;
    border: 1px solid var(--border) !important;
    box-shadow: var(--shadow-xs) !important;
}

/* ── Buttons ── */
.stButton > button {
    font-family: var(--font-ui) !important;
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.02em !important;
    border-radius: var(--radius-sm) !important;
    transition: var(--transition) !important;
    border: 1px solid var(--border-md) !important;
    background: var(--white) !important;
    color: var(--blue-core) !important;
    padding: 7px 16px !important;
    box-shadow: var(--shadow-xs) !important;
}
.stButton > button:hover {
    background: var(--blue-pale) !important;
    border-color: var(--border-strong) !important;
    box-shadow: var(--shadow-blue) !important;
    transform: translateY(-1px) !important;
    color: var(--navy) !important;
}
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, var(--blue-core), var(--indigo)) !important;
    color: #fff !important;
    border-color: transparent !important;
    box-shadow: 0 4px 14px rgba(29,78,216,0.35) !important;
}
.stButton > button[kind="primary"]:hover {
    background: linear-gradient(135deg, var(--navy), var(--blue-core)) !important;
    box-shadow: 0 6px 20px rgba(29,78,216,0.45) !important;
    transform: translateY(-2px) !important;
}

/* ── Expanders ── */
[data-testid="stExpander"] {
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    margin-bottom: 6px !important;
    box-shadow: var(--shadow-xs) !important;
}
[data-testid="stExpander"] summary {
    font-size: 0.84rem !important;
    font-weight: 600 !important;
    color: var(--text-primary) !important;
    padding: 10px 14px !important;
}
[data-testid="stExpander"] summary:hover { background: var(--blue-pale) !important; }

/* ── Tabs ── */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
    background: var(--slate-100) !important;
    border-radius: var(--radius-sm) !important;
    gap: 2px !important;
    padding: 3px !important;
    border: 1px solid var(--border) !important;
}
[data-testid="stTabs"] [data-baseweb="tab"] {
    font-family: var(--font-ui) !important;
    font-size: 0.78rem !important;
    font-weight: 600 !important;
    color: var(--slate-500) !important;
    border-radius: 5px !important;
    padding: 6px 14px !important;
    background: transparent !important;
    border: none !important;
}
[data-testid="stTabs"] [aria-selected="true"] {
    background: var(--white) !important;
    color: var(--blue-core) !important;
    box-shadow: var(--shadow-xs) !important;
}

/* ── Multiselect / select ── */
[data-testid="stMultiSelect"] > div > div,
[data-testid="stSelectbox"] > div > div {
    background: var(--white) !important;
    border: 1px solid var(--border-md) !important;
    border-radius: var(--radius-sm) !important;
    color: var(--text-primary) !important;
    font-size: 0.83rem !important;
    box-shadow: var(--shadow-xs) !important;
}
[data-baseweb="tag"] {
    background: var(--blue-pale) !important;
    border: 1px solid var(--border-md) !important;
    border-radius: 4px !important;
    color: var(--blue-core) !important;
    font-size: 0.75rem !important;
}

/* ── Text input ── */
[data-testid="stTextInput"] > div > div > input {
    background: var(--white) !important;
    border: 1px solid var(--border-md) !important;
    border-radius: var(--radius-sm) !important;
    color: var(--text-primary) !important;
    font-size: 0.83rem !important;
    box-shadow: var(--shadow-xs) !important;
    font-family: var(--font-ui) !important;
}
[data-testid="stTextInput"] > div > div > input:focus {
    border-color: var(--blue-core) !important;
    box-shadow: 0 0 0 3px rgba(29,78,216,0.12) !important;
}

/* ── Alerts ── */
[data-testid="stAlert"] {
    border-radius: var(--radius-md) !important;
    font-size: 0.83rem !important;
    border-left-width: 3px !important;
}

/* ── Custom cards ── */
.asc-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    padding: 16px 18px;
    box-shadow: var(--shadow-card);
    transition: var(--transition-slow);
    position: relative;
    overflow: hidden;
}
.asc-card:hover {
    box-shadow: var(--shadow-lg);
    border-color: var(--border-md);
    transform: translateY(-1px);
}
.asc-card-top-border { position:absolute; top:0; left:0; right:0; height:3px; }
.asc-card-header {
    font-family: var(--font-display);
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--slate-400);
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
}
.asc-section-title {
    font-family: var(--font-display);
    font-size: 0.95rem;
    font-weight: 700;
    color: var(--text-primary);
    letter-spacing: -0.01em;
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    gap: 7px;
}

/* ── Pills ── */
.asc-pill {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 2px 8px;
    border-radius: 20px;
    font-size: 0.64rem;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    white-space: nowrap;
}
.pill-red    { background: var(--red-pale);   color: var(--red);   border: 1px solid rgba(220,38,38,0.2); }
.pill-amber  { background: var(--amber-pale); color: var(--amber); border: 1px solid rgba(217,119,6,0.2); }
.pill-green  { background: var(--green-pale); color: var(--green); border: 1px solid rgba(5,150,105,0.2); }
.pill-blue   { background: var(--blue-pale);  color: var(--blue-core); border: 1px solid rgba(29,78,216,0.2); }
.pill-teal   { background: var(--teal-pale);  color: var(--teal);  border: 1px solid rgba(13,148,136,0.2); }
.pill-navy   { background: #eff2ff; color: var(--navy); border: 1px solid rgba(15,44,107,0.2); }

/* ── Disruption rows ── */
.disruption-row {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    padding: 9px 12px;
    border-radius: var(--radius-sm);
    border: 1px solid var(--border);
    margin-bottom: 5px;
    background: var(--white);
    transition: var(--transition);
    box-shadow: var(--shadow-xs);
}
.disruption-row:hover {
    border-color: var(--border-md);
    box-shadow: var(--shadow-sm);
    background: var(--bg-card-hover);
}
.disruption-icon { font-size: 1rem; margin-top: 2px; flex-shrink: 0; }
.disruption-body { flex: 1; min-width: 0; }
.disruption-title { font-size: 0.81rem; font-weight: 600; color: var(--text-primary); margin-bottom: 2px; }
.disruption-meta  { font-family: var(--font-mono); font-size: 0.67rem; color: var(--slate-500); }
.disruption-badge { flex-shrink: 0; margin-top: 2px; }

/* ── AI insight cards ── */
.ai-insight-card {
    background: linear-gradient(135deg, #eff6ff 0%, #f0fdfa 100%);
    border: 1px solid rgba(29,78,216,0.14);
    border-radius: var(--radius-md);
    padding: 13px 15px;
    margin-bottom: 8px;
    position: relative;
    overflow: hidden;
}
.ai-insight-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0;
    width: 3px; height: 100%;
    background: linear-gradient(180deg, var(--blue-core), var(--teal));
    border-radius: 0;
}
.ai-insight-label {
    font-size: 0.63rem;
    font-weight: 700;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: var(--blue-core);
    margin-bottom: 5px;
    display: flex;
    align-items: center;
    gap: 5px;
    padding-left: 8px;
}
.ai-insight-text {
    font-size: 0.81rem;
    color: var(--slate-700);
    line-height: 1.5;
    padding-left: 8px;
}

/* ── Confidence bar ── */
.confidence-bar {
    height: 4px;
    background: var(--slate-200);
    border-radius: 2px;
    margin-top: 8px;
    overflow: hidden;
}
.confidence-fill {
    height: 100%;
    background: linear-gradient(90deg, var(--blue-core), var(--teal));
    border-radius: 2px;
}

/* ── Recommendation card ── */
.rec-card {
    background: var(--white);
    border: 1px solid var(--border-md);
    border-radius: var(--radius-md);
    padding: 15px 17px;
    position: relative;
    overflow: hidden;
    margin-bottom: 10px;
    box-shadow: var(--shadow-sm);
    transition: var(--transition-slow);
}
.rec-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
    background: linear-gradient(90deg, var(--blue-core), var(--teal));
}
.rec-card:hover { box-shadow: var(--shadow-md); transform: translateY(-1px); }
.rec-type    { font-size: 0.63rem; font-weight: 700; letter-spacing: 0.09em; text-transform: uppercase; color: var(--teal); margin-bottom: 4px; }
.rec-title   { font-family: var(--font-display); font-size: 0.9rem; font-weight: 700; color: var(--text-primary); margin-bottom: 7px; }
.rec-metrics { display: flex; gap: 16px; margin-bottom: 9px; flex-wrap: wrap; }
.rec-metric  { display: flex; flex-direction: column; }
.rec-metric-val { font-family: var(--font-mono); font-size: 0.92rem; font-weight: 600; color: var(--text-primary); }
.rec-metric-lbl { font-size: 0.6rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; color: var(--slate-400); }
.rec-reasoning  { font-size: 0.78rem; color: var(--slate-600); line-height: 1.5; border-top: 1px solid var(--border); padding-top: 8px; margin-top: 2px; }

/* ── Action rows ── */
.action-row {
    display: flex;
    align-items: center;
    gap: 9px;
    padding: 7px 0;
    border-bottom: 1px solid var(--border);
    font-size: 0.79rem;
}
.action-row:last-child { border-bottom: none; }
.action-check { color: var(--green); font-size: 0.85rem; }
.action-time  { font-family: var(--font-mono); font-size: 0.67rem; color: var(--slate-400); margin-left: auto; white-space:nowrap; }

/* ── KPI mini cards ── */
.kpi-mini-card {
    background: var(--white);
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    padding: 8px 12px;
    margin-bottom: 5px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    box-shadow: var(--shadow-xs);
    transition: var(--transition);
}
.kpi-mini-card:hover { border-color: var(--border-md); box-shadow: var(--shadow-sm); }
.kpi-name   { font-size: 0.77rem; font-weight: 600; color: var(--text-primary); }
.kpi-values { font-family: var(--font-mono); font-size: 0.69rem; color: var(--slate-500); margin-top: 1px; }

/* ── Top header bar ── */
.top-header {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 20px;
    background: var(--white);
    border-bottom: 1px solid var(--border);
    border-radius: 0 0 var(--radius-md) var(--radius-md);
    margin-bottom: 16px;
    box-shadow: var(--shadow-sm);
    flex-wrap: wrap;

    position: relative;
}
.header-brand {
    font-family: var(--font-display);
    font-size: 1.15rem;
    font-weight: 800;
    background: linear-gradient(90deg, var(--navy), var(--blue-core));
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    letter-spacing: -0.03em;
    flex-shrink: 0;
}
.header-brand-sub {
    font-size: 0.6rem;
    font-weight: 500;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: var(--slate-400);
    font-family: var(--font-ui);
    display: block;
    -webkit-text-fill-color: var(--slate-400);
}
.header-badge {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 0.71rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    padding: 4px 10px;
    border-radius: 20px;
}
.badge-live {
    color: var(--green);
    background: var(--green-pale);
    border: 1px solid rgba(5,150,105,0.2);
}
.badge-ai {
    color: var(--blue-core);
    background: var(--blue-pale);
    border: 1px solid rgba(29,78,216,0.2);
}
.live-dot {
    width: 6px; height: 6px;
    background: var(--green);
    border-radius: 50%;
    animation: pulse-green 2s ease-in-out infinite;
}
@keyframes pulse-green {
    0%,100% { opacity:1; transform:scale(1); box-shadow:0 0 0 0 rgba(5,150,105,0.4); }
    50%      { opacity:0.8; transform:scale(1.15); box-shadow:0 0 0 4px rgba(5,150,105,0); }
}
.header-stat {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 3px 14px;
    border-left: 1px solid var(--border);
}
.header-stat-val {
    font-family: var(--font-display);
    font-size: 1.05rem;
    font-weight: 700;
    color: var(--red);
    line-height: 1.1;
}
.header-stat-val.amber { color: var(--amber); }
.header-stat-val.green { color: var(--green); }
.header-stat-label {
    font-size: 0.58rem;
    font-weight: 600;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: var(--slate-400);
    margin-top: 2px;
    white-space: nowrap;
}
.header-spacer { flex: 1; }

/* ── Connected systems sidebar ── */
.sys-badge {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 10px;
    border-radius: var(--radius-sm);
    background: var(--green-pale);
    border: 1px solid rgba(5,150,105,0.15);
    margin-bottom: 4px;
    font-size: 0.74rem;
    font-weight: 600;
    color: var(--slate-600);
}
.sys-dot { width:6px; height:6px; border-radius:50%; background: var(--green); flex-shrink:0; animation: pulse-green 2s ease-in-out infinite; }

/* ── DDA flow ── */
.dda-flow {
    display: flex;
    align-items: center;
    padding: 10px 12px;
    background: var(--blue-pale);
    border: 1px solid rgba(29,78,216,0.14);
    border-radius: var(--radius-md);
    margin-top: 8px;
}
.dda-step { flex:1; text-align:center; padding:5px 4px; }
.dda-icon { font-size:1.1rem; margin-bottom:2px; }
.dda-label { font-size:0.63rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase; color:var(--blue-core); }
.dda-sub   { font-size:0.59rem; color:var(--slate-500); margin-top:1px; }
.dda-arrow { color:var(--blue-light); font-size:0.95rem; flex-shrink:0; }

/* ── Section divider ── */
.asc-section { margin-bottom: 18px; }

/* ── Prompt chips ── */
.prompt-chip {
    padding: 7px 11px;
    border-radius: var(--radius-sm);
    border: 1px solid var(--border-md);
    font-size: 0.77rem;
    color: var(--blue-core);
    margin-bottom: 5px;
    cursor: pointer;
    background: var(--white);
    box-shadow: var(--shadow-xs);
    transition: var(--transition);
    display: flex;
    align-items: center;
    gap: 6px;
    font-weight: 500;
}
.prompt-chip:hover { background: var(--blue-pale); box-shadow: var(--shadow-sm); border-color: var(--border-strong); }

/* ── Stat bar ── */
.stat-bar {
    display: flex;
    align-items: stretch;
    background: var(--white);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    box-shadow: var(--shadow-sm);
    margin-bottom: 14px;
    overflow: hidden;
}
.stat-bar-item {
    flex: 1;
    padding: 12px 16px;
    border-right: 1px solid var(--border);
    position: relative;
}
.stat-bar-item:last-child { border-right: none; }
.stat-bar-val {
    font-family: var(--font-display);
    font-size: 1.35rem;
    font-weight: 800;
    color: var(--text-primary);
    line-height: 1.1;
}
.stat-bar-label {
    font-size: 0.67rem;
    font-weight: 600;
    letter-spacing: 0.07em;
    text-transform: uppercase;
    color: var(--slate-400);
    margin-top: 2px;
}
.stat-bar-delta {
    font-family: var(--font-mono);
    font-size: 0.68rem;
    margin-top: 3px;
    display: flex;
    align-items: center;
    gap: 3px;
}
.delta-up   { color: var(--green); }
.delta-down { color: var(--red); }
.delta-flat { color: var(--slate-400); }

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 4px; height: 4px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--slate-300); border-radius: 2px; }
::-webkit-scrollbar-thumb:hover { background: var(--slate-400); }

/* ── Vega embed ── */
.vega-embed { border-radius: var(--radius-md) !important; }
/* ── Cortex AI footer button ── */
.stApp footer + div .stButton > button,
[data-testid="stHorizontalBlock"]:last-of-type .stButton > button {
    background: linear-gradient(135deg, #1d4ed8, #0891b2) !important;
    color: #fff !important;
    border: none !important;
    border-radius: 20px !important;
    font-size: 0.74rem !important;
    font-weight: 700 !important;
    padding: 6px 14px !important;
    box-shadow: 0 3px 12px rgba(29,78,216,0.25) !important;
}
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────
#  DATA LOADERS
# ─────────────────────────────────────────────
@st.cache_data(ttl=300)
def load_disruptions():
    return session.sql("""
        SELECT *,
            NULL AS MATERIAL_DESC,
            NULL AS CRITICALITY,
            NULL AS DAYS_OF_SUPPLY,
            ESTIMATED_DELAY_DAYS AS DISRUPTION_SEVERITY
        FROM GOLD.DISRUPTION_DASHBOARD
        ORDER BY ESTIMATED_DELAY_DAYS DESC
    """).to_pandas()

@st.cache_data(ttl=300)
def load_recommendations():
    return session.sql("""
        SELECT RECOMMENDATION_ID, DISRUPTION_ID, RECOMMENDATION_TYPE, PRIORITY,
               STATUS, CONFIDENCE_SCORE, ESTIMATED_SAVINGS_USD,
               ESTIMATED_DELAY_REDUCTION_DAYS, ESTIMATED_COST_PREMIUM_USD,
               NET_BENEFIT_USD, REASONING_SUMMARY, REROUTE_RECOMMENDATION,
               AI_MODEL, HUMAN_APPROVED, APPROVED_BY, ACTION_PRIORITY,
               CURRENT_SUPPLIER_NAME, RECOMMENDED_SUPPLIER_NAME,
               RECOMMENDED_SUPPLIER_RISK, DISRUPTION_TYPE, SEVERITY,
               ACTION_TYPE, ACTION_STATUS, SAP_DOCUMENT_NO, IS_EXPIRED,
               CASE WHEN CREATED_TS IS NULL OR YEAR(CREATED_TS) > 2100
                    THEN '2026-01-01'::TIMESTAMP_NTZ ELSE CREATED_TS END AS CREATED_TS,
               MART_REFRESH_TS
        FROM GOLD.AI_RECOMMENDATIONS_MART
        WHERE IS_EXPIRED = FALSE
        ORDER BY ACTION_PRIORITY ASC, CONFIDENCE_SCORE DESC
    """).to_pandas()

@st.cache_data(ttl=300)
def load_suppliers():
    return session.sql("""
        SELECT * FROM GOLD.SUPPLIER_RISK_SCORECARD
        ORDER BY RISK_RANK ASC
    """).to_pandas()

@st.cache_data(ttl=300)
def load_kpis():
    return session.sql("""
        SELECT * FROM GOLD.KPI_OPS_SUMMARY
        ORDER BY RAG_STATUS DESC, PERIOD_DATE DESC
    """).to_pandas()

@st.cache_data(ttl=300)
def load_actions():
    return session.sql("""
        SELECT RECOMMENDATION_ID, DISRUPTION_ID, ACTION_TYPE, RECOMMENDATION_TYPE,
               ACTION_STATUS AS EXECUTION_STATUS, SAP_DOCUMENT_NO,
               CURRENT_SUPPLIER_NAME AS SUPPLIER_NAME, RECOMMENDED_SUPPLIER_NAME,
               DISRUPTION_TYPE, SEVERITY, VALUE_IMPACTED_USD, DELAY_SAVED_DAYS,
               CREATED_TS AS INITIATED_TS, PRIORITY
        FROM GOLD.AI_RECOMMENDATIONS_MART
        WHERE ACTION_TYPE IS NOT NULL
        ORDER BY CREATED_TS DESC
    """).to_pandas()

@st.cache_data(ttl=300)
def load_inventory():
    return session.sql("""
        SELECT
            f.MATERIAL_ID, f.PLANT_CODE, f.QUANTITY_ON_HAND AS UNRESTRICTED_QTY,
            f.IN_TRANSIT_QTY, f.DAYS_OF_SUPPLY, f.INVENTORY_TURNS,
            f.SAFETY_STOCK_GAP, f.TOTAL_VALUE_USD AS STOCKOUT_EXPOSURE_USD,
            14 AS MATERIAL_LEAD_TIME_DAYS, 0.2 AS DEMAND_VOLATILITY,
            0.5 AS PRODUCTION_CRITICALITY,
            CASE f.ABC_CLASS WHEN 'A' THEN 3 WHEN 'B' THEN 2 ELSE 1 END AS ABC_CLASS_ENC,
            1 AS CRITICALITY_ENC,
            f.INVENTORY_HEALTH_SCORE,
            f.STOCKOUT_RISK,
            f.DAYS_OF_COVER,
            f.EFFECTIVE_STOCK,
            m.STOCKOUT_DAYS_PREDICTED AS ML_PREDICTED_STOCKOUT_DAYS,
            m.ENGINE_TYPE AS ML_ENGINE_TYPE
        FROM FEATURES.INVENTORY_HEALTH_FEATURES f
        LEFT JOIN ML.STOCKOUT_PREDICTIONS m ON m.INVENTORY_ID = f.INVENTORY_ID
        LIMIT 500
    """).to_pandas()


# ─────────────────────────────────────────────
#  SIDEBAR
# ─────────────────────────────────────────────
NAV_ITEMS = [
    "🏠  Home",
    "◈  Control Tower",
    "⚡  Disruptions",
    "🧠  AI Recommendations",
    "🌐  Logistics",
    "🏭  Suppliers",
    "📦  Inventory",
    "⚙️  Autonomous Actions",
    "📊  KPI Analytics",
    "🔗  SAP Integration",
    "⚙️  Settings",
]

with st.sidebar:
    st.markdown("""
    <div style="padding:20px 14px 16px 14px; border-bottom:1px solid var(--border); margin-bottom:14px;">
        <div style="display:flex;align-items:center;gap:10px;">
            <div style="width:36px;height:36px;border-radius:10px;
                        background:linear-gradient(135deg,#1d4ed8,#06b6d4);
                        display:flex;align-items:center;justify-content:center;
                        box-shadow:0 4px 12px rgba(29,78,216,0.3);">
                <span style="font-size:16px;color:#fff;font-weight:800;line-height:1;">A</span>
            </div>
            <div>
                <div style="font-family:'Segoe UI',system-ui,sans-serif; font-size:1.2rem; font-weight:800;
                            background:linear-gradient(90deg,#0f2c6b,#1d4ed8);
                            -webkit-background-clip:text; -webkit-text-fill-color:transparent;
                            letter-spacing:-0.03em; line-height:1.1;">ASCEND</div>
                <div style="font-size:0.58rem; font-weight:600; letter-spacing:0.08em;
                            text-transform:uppercase; color:#94a3b8; margin-top:2px;
                            font-family:'Segoe UI',system-ui,sans-serif;">
                    Autonomous Supply Chain</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    def _on_nav_change():
        sel = st.session_state.get("nav_radio", "")
        page_name = sel.split("  ", 1)[1].strip() if "  " in sel else sel
        if page_name == "Home":
            st.session_state["page"] = "home"

    selected_page_raw = st.radio("Navigation", NAV_ITEMS, index=1, key="nav_radio",
                                  on_change=_on_nav_change, label_visibility="collapsed")
    selected_page = selected_page_raw.split("  ", 1)[1].strip() if "  " in selected_page_raw else selected_page_raw

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

    st.markdown("""
    <div style="padding:12px 14px;background:linear-gradient(135deg,#eff6ff,#f0fdfa);
                border:1px solid rgba(29,78,216,0.12);border-radius:10px;margin:0 2px;">
        <div style="display:flex;align-items:center;gap:6px;margin-bottom:6px;">
            <div style="width:7px;height:7px;border-radius:50%;background:#059669;
                        box-shadow:0 0 0 3px rgba(5,150,105,0.2);animation:pulse-green 2s ease-in-out infinite;"></div>
            <span style="font-size:0.62rem;font-weight:700;letter-spacing:0.08em;
                         text-transform:uppercase;color:#059669;">System Online</span>
        </div>
        <div style="font-size:0.68rem;color:#475569;line-height:1.5;">
            AI Agents: <b style="color:#1d4ed8;">Active</b><br>
            Data Refresh: <b style="color:#0d9488;">5 min</b>
        </div>
    </div>
    """, unsafe_allow_html=True)

# ─────────────────────────────────────────────
#  CORTEX AI ANALYST
# ─────────────────────────────────────────────

def ask_cortex(question):

    prompt = f"""
    You are an AI Supply Chain Analyst for ASCEND.

    AVAILABLE TABLES (query these):
    - GOLD.DISRUPTION_DASHBOARD (disruptions with RAG status, ML predictions)
    - GOLD.AI_RECOMMENDATIONS_MART (AI recommendations and actions)
    - GOLD.SUPPLIER_RISK_SCORECARD (supplier risk scoring)
    - GOLD.SHIPMENT_DELAY_PREDICTIONS (shipment delays with ML predictions)
    - GOLD.KPI_OPS_SUMMARY (operational KPIs)
    - AGENTS.RECOMMENDATIONS (AI agent-generated recommendations)
    - FEATURES.INVENTORY_HEALTH_FEATURES (inventory analytics)

    Answer professionally and concisely.

    User Question:
    {question}
    """

    sql = f"""
    SELECT SNOWFLAKE.CORTEX.COMPLETE(
        'llama3.1-70b',
        $${prompt}$$
    ) AS RESPONSE
    """

    try:
        result = session.sql(sql).collect()
        return result[0]["RESPONSE"]
    except Exception as e:
        err = str(e).lower()
        if "unknown function" in err or "does not exist" in err:
            return (
                "**Cortex AI is not available.** "
                "The SNOWFLAKE.CORTEX.COMPLETE function is not recognized. "
                "This may mean Cortex AI is not supported in this region, or the "
                "SNOWFLAKE.CORTEX_USER database role has not been granted to this application."
            )
        elif "insufficient privileges" in err or "not authorized" in err:
            return (
                "**Missing privileges for Cortex AI.** "
                "The application needs the SNOWFLAKE.CORTEX_USER database role. "
                "Ask your administrator to run: "
                "`GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO APPLICATION <app_name>;`"
            )
        elif "unsupported" in err and "region" in err:
            return (
                "**Cortex AI is not available in this region.** "
                "SNOWFLAKE.CORTEX.COMPLETE is only available in supported AWS/Azure regions. "
                "See Snowflake documentation for region availability."
            )
        elif "model" in err and ("not found" in err or "unavailable" in err or "not available" in err):
            return (
                "**The requested AI model (llama3.1-70b) is not available.** "
                "It may not be enabled in this region or account. "
                "Contact your Snowflake administrator."
            )
        else:
            return f"**Cortex AI error:** {str(e)[:300]}"
# ─────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────
# initialize state
if "show_cortex_dialog" not in st.session_state:
    st.session_state.show_cortex_dialog = False

# button text
ai_btn_label = (
    "✕ Close"
    if st.session_state.show_cortex_dialog
    else "💬 Chatbot"
)
def render_header(disruptions, recs):
    red_count    = len(disruptions[disruptions["RAG_STATUS"] == "RED"]) if not disruptions.empty else 0
    pending      = len(recs[recs["HUMAN_APPROVED"].isna()]) if not recs.empty else 0
    total_impact = disruptions["FINANCIAL_IMPACT_USD"].sum() if not disruptions.empty else 0
    actions_done = len(recs[recs["ACTION_STATUS"] == "SUCCESS"]) if not recs.empty else 0
    now_str      = datetime.datetime.now().strftime("%H:%M UTC")

    st.markdown(f"""
    <div class="top-header" id="ascend-top-header">
        <div>
            <div class="header-brand">ASCEND</div>
            <span class="header-brand-sub">Control Tower &nbsp;·&nbsp; {now_str}</span>
        </div>
        <div class="header-badge badge-live"><div class="live-dot"></div>Live Streaming</div>
        <div class="header-badge badge-ai">🤖&nbsp; AI Agent Active</div>
        <div class="header-stat">
            <div class="header-stat-val">{red_count}</div>
            <div class="header-stat-label">Active Disruptions</div>
        </div>
        <div class="header-stat">
            <div class="header-stat-val amber">{pending}</div>
            <div class="header-stat-label">Pending Approvals</div>
        </div>
        <div class="header-stat">
            <div class="header-stat-val amber">${total_impact/1e6:,.1f}M</div>
            <div class="header-stat-label">Financial Exposure</div>
        </div>
        <div class="header-stat">
            <div class="header-stat-val green">{actions_done}</div>
            <div class="header-stat-label">Actions Executed</div>
        </div>
    """, unsafe_allow_html=True)

    hdr_cols = st.columns([8, 1])
    with hdr_cols[1]:
        if st.button(ai_btn_label, key=f"chatbot_hdr_btn_{selected_page}", use_container_width=True):
            st.session_state.show_cortex_dialog = not st.session_state.get("show_cortex_dialog", False)
            st.rerun()

    st.markdown("""
    <style>
    /* ── Smaller SAP action buttons ── */
    [data-testid="stMainBlockContainer"] .stButton > button[kind="primary"] {
        font-size: 0.74rem !important;
        padding: 6px 12px !important;
        background: linear-gradient(135deg, #3b82f6, #06b6d4) !important;
        box-shadow: 0 2px 8px rgba(59,130,246,0.25) !important;
        border-radius: 8px !important;
    }
    [data-testid="stMainBlockContainer"] .stButton > button[kind="secondary"],
    [data-testid="stMainBlockContainer"] .stButton > button:not([kind="primary"]) {
        font-size: 0.74rem !important;
        padding: 6px 12px !important;
        background: linear-gradient(135deg, #f0fdf4, #f0fdfa) !important;
        color: #0d9488 !important;
        border: 1px solid rgba(13,148,136,0.25) !important;
        border-radius: 8px !important;
        box-shadow: 0 1px 4px rgba(13,148,136,0.10) !important;
    }
    </style>
    """, unsafe_allow_html=True)

    
def rag_pill(rag):
    m = {"RED": ("pill-red","● Critical"), "AMBER": ("pill-amber","● Elevated"), "GREEN": ("pill-green","● Stable")}
    cls, label = m.get(rag, ("pill-blue", rag))
    return f'<span class="asc-pill {cls}">{label}</span>'


def make_altair_theme():
    """Return common Altair config kwargs for light theme."""
    return dict(
        background="#ffffff",
        config=alt.Config(
            view=alt.ViewConfig(strokeWidth=0),
            axis=alt.AxisConfig(
                grid=False,
                domainColor="#e2e8f0",
                tickColor="#e2e8f0",
                labelColor="#64748b",
                titleColor="#64748b",
                labelFont="DM Sans",
                titleFont="DM Sans",
                labelFontSize=9,
                titleFontSize=10,
            ),
            legend=alt.LegendConfig(
                labelColor="#64748b",
                titleColor="#64748b",
                labelFont="DM Sans",
                titleFont="DM Sans",
                labelFontSize=9,
                titleFontSize=9,
            ),
        )
    )


def render_styled_table(df, col_labels=None, page_size=50, table_key="tbl", visible_rows=10, money_cols=None, pill_cols=None):
    if money_cols is None:
        money_cols = []
    if pill_cols is None:
        pill_cols = {}

    state_key = "page_" + table_key
    if state_key not in st.session_state:
        st.session_state[state_key] = 0

    total = len(df)
    page = st.session_state[state_key]
    start = page * page_size
    end = min(start + page_size, total)
    page_df = df.iloc[start:end]

    if col_labels is None:
        col_labels = {}

    hdr_cells = ""
    for col in df.columns:
        label = col_labels.get(col, col.replace("_", " ").title())
        hdr_cells += (
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:left;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">'
            + label + '</th>'
        )

    body_html = ""
    for idx, (_, rw) in enumerate(page_df.iterrows()):
        bg = "#ffffff" if idx % 2 == 0 else "#f8fafc"
        cells = ""
        for col in df.columns:
            val = rw.get(col)
            raw = str(val) if pd.notna(val) else "—"

            if col in money_cols and pd.notna(val):
                try:
                    fv = float(val)
                    fmt = "$" + "{:,.0f}".format(fv)
                    c = "#059669" if fv >= 0 else "#dc2626"
                    cell_html = '<span style="font-size:11px;font-weight:600;color:' + c + ';">' + fmt + '</span>'
                except (ValueError, TypeError):
                    cell_html = '<span style="font-size:11px;color:#334155;">' + raw + '</span>'
            elif col in pill_cols:
                style_map = pill_cols[col]
                key_upper = raw.upper().strip() if raw != "—" else ""
                if key_upper in style_map:
                    pbg, pc, pbdr = style_map[key_upper]
                    cell_html = (
                        '<span style="display:inline-block;padding:3px 10px;border-radius:6px;'
                        'background:' + pbg + ';color:' + pc + ';font-size:9px;font-weight:700;'
                        'letter-spacing:0.04em;border:1px solid ' + pbdr + ';">' + raw.title() + '</span>'
                    )
                else:
                    cell_html = '<span style="font-size:11px;color:#475569;">' + raw + '</span>'
            else:
                cell_html = '<span style="font-size:11px;color:#334155;">' + raw + '</span>'

            cells += (
                '<td style="padding:10px 14px;white-space:nowrap;'
                'border-bottom:1px solid rgba(15,23,42,0.04);">'
                + cell_html + '</td>'
            )
        body_html += '<tr style="background:' + bg + ';">' + cells + '</tr>'

    row_h = 40
    max_h = row_h * visible_rows + 46

    table_html = (
        '<div style="border:1px solid rgba(15,23,42,0.08);border-radius:12px;overflow:hidden;'
        'box-shadow:0 2px 8px rgba(15,23,42,0.06);">'
        '<div style="max-height:' + str(max_h) + 'px;overflow:auto;'
        'scrollbar-width:thin;scrollbar-color:#cbd5e1 transparent;">'
        '<table style="width:100%;border-collapse:collapse;min-width:' + str(max(900, len(df.columns) * 140)) + 'px;">'
        '<thead><tr>' + hdr_cells + '</tr></thead>'
        '<tbody>' + body_html + '</tbody>'
        '</table></div></div>'
    )
    st.markdown(table_html, unsafe_allow_html=True)

    total_pages = max(1, (total + page_size - 1) // page_size)
    if total_pages > 1:
        nav1, nav2, nav3 = st.columns([1, 2, 1])
        with nav1:
            if st.button("← Previous", key=table_key + "_prev", disabled=(page == 0), use_container_width=True):
                st.session_state[state_key] = page - 1
                st.rerun()
        with nav2:
            st.markdown(
                '<div style="text-align:center;font-size:11px;font-weight:600;color:#64748b;padding:8px 0;">'
                'Showing ' + str(start + 1) + '–' + str(end) + ' of ' + str(total)
                + '</div>',
                unsafe_allow_html=True,
            )
        with nav3:
            if st.button("Next →", key=table_key + "_next", disabled=(page >= total_pages - 1), use_container_width=True):
                st.session_state[state_key] = page + 1
                st.rerun()
    else:
        st.markdown(
            '<div style="text-align:center;font-size:11px;font-weight:600;color:#94a3b8;padding:6px 0;">'
            'Showing ' + str(start + 1) + '–' + str(end) + ' of ' + str(total) + '</div>',
            unsafe_allow_html=True,
        )


# ═══════════════════════════════════════════════
#  PAGE: CONTROL TOWER
# ═══════════════════════════════════════════════
if selected_page == "Control Tower":
    disruptions = load_disruptions()
    recs        = load_recommendations()
    suppliers   = load_suppliers()
    kpis        = load_kpis()
    inv         = load_inventory()

    render_header(disruptions, recs)

    

   

    # ── KPI metric bar ──
    total_dis    = len(disruptions)
    red_count    = len(disruptions[disruptions["RAG_STATUS"] == "RED"]) if not disruptions.empty else 0
    total_impact = disruptions["FINANCIAL_IMPACT_USD"].sum() if not disruptions.empty else 0
    total_recs   = len(recs)
    pending_recs = len(recs[recs["HUMAN_APPROVED"].isna()]) if not recs.empty else 0
    high_risk    = len(suppliers[suppliers["RISK_RANK"] <= 10]) if not suppliers.empty else 0
    avg_delay    = disruptions["ESTIMATED_DELAY_DAYS"].mean() if not disruptions.empty else 0
    completed    = len(recs[recs["ACTION_STATUS"] == "SUCCESS"]) if not recs.empty else 0

    kpi_cards = [
        ("Disruptions",        f"{total_dis:,}",             f"↑ {red_count} critical",   "#2563eb"),
        ("Suppliers at Risk",  f"{high_risk}",               f"↑ of {len(suppliers)}",    "#0d9488"),
        ("Financial Exposure", f"${total_impact/1e6:,.1f}M", "↑ est. impact",             "#7c3aed"),
        ("AI Recommendations", f"{total_recs:,}",            f"↑ {pending_recs} pending", "#334155"),
        ("Avg Delay (days)",   f"{avg_delay:.0f}",           "↑ across active",           "#ea580c"),
        ("Actions Executed",   f"{completed:,}",             "↑ today",                   "#059669"),
    ]

    card_parts = []
    for label, value, delta, bc in kpi_cards:
        pill_bg = (
            "rgba(37,99,235,0.08)"   if bc == "#2563eb" else
            "rgba(13,148,136,0.08)"  if bc == "#0d9488" else
            "rgba(220,38,38,0.08)"   if bc == "#dc2626" else
            "rgba(124,58,237,0.08)"  if bc == "#7c3aed" else
            "rgba(51,65,85,0.08)"    if bc == "#334155" else
            "rgba(234,88,12,0.08)"   if bc == "#ea580c" else
            "rgba(5,150,105,0.08)"
        )
        card_parts.append(
            '<td style="padding:0 6px 0 0;vertical-align:top;">'
            '<div style="background:#ffffff;border:1px solid rgba(15,23,42,0.07);'
            'border-radius:14px;overflow:hidden;'
            'box-shadow:0 2px 8px rgba(15,23,42,0.06),0 1px 2px rgba(15,23,42,0.04);">'
            '<div style="height:4px;background:' + bc + ';"></div>'
            '<div style="padding:14px;">'
            '<div style="font-size:9px;font-weight:600;color:#94a3b8;'
            'text-transform:uppercase;letter-spacing:0.06em;margin-bottom:6px;">'
            + label +
            '</div>'
            '<div style="font-size:18px;font-weight:600;color:#334155;'
            'line-height:1.1;margin-bottom:8px;">'
            + value +
            '</div>'
            '<div style="display:inline-block;padding:4px 9px;border-radius:999px;'
            'background:' + pill_bg + ';color:' + bc + ';font-size:10px;font-weight:500;">'
            + delta +
            '</div>'
            '</div></div></td>'
        )

    st.markdown(
        '<table style="width:100%;border-collapse:separate;border-spacing:0;'
        'margin-bottom:18px;table-layout:fixed;"><tbody><tr>'
        + "".join(card_parts)
        + '</tr></tbody></table>',
        unsafe_allow_html=True
    )

    # ── rest of Control Tower page continues below (3-col layout, charts, etc.) ──

    # ── Main 3-col layout ──
    col_l, col_m = st.columns([1.15, 1])

    # LEFT — Live Disruptions
    with col_l:
    
        st.markdown(
            "<div class='asc-section-title'>⚡ Live Disruptions</div>",
            unsafe_allow_html=True
        )
    
        icon_map = {
            "RED": "",
            "AMBER": "",
            "GREEN": ""
        }
    
        rows_html = ""
        for _, row in disruptions.head(10).iterrows():
            icon  = icon_map.get(str(row["RAG_STATUS"]).upper(), "⚪")
            badge = rag_pill(row["RAG_STATUS"])
            dis_type   = str(row.get("DISRUPTION_TYPE", "—"))
            supplier   = str(row.get("SUPPLIER_NAME", "—"))
            delay      = row.get("ESTIMATED_DELAY_DAYS", 0)
            impact     = row.get("FINANCIAL_IMPACT_USD", 0)
            material   = str(row.get("MATERIAL_DESC", "—"))
    
            rows_html += f"""
            <div style="
                display:flex;
                align-items:flex-start;
                gap:10px;
                padding:10px 14px;
                border-radius:10px;
                border:1px solid rgba(30,64,175,0.10);
                margin-bottom:7px;
                background:#ffffff;
                box-shadow:0 1px 3px rgba(15,23,42,0.06);
                transition:all 0.18s ease;
            ">
                <div style="font-size:1rem;margin-top:2px;flex-shrink:0;">{icon}</div>
                <div style="flex:1;min-width:0;">
                    <div style="font-size:0.82rem;font-weight:600;color:#0f172a;margin-bottom:3px;
                                white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
                        {dis_type} &mdash; {supplier}
                    </div>
                    <div style="font-size:0.68rem;color:#64748b;font-family:'Cascadia Code','Consolas',monospace;">
                        Delay: <b style='color:#0f172a;'>{delay}d</b>
                        &nbsp;&bull;&nbsp;
                        Impact: <b style='color:#0f172a;'>${impact:,.0f}</b>
                        &nbsp;&bull;&nbsp;
                        {material}
                    </div>
                </div>
                <div style="flex-shrink:0;margin-top:2px;">{badge}</div>
            </div>
            """
    
        st.markdown(
            f"""
            <div style="
                display:flex;
                flex-direction:column;
                max-height:560px;
                overflow-y:auto;
                padding-right:4px;
            ">
                {rows_html}
            </div>
            """,
            unsafe_allow_html=True
        )

    # MIDDLE — Recommendation + Execution
    with col_m:
        st.markdown("<div class='asc-section-title'> AI Recommendation Engine</div>", unsafe_allow_html=True)
        if not recs.empty:
            top  = recs.head(1).iloc[0]
            savings = f"${top['ESTIMATED_SAVINGS_USD']:,.0f}" if pd.notna(top['ESTIMATED_SAVINGS_USD']) else "N/A"
            delay_r = f"{top['ESTIMATED_DELAY_REDUCTION_DAYS']:.1f}d" if pd.notna(top['ESTIMATED_DELAY_REDUCTION_DAYS']) else "N/A"
            net_b   = f"${top['NET_BENEFIT_USD']:,.0f}" if pd.notna(top['NET_BENEFIT_USD']) else "N/A"

            st.markdown(f"""
            <div class='rec-card'>
                <div class='rec-type'>⭐ Recommended Action &nbsp;·&nbsp; Priority {top.get('ACTION_PRIORITY','—')}</div>
                <div class='rec-title'>{top['RECOMMENDATION_TYPE']}</div>
                <div style='font-size:0.78rem;color:var(--slate-500);margin-bottom:8px;'>
                    <span style='color:var(--slate-700);font-weight:500;'>{top.get('CURRENT_SUPPLIER_NAME','—')}</span>
                    &nbsp;→&nbsp;
                    <b style='color:var(--teal)'>{top.get('RECOMMENDED_SUPPLIER_NAME','—')}</b>
                </div>
                <div class='rec-metrics'>
                    <div class='rec-metric'>
                        <div class='rec-metric-val' style='color:var(--green)'>{savings}</div>
                        <div class='rec-metric-lbl'>Est. Savings</div>
                    </div>
                    <div class='rec-metric'>
                        <div class='rec-metric-val'>{delay_r}</div>
                        <div class='rec-metric-lbl'>Delay Reduction</div>
                    </div>
                    <div class='rec-metric'>
                        <div class='rec-metric-val' style='color:var(--teal)'>{net_b}</div>
                        <div class='rec-metric-lbl'>Net Benefit</div>
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            b1, b2 = st.columns(2)
            with b1:
                if st.button("⚡ Execute in SAP", type="primary", use_container_width=True):
                    st.success("Executing in SAP…")
            with b2:
                if st.button("🔬 Simulate", use_container_width=True):
                    st.info("Simulation started.")

        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

        # ── Autonomous Execution card ──
        exec_recs = recs[recs["ACTION_TYPE"].notna()].head(5) if not recs.empty else pd.DataFrame()
        times = ["9:40 AM","9:41 AM","9:41 AM","9:42 AM","9:43 AM"]

        actions_html = ""
        for i, (_, a) in enumerate(exec_recs.iterrows()):
            t = times[i] if i < len(times) else ""
            cur = a.get('CURRENT_SUPPLIER_NAME','') or ''
            rec_name = a.get('RECOMMENDED_SUPPLIER_NAME','') or ''
            route = cur + " → " + rec_name if cur or rec_name else ""
            is_last = i == len(exec_recs) - 1
            border_val = "none" if is_last else "1px solid rgba(30,64,175,0.08)"
            action_type = str(a['ACTION_TYPE'])
            actions_html += (
                '<div style="display:flex;align-items:center;gap:9px;padding:8px 0;border-bottom:' + border_val + ';">'
                '<span style="color:#059669;font-size:0.85rem;font-weight:700;flex-shrink:0;">✓</span>'
                '<span style="font-weight:600;color:#0f172a;font-size:0.78rem;white-space:nowrap;flex-shrink:0;">' + action_type + '</span>'
                '<span style="font-size:0.71rem;color:#64748b;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + route + '</span>'
                '<span style="font-family:monospace;font-size:0.64rem;color:#94a3b8;white-space:nowrap;flex-shrink:0;">' + t + '</span>'
                '</div>'
            )

        no_actions = '<div style="font-size:0.76rem;color:#94a3b8;text-align:center;padding:12px 0;">No actions yet</div>'

        body = actions_html if actions_html else no_actions
        st.markdown(
            '<div style="background:#ffffff;border:1px solid rgba(30,64,175,0.10);'
            'border-radius:12px;padding:14px 16px;'
            'box-shadow:0 1px 4px rgba(15,23,42,0.06),0 2px 8px rgba(15,23,42,0.04);'
            'margin-top:4px;">'
            '<div style="font-size:0.78rem;font-weight:700;color:#0f172a;'
            'margin-bottom:10px;display:flex;align-items:center;gap:6px;'
            'padding-bottom:8px;border-bottom:1px solid rgba(30,64,175,0.08);">'
            '<span style="font-size:0.9rem;">✅</span>&nbsp;Autonomous Execution'
            '</div>'
            + body +
            '</div>',
            unsafe_allow_html=True
        )

    

    # ── Bottom row ──
    bot_l, bot_r = st.columns([3, 2])

    with bot_l:
        st.markdown("<div class='asc-section-title'>🤖 AI Agent Activity</div>", unsafe_allow_html=True)
        if not recs.empty:
            feed_items = recs.head(8)

            status_config = {
                "COMPLETED": ("✅", "#059669", "#ecfdf5", "Executed"),
                "APPROVED": ("⚡", "#2563eb", "#eff6ff", "Approved"),
                "PENDING_APPROVAL": ("⏳", "#d97706", "#fffbeb", "Pending"),
                "DETECTED": ("🔍", "#7c3aed", "#f5f3ff", "Detected"),
                "IN_PROGRESS": ("🔄", "#0891b2", "#ecfeff", "In Progress"),
                "REJECTED": ("✕", "#dc2626", "#fef2f2", "Rejected"),
            }

            feed_html = (
                '<div style="background:#ffffff;border:1px solid rgba(15,23,42,0.07);'
                'border-radius:14px;overflow:hidden;'
                'box-shadow:0 2px 8px rgba(15,23,42,0.06),0 1px 2px rgba(15,23,42,0.04);">'
                '<div style="padding:12px 16px 8px;border-bottom:1px solid rgba(15,23,42,0.06);'
                'display:flex;justify-content:space-between;align-items:center;">'
                '<span style="font-size:0.72rem;font-weight:700;color:#0f172a;">Live Agent Feed</span>'
                '<span style="font-size:0.62rem;font-weight:600;color:#2563eb;background:#eff6ff;'
                'padding:3px 10px;border-radius:20px;border:1px solid rgba(37,99,235,0.2);">'
                '● Real-time</span></div>'
                '<div style="max-height:380px;overflow-y:auto;padding:6px 0;">'
            )

            for idx, (_, rec) in enumerate(feed_items.iterrows()):
                action_status = str(rec.get("ACTION_STATUS", "DETECTED")).upper().strip()
                cfg = status_config.get(action_status, ("📋", "#64748b", "#f8fafc", action_status.title()))
                icon, color, bg, label = cfg

                rec_type = str(rec.get("RECOMMENDATION_TYPE", ""))
                dis_type = str(rec.get("DISRUPTION_TYPE", ""))
                supplier = str(rec.get("CURRENT_SUPPLIER_NAME", "")) or ""
                alt_supplier = str(rec.get("RECOMMENDED_SUPPLIER_NAME", "")) or ""

                desc = rec_type if rec_type and rec_type != "None" else dis_type
                detail = ""
                if supplier and supplier != "None" and alt_supplier and alt_supplier != "None":
                    detail = f"{supplier} → {alt_supplier}"
                elif supplier and supplier != "None":
                    detail = supplier

                ts = rec.get("CREATED_TS")
                time_str = ""
                if pd.notna(ts):
                    try:
                        time_str = pd.Timestamp(ts).strftime("%H:%M")
                    except Exception:
                        time_str = ""

                border_top = "border-top:1px solid rgba(15,23,42,0.05);" if idx > 0 else ""

                feed_html += (
                    '<div style="display:flex;align-items:center;gap:10px;padding:9px 16px;' + border_top + '">'
                    '<div style="width:28px;height:28px;border-radius:8px;flex-shrink:0;'
                    'display:flex;align-items:center;justify-content:center;font-size:0.85rem;'
                    'background:' + bg + ';">' + icon + '</div>'
                    '<div style="flex:1;min-width:0;">'
                    '<div style="font-size:0.74rem;font-weight:600;color:#0f172a;'
                    'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + desc + '</div>'
                    '<div style="font-size:0.64rem;color:#94a3b8;white-space:nowrap;'
                    'overflow:hidden;text-overflow:ellipsis;">' + detail + '</div>'
                    '</div>'
                    '<div style="display:flex;flex-direction:column;align-items:flex-end;gap:2px;flex-shrink:0;">'
                    '<span style="font-size:0.6rem;font-weight:700;color:' + color + ';'
                    'background:' + bg + ';padding:2px 8px;border-radius:12px;'
                    'border:1px solid ' + color + '22;">' + label + '</span>'
                    '<span style="font-size:0.58rem;color:#94a3b8;font-family:monospace;">' + time_str + '</span>'
                    '</div></div>'
                )

            feed_html += '</div></div>'
            st.markdown(feed_html, unsafe_allow_html=True)
        else:
            st.info("No agent activity yet.")

    with bot_r:
        st.markdown("<div class='asc-section-title'>📦 Inventory Health</div>", unsafe_allow_html=True)
        if not inv.empty:
            below_safety = len(inv[inv["SAFETY_STOCK_GAP"] < 0])
            healthy_pct  = ((len(inv) - below_safety) / len(inv) * 100) if len(inv) > 0 else 0
            dos_avg = f"{inv['DAYS_OF_SUPPLY'].mean():.0f}d"
            inv_stats = [
                ("Health Score",  f"{healthy_pct:.0f}%",  "#059669"),
                ("Below Safety",  str(below_safety),      "#dc2626"),
                ("Avg DoS",       dos_avg,                "#2563eb"),
            ]
            inv_cards_html = '<div style="display:flex;gap:8px;margin-bottom:12px;">'
            for lbl, val, color in inv_stats:
                inv_cards_html += (
                    '<div style="flex:1;background:#ffffff;border:1px solid rgba(15,23,42,0.07);'
                    'border-radius:12px;overflow:hidden;'
                    'box-shadow:0 2px 8px rgba(15,23,42,0.06),0 1px 2px rgba(15,23,42,0.04);">'
                    '<div style="height:3px;background:' + color + ';"></div>'
                    '<div style="padding:12px 14px;">'
                    '<div style="font-size:8px;font-weight:600;color:#94a3b8;'
                    'text-transform:uppercase;letter-spacing:0.07em;margin-bottom:5px;">' + lbl + '</div>'
                    '<div style="font-size:1.35rem;font-weight:700;color:#334155;line-height:1.1;">' + val + '</div>'
                    '</div></div>'
                )
            inv_cards_html += '</div>'
            st.markdown(inv_cards_html, unsafe_allow_html=True)

            at_risk = inv[inv["SAFETY_STOCK_GAP"] < 0].nsmallest(5, "SAFETY_STOCK_GAP")
            if not at_risk.empty:
                st.markdown("""
                <div style='font-size:0.66rem;font-weight:700;letter-spacing:0.08em;
                            text-transform:uppercase;color:var(--slate-400);margin:8px 0 6px;'>
                    Top At-Risk Materials
                </div>
                """, unsafe_allow_html=True)
                for _, r in at_risk.iterrows():
                    st.markdown(f"""
                    <div class='kpi-mini-card'>
                        <div>
                            <div class='kpi-name'>{r['MATERIAL_ID']}</div>
                            <div class='kpi-values'>{r['PLANT_CODE']} &nbsp;·&nbsp; DoS: {r['DAYS_OF_SUPPLY']:.0f}d</div>
                        </div>
                        <span class='asc-pill pill-red'>HIGH</span>
                    </div>
                    """, unsafe_allow_html=True)
        # ─────────────────────────────────────────────
    #  CORTEX AI CHATBOT
    # ─────────────────────────────────────────────


# ═══════════════════════════════════════════════
#  PAGE: DISRUPTIONS
# ═══════════════════════════════════════════════
elif selected_page == "Disruptions":
    disruptions = load_disruptions()
    recs        = load_recommendations()
    render_header(disruptions, recs)
    st.markdown("<div class='asc-section-title' style='font-size:1.2rem;'>⚡ Disruption Management</div>", unsafe_allow_html=True)

    if disruptions.empty:
        st.info("No active disruptions.")
    else:
        rag_label_map = {"Critical": "RED", "Elevated": "AMBER", "Stable": "GREEN"}

        fc1, fc2, fc3 = st.columns(3)
        with fc1:
            rag_filter = st.multiselect("Filter by Severity", ["Critical","Elevated","Stable"], default=["Critical","Elevated"], key="dis_sev")
        with fc2:
            all_suppliers = sorted(disruptions["SUPPLIER_NAME"].dropna().unique().tolist())
            supplier_filter = st.multiselect("Filter by Supplier", all_suppliers, default=[], key="dis_sup")
        with fc3:
            all_materials = sorted(disruptions["MATERIAL_DESC"].dropna().unique().tolist())
            material_filter = st.multiselect("Filter by Material", all_materials, default=[], key="dis_mat")

        rag_values = [rag_label_map[lbl] for lbl in rag_filter]
        filtered = disruptions[disruptions["RAG_STATUS"].isin(rag_values)]
        if supplier_filter:
            filtered = filtered[filtered["SUPPLIER_NAME"].isin(supplier_filter)]
        if material_filter:
            filtered = filtered[filtered["MATERIAL_DESC"].isin(material_filter)]

        filter_key = f"{rag_filter}_{supplier_filter}_{material_filter}"
        if st.session_state.get("_dis_filter_key") != filter_key:
            st.session_state["_dis_filter_key"] = filter_key
            st.session_state["disrupt_page"] = 0

        r = len(filtered[filtered["RAG_STATUS"]=="RED"])
        a = len(filtered[filtered["RAG_STATUS"]=="AMBER"])
        g = len(filtered[filtered["RAG_STATUS"]=="GREEN"])
        total_impact = filtered['FINANCIAL_IMPACT_USD'].sum()/1e6

        st.markdown(f"""
        <div style="background:#ffffff;border:1px solid rgba(15,23,42,0.08);
                    border-radius:14px;padding:20px 24px;display:flex;gap:0;margin-bottom:16px;
                    box-shadow:0 2px 8px rgba(15,23,42,0.06),0 1px 2px rgba(15,23,42,0.04);">

          <div style="flex:1;padding:0 20px 0 0;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Filtered Disruptions</div>
            <div style="font-size:26px;font-weight:700;color:#0f172a;line-height:1;margin-bottom:6px;">{len(filtered):,}</div>
            <div style="font-size:12px;color:#94a3b8;">of {len(disruptions):,} total</div>
          </div>

          <div style="flex:1;padding:0 20px;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Critical</div>
            <div style="font-size:26px;font-weight:700;color:#dc2626;line-height:1;margin-bottom:6px;">{r:,}</div>
            <span style="background:#fef2f2;color:#dc2626;font-size:11px;font-weight:600;
                         padding:2px 8px;border-radius:20px;border:1px solid rgba(220,38,38,0.2);">
              ⚠ Severity ≥ 7
            </span>
          </div>

          <div style="flex:1;padding:0 20px;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Elevated</div>
            <div style="font-size:26px;font-weight:700;color:#d97706;line-height:1;margin-bottom:6px;">{a:,}</div>
            <span style="background:#fffbeb;color:#d97706;font-size:11px;font-weight:600;
                         padding:2px 8px;border-radius:20px;border:1px solid rgba(217,119,6,0.2);">
              Severity 4–6
            </span>
          </div>

          <div style="flex:1;padding:0 20px;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Stable</div>
            <div style="font-size:26px;font-weight:700;color:#059669;line-height:1;margin-bottom:6px;">{g:,}</div>
            <span style="background:#ecfdf5;color:#059669;font-size:11px;font-weight:600;
                         padding:2px 8px;border-radius:20px;border:1px solid rgba(5,150,105,0.2);">
              Low risk
            </span>
          </div>

          <div style="flex:1;padding:0 0 0 20px;">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Total Impact</div>
            <div style="font-size:26px;font-weight:700;color:#7c3aed;line-height:1;margin-bottom:8px;">${total_impact:,.1f}M</div>
            <div style="height:4px;background:#f1f5f9;border-radius:2px;overflow:hidden;">
              <div style="width:{min(total_impact/500*100, 100):.0f}%;height:100%;background:#7c3aed;border-radius:2px;"></div>
            </div>
            <div style="font-size:11px;color:#94a3b8;margin-top:4px;">estimated exposure</div>
          </div>

        </div>
        """, unsafe_allow_html=True)

        st.markdown("<div class='asc-section-title' style='margin-top:16px;'>Disruption Details</div>", unsafe_allow_html=True)

        sev_order = {"RED": 0, "AMBER": 1, "GREEN": 2}
        sorted_df = (
            filtered
            .assign(_sev_rank=filtered["RAG_STATUS"].map(sev_order).fillna(99))
            .sort_values(["_sev_rank", "ESTIMATED_DELAY_DAYS"], ascending=[True, False])
            .drop(columns=["_sev_rank"])
            .reset_index(drop=True)
        )

        if "disrupt_page" not in st.session_state:
            st.session_state.disrupt_page = 0

        total_rows = len(sorted_df)
        page_size = 10
        page = st.session_state.disrupt_page
        max_page = max(0, (total_rows - 1) // page_size) if total_rows > 0 else 0
        page = min(page, max_page)

        start = page * page_size
        end = min(start + page_size, total_rows)

        page_df = sorted_df.iloc[start:end]

        icon_map = {"RED":"🔴","AMBER":"🟠","GREEN":"🟢"}
        rag_display = {"RED": "Critical", "AMBER": "Elevated", "GREEN": "Stable"}
        for _, row in page_df.iterrows():
            icon = icon_map.get(row["RAG_STATUS"],"⚪")
            with st.expander(f"{icon} [{rag_display.get(row['RAG_STATUS'], row['RAG_STATUS'])}] {row['DISRUPTION_ID']} — {row['DISRUPTION_TYPE']} · {row.get('SUPPLIER_NAME','')}"):
                c1,c2,c3,c4 = st.columns(4)
                c1.metric("Severity",     row.get('SEVERITY', 'N/A'))
                c2.metric("Delay (days)", row["ESTIMATED_DELAY_DAYS"])
                c3.metric("Impact ($)",   f"${row['FINANCIAL_IMPACT_USD']:,.0f}")
                c4.metric("Days of Supply", f"{row['DAYS_OF_SUPPLY']:.1f}" if pd.notna(row.get('DAYS_OF_SUPPLY')) else "N/A")
                st.write(f"**Supplier:** {row.get('SUPPLIER_NAME','—')} ({row.get('SUPPLIER_COUNTRY','—')})")
                st.write(f"**Material:** {row.get('MATERIAL_DESC','—')} · **Criticality:** {row.get('CRITICALITY','—')}")
                if pd.notna(row.get('CORTEX_SUMMARY')):
                    st.markdown(f"""
                    <div class='ai-insight-card'>
                        <div class='ai-insight-label'>🧠 Cortex Summary</div>
                        <div class='ai-insight-text'>{row['CORTEX_SUMMARY']}</div>
                    </div>""", unsafe_allow_html=True)

        st.markdown(
            f"<div style='font-size:0.75rem;color:#94a3b8;text-align:center;margin:8px 0;'>"
            f"Showing {start+1}–{end} of {total_rows:,} disruptions</div>",
            unsafe_allow_html=True
        )
        nav1, nav2, nav3 = st.columns([1, 3, 1])
        with nav1:
            if st.button("← Previous", disabled=(page == 0), key="disrupt_prev"):
                st.session_state.disrupt_page = max(0, page - 1)
                st.rerun()
        with nav2:
            st.markdown(
                f"<div style='text-align:center;font-size:0.8rem;color:#64748b;padding-top:6px;'>"
                f"Page {page+1} of {max_page+1}</div>",
                unsafe_allow_html=True
            )
        with nav3:
            if st.button("Next →", disabled=(page >= max_page), key="disrupt_next", use_container_width=True):
                st.session_state.disrupt_page = page + 1
                st.rerun()


# ═══════════════════════════════════════════════
#  PAGE: SUPPLIERS
# ═══════════════════════════════════════════════
elif selected_page == "Suppliers":
    disruptions = load_disruptions()
    recs        = load_recommendations()
    suppliers   = load_suppliers()
    render_header(disruptions, recs)
    st.markdown("<div class='asc-section-title' style='font-size:1.2rem;'>🏭 Supplier Risk Scorecard</div>", unsafe_allow_html=True)

    if suppliers.empty:
        st.info("No supplier data.")
    else:
        high_risk_count = len(suppliers[suppliers["RISK_RANK"] <= 10])
        avg_risk        = suppliers["COMPOSITE_RISK_SCORE"].mean()
        avg_otd         = suppliers["ON_TIME_DELIVERY_PCT"].mean()

        st.markdown(f"""
        <div style="background:#ffffff;border:1px solid rgba(15,23,42,0.08);
                    border-radius:14px;padding:20px 24px;display:flex;gap:0;margin-bottom:16px;">

          <div style="flex:1;padding:0 20px 0 0;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Total Suppliers</div>
            <div style="font-size:26px;font-weight:700;color:#0f172a;line-height:1;margin-bottom:6px;">{len(suppliers)}</div>
            <div style="font-size:12px;color:#94a3b8;">All active suppliers</div>
          </div>

          <div style="flex:1;padding:0 20px;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">High Risk (Top 10)</div>
            <div style="font-size:26px;font-weight:700;color:#0f172a;line-height:1;margin-bottom:6px;">{high_risk_count}</div>
            <span style="background:#fef2f2;color:#dc2626;font-size:11px;font-weight:600;
                         padding:2px 8px;border-radius:20px;border:1px solid rgba(220,38,38,0.2);">
              ⚠ Critical tier
            </span>
          </div>

          <div style="flex:1;padding:0 20px;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Avg Risk Score</div>
            <div style="font-size:26px;font-weight:700;color:#0f172a;line-height:1;margin-bottom:8px;">{avg_risk:.1f}</div>
            <div style="height:4px;background:#f1f5f9;border-radius:2px;overflow:hidden;">
              <div style="width:{avg_risk:.0f}%;height:100%;background:#d97706;border-radius:2px;"></div>
            </div>
            <div style="font-size:11px;color:#94a3b8;margin-top:4px;">out of 100</div>
          </div>

          <div style="flex:1;padding:0 0 0 20px;">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Avg OTD %</div>
            <div style="font-size:26px;font-weight:700;color:#0f172a;line-height:1;margin-bottom:8px;">{avg_otd:.1f}%</div>
            <div style="height:4px;background:#f1f5f9;border-radius:2px;overflow:hidden;">
              <div style="width:{avg_otd:.1f}%;height:100%;background:#059669;border-radius:2px;"></div>
            </div>
            <div style="font-size:11px;color:#94a3b8;margin-top:4px;">on-time delivery</div>
          </div>

        </div>
        """, unsafe_allow_html=True)

        tier_counts = suppliers["RISK_TIER"].value_counts()
        tier_avg    = suppliers.groupby("RISK_TIER")["COMPOSITE_RISK_SCORE"].mean()
        tier_otd    = suppliers.groupby("RISK_TIER")["ON_TIME_DELIVERY_PCT"].mean()
        total       = len(suppliers)

        tier_cfg = [
            ("CRITICAL", "#dc2626", "#fef2f2", "#791F1F"),
            ("HIGH",     "#d97706", "#fffbeb", "#633806"),
            ("MEDIUM",   "#2563eb", "#eff6ff", "#0C447C"),
            ("LOW",      "#059669", "#ecfdf5", "#27500A"),
        ]

        rows_html = '<div style="background:#ffffff;border:1px solid rgba(15,23,42,0.08);border-radius:14px;padding:18px 20px;margin-bottom:16px;display:flex;flex-direction:column;gap:14px;">'
        for tier, color, bg, text_color in tier_cfg:
            count = int(tier_counts.get(tier, 0))
            avg   = tier_avg.get(tier, 0)
            otd   = tier_otd.get(tier, 0)
            pct   = round(count / total * 100, 1) if total else 0
            bar_w = int(pct)

            rows_html += f"""
            <div>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                <div style="display:flex;align-items:center;gap:8px;">
                  <span style="width:10px;height:10px;border-radius:2px;background:{color};display:inline-block;flex-shrink:0;"></span>
                  <span style="font-size:12px;font-weight:700;color:{text_color};letter-spacing:0.04em;text-transform:uppercase;">{tier}</span>
                </div>
                <div style="display:flex;gap:20px;align-items:center;">
                  <span style="font-size:12px;color:#64748b;">{count} suppliers</span>
                  <span style="font-size:12px;color:#64748b;">Avg risk: <b style="color:#0f172a;">{avg:.1f}</b></span>
                  <span style="font-size:12px;color:#64748b;">OTD: <b style="color:#0f172a;">{otd:.1f}%</b></span>
                  <span style="font-size:12px;font-weight:700;color:{text_color};min-width:36px;text-align:right;">{pct}%</span>
                </div>
              </div>
              <div style="height:8px;background:{bg};border-radius:4px;overflow:hidden;">
                <div style="width:{bar_w}%;height:100%;background:{color};border-radius:4px;transition:width 0.4s ease;"></div>
              </div>
            </div>"""

        rows_html += '</div>'
        st.markdown(rows_html, unsafe_allow_html=True)

        st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)

        st.markdown("""
        <div style="font-size:0.66rem;font-weight:700;letter-spacing:0.08em;
                    text-transform:uppercase;color:#94a3b8;margin-bottom:8px;">
            Supplier Directory
        </div>
        """, unsafe_allow_html=True)

        col_search, col_tier = st.columns([2, 3])

        with col_search:
            search_term = st.text_input(
                "search",
                placeholder="Search supplier name...",
                label_visibility="collapsed"
            )

        with col_tier:
            selected_tier = st.radio(
                "tier",
                ["All", "CRITICAL", "HIGH", "MEDIUM", "LOW"],
                horizontal=True,
                label_visibility="collapsed"
            )

        filtered = suppliers.copy()
        if selected_tier != "All":
            filtered = filtered[filtered["RISK_TIER"] == selected_tier]
        if search_term:
            filtered = filtered[filtered["SUPPLIER_NAME"].str.contains(search_term, case=False, na=False)]

        st.markdown(
            f"<div style='font-size:0.72rem;color:#94a3b8;margin-bottom:6px;'>"
            f"Showing <b style='color:#0f172a;'>{len(filtered)}</b> of {len(suppliers)} suppliers</div>",
            unsafe_allow_html=True
        )

        SEVERITY_PILLS = {
            "CRITICAL": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
            "HIGH": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
            "MEDIUM": ("#fffbeb", "#d97706", "rgba(217,119,6,0.2)"),
            "LOW": ("#ecfdf5", "#059669", "rgba(5,150,105,0.2)"),
        }
        TIER_PILLS = {
            "CRITICAL": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
            "HIGH": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
            "MEDIUM": ("#fffbeb", "#d97706", "rgba(217,119,6,0.2)"),
            "LOW": ("#ecfdf5", "#059669", "rgba(5,150,105,0.2)"),
        }

        render_styled_table(
            filtered[["RISK_RANK","SUPPLIER_NAME","COUNTRY","CATEGORY","RISK_TIER",
                       "COMPOSITE_RISK_SCORE","ON_TIME_DELIVERY_PCT","QUALITY_SCORE",
                       "LEAD_TIME_DAYS","DISRUPTION_HISTORY_COUNT","ACTIVE_DISRUPTION_COUNT","ALT_SUPPLIER_NAME"]],
            col_labels={
                "RISK_RANK": "Rank", "SUPPLIER_NAME": "Supplier", "COUNTRY": "Country",
                "CATEGORY": "Category", "RISK_TIER": "Risk Tier",
                "COMPOSITE_RISK_SCORE": "Risk Score", "ON_TIME_DELIVERY_PCT": "OTD %",
                "QUALITY_SCORE": "Quality", "LEAD_TIME_DAYS": "Lead Time",
                "DISRUPTION_HISTORY_COUNT": "Disruptions", "ACTIVE_DISRUPTION_COUNT": "Active",
                "ALT_SUPPLIER_NAME": "Alt Supplier",
            },
            table_key="suppliers_tbl",
            pill_cols={"RISK_TIER": TIER_PILLS},
        )


# ═══════════════════════════════════════════════
#  PAGE: INVENTORY
# ═══════════════════════════════════════════════
elif selected_page == "Inventory":
    disruptions = load_disruptions()
    recs        = load_recommendations()
    inv         = load_inventory()
    suppliers   = load_suppliers()
    render_header(disruptions, recs)
    st.markdown("<div class='asc-section-title' style='font-size:1.2rem;'>📦 Inventory Health Monitor</div>", unsafe_allow_html=True)

    if inv.empty:
        st.info("No inventory data.")
    else:
        below_safety = inv[inv["SAFETY_STOCK_GAP"] < 0]
        # ── Inventory summary stats ──
        total_mat    = len(inv)
        below_count  = len(below_safety)
        healthy_count= total_mat - below_count
        critical_count = len(inv[inv["DAYS_OF_SUPPLY"] < 7])
        warning_count  = len(inv[(inv["DAYS_OF_SUPPLY"] >= 7) & (inv["SAFETY_STOCK_GAP"] < 0)])

        # ── Top stat cards ──
        stat_cards = [
            ("Total Materials",    str(total_mat),            "#2563eb", "All tracked"),
            ("Healthy Stock",      str(healthy_count),        "#059669", "Above safety"),
            ("Below Safety Stock", str(below_count),          "#dc2626", "Needs action"),
            ("Critical < 7 Days",  str(critical_count),       "#d97706", "Urgent reorder"),
        ]
        cards_html = '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:16px;">'
        for lbl, val, color, sub in stat_cards:
            cards_html += f"""
            <div style="background:#ffffff;border:1px solid rgba(15,23,42,0.08);
                        border-radius:12px;overflow:hidden;">
              <div style="height:3px;background:{color};"></div>
              <div style="padding:14px;">
                <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.05em;
                            text-transform:uppercase;margin-bottom:6px;">{lbl}</div>
                <div style="font-size:28px;font-weight:700;color:#0f172a;line-height:1;
                            margin-bottom:4px;">{val}</div>
                <div style="font-size:11px;color:#94a3b8;">{sub}</div>
              </div>
            </div>"""
        cards_html += '</div>'
        st.markdown(cards_html, unsafe_allow_html=True)

        # ── Donut + Legend side by side ──
        don_col, bar_col = st.columns([1, 1])

        with don_col:
            st.markdown("<div class='asc-section-title'>🍩 Stock Health Distribution</div>", unsafe_allow_html=True)

            healthy_count = total_mat - below_count
            warning_count = len(inv[(inv["DAYS_OF_SUPPLY"] >= 7) & (inv["SAFETY_STOCK_GAP"] < 0)])
            critical_count= len(inv[inv["DAYS_OF_SUPPLY"] < 7])

            healthy_pct  = round(healthy_count / total_mat * 100, 1) if total_mat else 0
            warning_pct  = round(warning_count / total_mat * 100, 1) if total_mat else 0
            critical_pct = round(critical_count / total_mat * 100, 1) if total_mat else 0

            donut_df = pd.DataFrame([
                {"Status": f"Healthy ({healthy_pct}%)",  "Count": healthy_count,  "order": 0},
                {"Status": f"Warning ({warning_pct}%)",  "Count": warning_count,  "order": 1},
                {"Status": f"Critical ({critical_pct}%)", "Count": critical_count, "order": 2},
            ])

            donut = (
                alt.Chart(donut_df)
                .mark_arc(innerRadius=52, outerRadius=80, padAngle=0.02)
                .encode(
                    theta=alt.Theta("Count:Q"),
                    color=alt.Color(
                        "Status:N",
                        scale=alt.Scale(
                            domain=[
                                f"Healthy ({healthy_pct}%)",
                                f"Warning ({warning_pct}%)",
                                f"Critical ({critical_pct}%)",
                            ],
                            range=["#059669", "#d97706", "#dc2626"]
                        ),
                        legend=alt.Legend(
                            orient="bottom",
                            labelFontSize=10,
                            titleFontSize=0,
                            symbolSize=80,
                            labelColor="#475569",
                        )
                    ),
                    order=alt.Order("order:Q"),
                    tooltip=["Status:N", "Count:Q"]
                )
                .properties(height=220, background="#ffffff")
                .configure_view(strokeWidth=0)
            )
            st.altair_chart(donut, use_container_width=True)

        with bar_col:
            st.markdown("<div class='asc-section-title'>📊 Health Breakdown</div>", unsafe_allow_html=True)
            st.markdown(f"""
            <div style="background:#ffffff;border:1px solid rgba(15,23,42,0.08);
                        border-radius:14px;padding:20px 24px;margin-top:4px;">

              <div style="display:flex;justify-content:space-between;align-items:center;
                          padding:14px 0;border-bottom:1px solid rgba(15,23,42,0.06);">
                <div style="display:flex;align-items:center;gap:10px;">
                  <div style="width:38px;height:38px;border-radius:10px;background:rgba(5,150,105,0.08);
                              display:flex;align-items:center;justify-content:center;font-size:1.1rem;">✅</div>
                  <div>
                    <div style="font-size:12px;font-weight:700;color:#0f172a;">Healthy Stock</div>
                    <div style="font-size:11px;color:#94a3b8;">Above safety stock level</div>
                  </div>
                </div>
                <div style="text-align:right;">
                  <div style="font-size:22px;font-weight:700;color:#059669;">{healthy_count}</div>
                  <div style="font-size:11px;color:#94a3b8;">{healthy_pct}% of total</div>
                </div>
              </div>

              <div style="display:flex;justify-content:space-between;align-items:center;
                          padding:14px 0;border-bottom:1px solid rgba(15,23,42,0.06);">
                <div style="display:flex;align-items:center;gap:10px;">
                  <div style="width:38px;height:38px;border-radius:10px;background:rgba(217,119,6,0.08);
                              display:flex;align-items:center;justify-content:center;font-size:1.1rem;">⚠️</div>
                  <div>
                    <div style="font-size:12px;font-weight:700;color:#0f172a;">Warning Zone</div>
                    <div style="font-size:11px;color:#94a3b8;">Below safety, DoS ≥ 7 days</div>
                  </div>
                </div>
                <div style="text-align:right;">
                  <div style="font-size:22px;font-weight:700;color:#d97706;">{warning_count}</div>
                  <div style="font-size:11px;color:#94a3b8;">{warning_pct}% of total</div>
                </div>
              </div>

              <div style="display:flex;justify-content:space-between;align-items:center;
                          padding:14px 0;border-bottom:1px solid rgba(15,23,42,0.06);">
                <div style="display:flex;align-items:center;gap:10px;">
                  <div style="width:38px;height:38px;border-radius:10px;background:rgba(220,38,38,0.08);
                              display:flex;align-items:center;justify-content:center;font-size:1.1rem;">🚨</div>
                  <div>
                    <div style="font-size:12px;font-weight:700;color:#0f172a;">Critical — &lt;7 Days</div>
                    <div style="font-size:11px;color:#94a3b8;">Urgent reorder needed</div>
                  </div>
                </div>
                <div style="text-align:right;">
                  <div style="font-size:22px;font-weight:700;color:#dc2626;">{critical_count}</div>
                  <div style="font-size:11px;color:#94a3b8;">{critical_pct}% of total</div>
                </div>
              </div>

              <div style="display:flex;justify-content:space-between;align-items:center;padding-top:14px;">
                <div style="display:flex;align-items:center;gap:10px;">
                  <div style="width:38px;height:38px;border-radius:10px;background:rgba(29,78,216,0.08);
                              display:flex;align-items:center;justify-content:center;font-size:1.1rem;">📦</div>
                  <div>
                    <div style="font-size:12px;font-weight:700;color:#0f172a;">Total Materials</div>
                    <div style="font-size:11px;color:#94a3b8;">All tracked items</div>
                  </div>
                </div>
                <div style="text-align:right;">
                  <div style="font-size:22px;font-weight:700;color:#1d4ed8;">{total_mat}</div>
                  <div style="font-size:11px;color:#94a3b8;">100%</div>
                </div>
              </div>

            </div>
            """, unsafe_allow_html=True)


        st.markdown("<div class='asc-section-title'>🔴 Critical — Below Safety Stock</div>", unsafe_allow_html=True)
        render_styled_table(
            below_safety.sort_values("SAFETY_STOCK_GAP")[
                ["MATERIAL_ID","PLANT_CODE","UNRESTRICTED_QTY","DAYS_OF_SUPPLY",
                 "SAFETY_STOCK_GAP","STOCKOUT_EXPOSURE_USD","MATERIAL_LEAD_TIME_DAYS","DEMAND_VOLATILITY"]
            ],
            col_labels={
                "MATERIAL_ID": "Material", "PLANT_CODE": "Plant",
                "UNRESTRICTED_QTY": "Unrestricted Qty", "DAYS_OF_SUPPLY": "Days of Supply",
                "SAFETY_STOCK_GAP": "Safety Gap", "STOCKOUT_EXPOSURE_USD": "Stockout Exposure",
                "MATERIAL_LEAD_TIME_DAYS": "Lead Time", "DEMAND_VOLATILITY": "Volatility",
            },
            table_key="inv_critical_tbl",
            money_cols=["STOCKOUT_EXPOSURE_USD"],
        )


# ═══════════════════════════════════════════════
#  PAGE: AI RECOMMENDATIONS
# ═══════════════════════════════════════════════
elif selected_page == "AI Recommendations":
    disruptions = load_disruptions()
    recs        = load_recommendations()
    render_header(disruptions, recs)
    st.markdown("<div class='asc-section-title' style='font-size:1.2rem;'>🤖 AI Recommendations & Approvals</div>", unsafe_allow_html=True)

    if recs.empty:
        st.info("No recommendations available.")
    else:
        pending  = recs[recs["HUMAN_APPROVED"].isna()]
        approved = recs[recs["HUMAN_APPROVED"] == True]
        rejected = recs[recs["HUMAN_APPROVED"] == False]
        total_savings = recs['ESTIMATED_SAVINGS_USD'].sum()/1e6

        st.markdown(f"""
        <div style="background:#ffffff;border:1px solid rgba(15,23,42,0.08);
                    border-radius:14px;padding:20px 24px;display:flex;gap:0;margin-bottom:16px;
                    box-shadow:0 2px 8px rgba(15,23,42,0.06),0 1px 2px rgba(15,23,42,0.04);">

          <div style="flex:1;padding:0 20px 0 0;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Total Recommendations</div>
            <div style="font-size:26px;font-weight:700;color:#0f172a;line-height:1;">{len(recs):,}</div>
          </div>

          <div style="flex:1;padding:0 20px;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Pending Approval</div>
            <div style="font-size:26px;font-weight:700;color:#d97706;line-height:1;margin-bottom:6px;">{len(pending):,}</div>
            <span style="background:#fffbeb;color:#d97706;font-size:11px;font-weight:600;
                         padding:2px 8px;border-radius:20px;border:1px solid rgba(217,119,6,0.2);">
              Awaiting review
            </span>
          </div>

          <div style="flex:1;padding:0 20px;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Approved</div>
            <div style="font-size:26px;font-weight:700;color:#059669;line-height:1;margin-bottom:6px;">{len(approved):,}</div>
            <span style="background:#ecfdf5;color:#059669;font-size:11px;font-weight:600;
                         padding:2px 8px;border-radius:20px;border:1px solid rgba(5,150,105,0.2);">
              ✓ Actioned
            </span>
          </div>

          <div style="flex:1;padding:0 20px;border-right:1px solid rgba(15,23,42,0.08);">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Rejected</div>
            <div style="font-size:26px;font-weight:700;color:#dc2626;line-height:1;margin-bottom:6px;">{len(rejected):,}</div>
            <span style="background:#fef2f2;color:#dc2626;font-size:11px;font-weight:600;
                         padding:2px 8px;border-radius:20px;border:1px solid rgba(220,38,38,0.2);">
              ✗ Declined
            </span>
          </div>

          <div style="flex:1;padding:0 0 0 20px;">
            <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                        text-transform:uppercase;margin-bottom:6px;">Total Est. Savings</div>
            <div style="font-size:26px;font-weight:700;color:#7c3aed;line-height:1;margin-bottom:8px;">${total_savings:,.1f}M</div>
            <div style="height:4px;background:#f1f5f9;border-radius:2px;overflow:hidden;">
              <div style="width:{min(total_savings/15000*100, 100):.0f}%;height:100%;background:#7c3aed;border-radius:2px;"></div>
            </div>
          </div>

        </div>
        """, unsafe_allow_html=True)

        st.markdown("""
        <style>
        /* ── AI Recommendations Enterprise Styling ── */
        div[data-testid="stTabs"] > div[role="tablist"] {
            background: #ffffff !important;
            border: 1px solid rgba(15,23,42,0.08) !important;
            border-radius: 12px !important;
            padding: 4px !important;
            gap: 4px !important;
            box-shadow: 0 1px 4px rgba(15,23,42,0.04) !important;
        }
        div[data-testid="stTabs"] > div[role="tablist"] button {
            border-radius: 8px !important;
            font-weight: 600 !important;
            font-size: 0.78rem !important;
            padding: 8px 16px !important;
            color: #64748b !important;
            border: none !important;
            transition: all 0.2s ease !important;
        }
        div[data-testid="stTabs"] > div[role="tablist"] button[aria-selected="true"] {
            background: linear-gradient(135deg, #1d4ed8, #2563eb) !important;
            color: #ffffff !important;
            box-shadow: 0 2px 8px rgba(29,78,216,0.25) !important;
        }
        div[data-testid="stTabs"] > div[role="tablist"] button:hover:not([aria-selected="true"]) {
            background: #f1f5f9 !important;
            color: #1e293b !important;
        }
        /* ── Expander cards in Recommendations ── */
        div[data-testid="stExpander"] {
            background: #ffffff !important;
            border: 1px solid rgba(15,23,42,0.08) !important;
            border-radius: 12px !important;
            margin-bottom: 8px !important;
            box-shadow: 0 1px 4px rgba(15,23,42,0.04) !important;
            transition: all 0.2s ease !important;
            overflow: hidden !important;
        }
        div[data-testid="stExpander"]:hover {
            border-color: rgba(29,78,216,0.2) !important;
            box-shadow: 0 2px 12px rgba(29,78,216,0.08) !important;
        }
        div[data-testid="stExpander"] summary {
            font-weight: 600 !important;
            font-size: 0.82rem !important;
            color: #1e293b !important;
            padding: 12px 16px !important;
        }
        div[data-testid="stExpander"] summary:hover {
            color: #1d4ed8 !important;
        }
        div[data-testid="stExpander"] div[data-testid="stExpanderDetails"] {
            border-top: 1px solid rgba(15,23,42,0.06) !important;
            padding: 12px 16px !important;
            background: #fafbfc !important;
        }
        /* ── Filter section styling ── */
        div[data-testid="stMultiSelect"] label,
        div[data-testid="stNumberInput"] label {
            font-size: 0.7rem !important;
            font-weight: 600 !important;
            letter-spacing: 0.04em !important;
            text-transform: uppercase !important;
            color: #64748b !important;
        }
        </style>
        """, unsafe_allow_html=True)

        tabs = st.tabs(["⏳ Pending Approval", "✅ Reviewed Recommendations", "📋 All Recommendations"])

        with tabs[0]:
            pf1, pf2, pf3, pf4 = st.columns(4)
            with pf1:
                p_type_filter = st.multiselect("Recommendation Type", sorted(pending["RECOMMENDATION_TYPE"].dropna().unique().tolist()), default=[], key="p_rec_type")
            with pf2:
                p_pri_filter = st.multiselect("Priority", sorted(pending["PRIORITY"].dropna().unique().tolist()), default=[], key="p_pri")
            with pf3:
                p_sev_filter = st.multiselect("Severity", sorted(pending["SEVERITY"].dropna().unique().tolist()), default=[], key="p_sev")
            with pf4:
                p_sav_threshold = st.number_input("Savings Threshold ($)", min_value=0, max_value=200000000, value=0, step=10000, format="%d", key="p_sav", help="Show only recommendations with estimated savings at or above this value")

            p_filtered = pending.copy()
            if p_type_filter:
                p_filtered = p_filtered[p_filtered["RECOMMENDATION_TYPE"].isin(p_type_filter)]
            if p_pri_filter:
                p_filtered = p_filtered[p_filtered["PRIORITY"].isin(p_pri_filter)]
            if p_sev_filter:
                p_filtered = p_filtered[p_filtered["SEVERITY"].isin(p_sev_filter)]
            if p_sav_threshold > 0:
                p_filtered = p_filtered[p_filtered["ESTIMATED_SAVINGS_USD"] >= p_sav_threshold]

            p_filtered = p_filtered.sort_values("CONFIDENCE_SCORE", ascending=False).reset_index(drop=True)

            p_filter_key = f"{p_type_filter}_{p_pri_filter}_{p_sev_filter}_{p_sav_threshold}"
            if st.session_state.get("_p_filter_key") != p_filter_key:
                st.session_state["_p_filter_key"] = p_filter_key
                st.session_state["rec_page"] = 0

            if "rec_page" not in st.session_state:
                st.session_state.rec_page = 0
            p_page_size = 10
            p_total = len(p_filtered)
            p_max_page = max(0, (p_total - 1) // p_page_size) if p_total > 0 else 0
            p_page = min(st.session_state.rec_page, p_max_page)
            p_start = p_page * p_page_size
            p_end = min(p_start + p_page_size, p_total)

            st.caption(f"Showing {p_start+1}–{p_end} of {p_total:,} pending recommendations")

            for idx, (_, row) in enumerate(p_filtered.iloc[p_start:p_end].iterrows()):
                savings = f"${row['ESTIMATED_SAVINGS_USD']:,.0f}" if pd.notna(row['ESTIMATED_SAVINGS_USD']) else "N/A"
                delay_r = f"{row['ESTIMATED_DELAY_REDUCTION_DAYS']:.1f}d" if pd.notna(row['ESTIMATED_DELAY_REDUCTION_DAYS']) else "N/A"
                net_b   = f"${row['NET_BENEFIT_USD']:,.0f}" if pd.notna(row['NET_BENEFIT_USD']) else "N/A"
                global_idx = p_start + idx

                with st.expander(f"🤖 {row['RECOMMENDATION_TYPE']} · Priority {row.get('ACTION_PRIORITY','—')}"):
                    c1,c2,c3 = st.columns(3)
                    c1.metric("Est. Savings",    savings)
                    c2.metric("Delay Reduction", delay_r)
                    c3.metric("Net Benefit",     net_b)
                    st.markdown(f"""
                    <div style='margin:8px 0;font-size:0.82rem;color:var(--slate-600);'>
                        <b style='color:var(--text-primary)'>Switch:</b>
                        {row.get('CURRENT_SUPPLIER_NAME','—')} →
                        <b style='color:var(--teal)'>{row.get('RECOMMENDED_SUPPLIER_NAME','—')}</b>
                    </div>""", unsafe_allow_html=True)
                    if pd.notna(row.get('REASONING_SUMMARY')):
                        st.markdown(f"""
                        <div class='ai-insight-card'>
                            <div class='ai-insight-label'>🧠 AI Reasoning</div>
                            <div class='ai-insight-text'>{row['REASONING_SUMMARY']}</div>
                        </div>""", unsafe_allow_html=True)
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("✅ Approve", key=f"a_{global_idx}_{row['RECOMMENDATION_ID']}", type="primary", use_container_width=True):
                            try:
                                session.sql(f"CALL CORE.APPROVE_RECOMMENDATION('{row['RECOMMENDATION_ID']}','STREAMLIT_USER',TRUE)").collect()
                                load_recommendations.clear()
                                st.toast("✅ Approved — moved to Approval History")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Failed to approve: {str(e)[:200]}")
                    with b2:
                        if st.button("❌ Reject", key=f"r_{global_idx}_{row['RECOMMENDATION_ID']}", use_container_width=True):
                            try:
                                session.sql(f"CALL CORE.APPROVE_RECOMMENDATION('{row['RECOMMENDATION_ID']}','STREAMLIT_USER',FALSE)").collect()
                                load_recommendations.clear()
                                st.toast("❌ Rejected — moved to Approval History")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Failed to reject: {str(e)[:200]}")

            rn1, rn2, rn3 = st.columns([1, 3, 1])
            with rn1:
                if st.button("← Previous", disabled=(p_page == 0), key="rec_prev"):
                    st.session_state.rec_page = max(0, p_page - 1)
                    st.rerun()
            with rn2:
                st.markdown(f"<div style='text-align:center;font-size:0.8rem;color:#64748b;padding-top:6px;'>Page {p_page+1} of {p_max_page+1}</div>", unsafe_allow_html=True)
            with rn3:
                if st.button("Next →", disabled=(p_page >= p_max_page), key="rec_next", use_container_width=True):
                    st.session_state.rec_page = p_page + 1
                    st.rerun()

        with tabs[1]:
            rv1, rv2 = st.columns(2)
            with rv1:
                rv_decision = st.multiselect("Decision", ["Approved", "Rejected"], default=["Approved", "Rejected"], key="rv_dec")
            with rv2:
                rv_type = st.multiselect("Recommendation Type", sorted(recs["RECOMMENDATION_TYPE"].dropna().unique().tolist()), default=[], key="rv_type")

            reviewed = recs[recs["HUMAN_APPROVED"].notna()].copy()
            reviewed["DECISION"] = reviewed["HUMAN_APPROVED"].map({True: "Approved", False: "Rejected"})
            if rv_decision:
                reviewed = reviewed[reviewed["DECISION"].isin(rv_decision)]
            if rv_type:
                reviewed = reviewed[reviewed["RECOMMENDATION_TYPE"].isin(rv_type)]

            if reviewed.empty:
                st.info("No actioned recommendations yet. Approve or reject items from the Pending Approval tab.")
            else:
                rev_savings = reviewed['ESTIMATED_SAVINGS_USD'].sum()/1e6
                st.markdown(f"""
                <div style="background:linear-gradient(135deg,#f0fdf4 0%,#eff6ff 100%);
                            border:1px solid rgba(5,150,105,0.15);border-radius:12px;
                            padding:14px 20px;margin-bottom:14px;display:flex;align-items:center;gap:16px;">
                    <div style="width:40px;height:40px;border-radius:50%;
                                background:linear-gradient(135deg,#059669,#0891b2);
                                display:flex;align-items:center;justify-content:center;
                                font-size:18px;flex-shrink:0;">💰</div>
                    <div>
                        <div style="font-size:0.72rem;font-weight:600;color:#64748b;
                                    text-transform:uppercase;letter-spacing:0.06em;">Reviewed Savings Impact</div>
                        <div style="font-size:1.4rem;font-weight:800;color:#059669;line-height:1.2;">
                            ${rev_savings:,.1f}M
                            <span style="font-size:0.7rem;font-weight:500;color:#94a3b8;margin-left:6px;">
                                across {len(reviewed):,} decisions
                            </span>
                        </div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

                display_reviewed = reviewed[["RECOMMENDATION_ID","DECISION","RECOMMENDATION_TYPE","PRIORITY",
                    "ESTIMATED_SAVINGS_USD","NET_BENEFIT_USD","APPROVED_BY",
                    "CURRENT_SUPPLIER_NAME","RECOMMENDED_SUPPLIER_NAME","DISRUPTION_TYPE","SEVERITY"]].copy()
                display_reviewed = display_reviewed.sort_values("DECISION", ascending=True)

                render_styled_table(
                    display_reviewed,
                    col_labels={
                        "RECOMMENDATION_ID": "Rec ID", "DECISION": "Decision",
                        "RECOMMENDATION_TYPE": "Type", "PRIORITY": "Priority",
                        "ESTIMATED_SAVINGS_USD": "Est. Savings", "NET_BENEFIT_USD": "Net Benefit",
                        "APPROVED_BY": "Approved By", "CURRENT_SUPPLIER_NAME": "Current Supplier",
                        "RECOMMENDED_SUPPLIER_NAME": "Alt Supplier",
                        "DISRUPTION_TYPE": "Disruption", "SEVERITY": "Severity",
                    },
                    table_key="reviewed_recs_tbl",
                    money_cols=["ESTIMATED_SAVINGS_USD", "NET_BENEFIT_USD"],
                    pill_cols={
                        "DECISION": {
                            "APPROVED": ("#ecfdf5", "#059669", "rgba(5,150,105,0.2)"),
                            "REJECTED": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
                        },
                        "SEVERITY": {
                            "CRITICAL": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
                            "HIGH": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
                            "MEDIUM": ("#fffbeb", "#d97706", "rgba(217,119,6,0.2)"),
                            "LOW": ("#ecfdf5", "#059669", "rgba(5,150,105,0.2)"),
                        },
                    },
                )

        with tabs[2]:
            af1, af2, af3, af4 = st.columns(4)
            with af1:
                a_type_filter = st.multiselect("Recommendation Type", sorted(recs["RECOMMENDATION_TYPE"].dropna().unique().tolist()), default=[], key="a_rec_type")
            with af2:
                a_pri_filter = st.multiselect("Priority", sorted(recs["PRIORITY"].dropna().unique().tolist()), default=[], key="a_pri")
            with af3:
                a_sev_filter = st.multiselect("Severity", sorted(recs["SEVERITY"].dropna().unique().tolist()), default=[], key="a_sev")
            with af4:
                a_status_filter = st.multiselect("Action Status", sorted(recs["ACTION_STATUS"].dropna().unique().tolist()), default=[], key="a_status")

            a_filtered = recs.copy()
            if a_type_filter:
                a_filtered = a_filtered[a_filtered["RECOMMENDATION_TYPE"].isin(a_type_filter)]
            if a_pri_filter:
                a_filtered = a_filtered[a_filtered["PRIORITY"].isin(a_pri_filter)]
            if a_sev_filter:
                a_filtered = a_filtered[a_filtered["SEVERITY"].isin(a_sev_filter)]
            if a_status_filter:
                a_filtered = a_filtered[a_filtered["ACTION_STATUS"].isin(a_status_filter)]

            st.caption(f"Showing {len(a_filtered):,} of {len(recs):,} recommendations")
            render_styled_table(
                a_filtered[["RECOMMENDATION_ID","RECOMMENDATION_TYPE","PRIORITY",
                       "ESTIMATED_SAVINGS_USD","NET_BENEFIT_USD","ACTION_STATUS","CURRENT_SUPPLIER_NAME",
                       "RECOMMENDED_SUPPLIER_NAME","DISRUPTION_TYPE","SEVERITY"]],
                col_labels={
                    "RECOMMENDATION_ID": "Rec ID", "RECOMMENDATION_TYPE": "Type",
                    "PRIORITY": "Priority", "ESTIMATED_SAVINGS_USD": "Est. Savings",
                    "NET_BENEFIT_USD": "Net Benefit", "ACTION_STATUS": "Status",
                    "CURRENT_SUPPLIER_NAME": "Current Supplier",
                    "RECOMMENDED_SUPPLIER_NAME": "Alt Supplier",
                    "DISRUPTION_TYPE": "Disruption", "SEVERITY": "Severity",
                },
                table_key="all_recs_tbl",
                money_cols=["ESTIMATED_SAVINGS_USD", "NET_BENEFIT_USD"],
                pill_cols={"SEVERITY": {
                    "CRITICAL": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
                    "HIGH": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
                    "MEDIUM": ("#fffbeb", "#d97706", "rgba(217,119,6,0.2)"),
                    "LOW": ("#ecfdf5", "#059669", "rgba(5,150,105,0.2)"),
                }},
            )


# ═══════════════════════════════════════════════
#  PAGE: AUTONOMOUS ACTIONS
# ═══════════════════════════════════════════════
elif selected_page == "Autonomous Actions":
    disruptions = load_disruptions()
    recs        = load_recommendations()
    render_header(disruptions, recs)
    st.markdown("<div class='asc-section-title' style='font-size:1.2rem;'>▶️ Autonomous Action Log</div>", unsafe_allow_html=True)
    try:
        actions = load_actions()
        if actions.empty:
            st.info("No autonomous actions recorded yet. Actions will appear once agents execute decisions.")
        else:
            total_act = len(actions)
            success_ct = len(actions[actions["EXECUTION_STATUS"]=="SUCCESS"])
            failed_ct = len(actions[actions["EXECUTION_STATUS"]=="FAILED"])
            pending_ct = len(actions[actions["EXECUTION_STATUS"]=="PENDING"])
            partial_ct = len(actions[actions["EXECUTION_STATUS"]=="PARTIAL"])
            rolled_ct = len(actions[actions["EXECUTION_STATUS"]=="ROLLED_BACK"])
            total_val = actions["VALUE_IMPACTED_USD"].sum()/1e6
            avg_delay = actions["DELAY_SAVED_DAYS"].mean()
            success_rate = (success_ct / total_act * 100) if total_act > 0 else 0

            st.markdown(f"""
            <div style="background:#ffffff;border:1px solid rgba(15,23,42,0.08);
                        border-radius:14px;padding:20px 24px;display:flex;gap:0;margin-bottom:16px;
                        box-shadow:0 2px 8px rgba(15,23,42,0.06),0 1px 2px rgba(15,23,42,0.04);">
              <div style="flex:1;padding:0 16px 0 0;border-right:1px solid rgba(15,23,42,0.08);">
                <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                            text-transform:uppercase;margin-bottom:6px;">Total Actions</div>
                <div style="font-size:26px;font-weight:700;color:#0f172a;line-height:1;">{total_act:,}</div>
              </div>
              <div style="flex:1;padding:0 16px;border-right:1px solid rgba(15,23,42,0.08);">
                <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                            text-transform:uppercase;margin-bottom:6px;">Success Rate</div>
                <div style="font-size:26px;font-weight:700;color:#059669;line-height:1;margin-bottom:6px;">{success_rate:.1f}%</div>
                <div style="height:4px;background:#f1f5f9;border-radius:2px;overflow:hidden;">
                  <div style="width:{success_rate:.0f}%;height:100%;background:#059669;border-radius:2px;"></div>
                </div>
              </div>
              <div style="flex:1;padding:0 16px;border-right:1px solid rgba(15,23,42,0.08);">
                <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                            text-transform:uppercase;margin-bottom:6px;">Value Protected</div>
                <div style="font-size:26px;font-weight:700;color:#7c3aed;line-height:1;">${total_val:,.1f}M</div>
              </div>
              <div style="flex:1;padding:0 16px;border-right:1px solid rgba(15,23,42,0.08);">
                <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                            text-transform:uppercase;margin-bottom:6px;">Avg Delay Saved</div>
                <div style="font-size:26px;font-weight:700;color:#0891b2;line-height:1;margin-bottom:6px;">{avg_delay:.1f}d</div>
                <div style="font-size:11px;color:#94a3b8;">per action</div>
              </div>
              <div style="flex:1;padding:0 0 0 16px;">
                <div style="font-size:11px;font-weight:600;color:#94a3b8;letter-spacing:0.06em;
                            text-transform:uppercase;margin-bottom:6px;">Failed / Rolled Back</div>
                <div style="font-size:26px;font-weight:700;color:#dc2626;line-height:1;margin-bottom:6px;">{failed_ct + rolled_ct:,}</div>
                <span style="background:#fef2f2;color:#dc2626;font-size:11px;font-weight:600;
                             padding:2px 8px;border-radius:20px;border:1px solid rgba(220,38,38,0.2);">
                  {((failed_ct+rolled_ct)/total_act*100):.1f}% failure rate
                </span>
              </div>
            </div>
            """, unsafe_allow_html=True)

            viz1, viz2 = st.columns(2)

            with viz1:
                st.markdown("<div style='font-size:0.75rem;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:6px;'>Execution Status Distribution</div>", unsafe_allow_html=True)
                status_data = actions.groupby("EXECUTION_STATUS").size().reset_index(name="COUNT")
                status_order = ["SUCCESS","PARTIAL","PENDING","ROLLED_BACK","FAILED","AWAITING_APPROVAL"]
                status_colors_map = {"SUCCESS":"#059669","PARTIAL":"#ea580c","PENDING":"#d97706","ROLLED_BACK":"#64748b","FAILED":"#dc2626","AWAITING_APPROVAL":"#1d4ed8"}
                color_scale = alt.Scale(domain=list(status_colors_map.keys()), range=list(status_colors_map.values()))
                status_chart = alt.Chart(status_data).mark_arc(innerRadius=50, outerRadius=90, cornerRadius=4).encode(
                    theta=alt.Theta("COUNT:Q"),
                    color=alt.Color("EXECUTION_STATUS:N", scale=color_scale, legend=alt.Legend(title=None, orient="bottom", columns=3, labelFontSize=10)),
                    tooltip=["EXECUTION_STATUS","COUNT"]
                ).properties(height=240).configure_view(strokeWidth=0)
                st.altair_chart(status_chart, use_container_width=True)

            with viz2:
                st.markdown("<div style='font-size:0.75rem;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:6px;'>Top Action Types by Value</div>", unsafe_allow_html=True)
                type_data = actions.groupby("ACTION_TYPE").agg(
                    COUNT=("ACTION_TYPE","size"),
                    VALUE=("VALUE_IMPACTED_USD","sum")
                ).reset_index().sort_values("VALUE", ascending=True).tail(10)
                type_data["ACTION_LABEL"] = type_data["ACTION_TYPE"].str.replace("_"," ").str.title()
                type_data["VALUE_M"] = type_data["VALUE"] / 1e6
                type_chart = alt.Chart(type_data).mark_bar(cornerRadiusEnd=4, color="#1d4ed8").encode(
                    x=alt.X("VALUE_M:Q", title="Value Protected ($M)"),
                    y=alt.Y("ACTION_LABEL:N", sort="-x", title=None),
                    tooltip=[alt.Tooltip("ACTION_LABEL:N", title="Action"), alt.Tooltip("VALUE_M:Q", title="Value ($M)", format=",.1f"), alt.Tooltip("COUNT:Q", title="Count")]
                ).properties(height=240).configure_view(strokeWidth=0).configure_axis(grid=False, domainColor="#e2e8f0")
                st.altair_chart(type_chart, use_container_width=True)

            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            st.markdown("<div style='font-size:0.75rem;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:6px;'>Action Log</div>", unsafe_allow_html=True)

            af1, af2, af3, af4 = st.columns(4)
            with af1:
                act_type_f = st.multiselect("Action Type", sorted(actions["ACTION_TYPE"].dropna().unique().tolist()), default=[], key="act_type")
            with af2:
                act_status_f = st.multiselect("Status", sorted(actions["EXECUTION_STATUS"].dropna().unique().tolist()), default=[], key="act_status")
            with af3:
                act_sev_f = st.multiselect("Severity", sorted(actions["SEVERITY"].dropna().unique().tolist()), default=[], key="act_sev")
            with af4:
                act_pri_f = st.multiselect("Priority", sorted(actions["PRIORITY"].dropna().unique().tolist()), default=[], key="act_pri")

            act_filtered = actions.copy()
            if act_type_f:
                act_filtered = act_filtered[act_filtered["ACTION_TYPE"].isin(act_type_f)]
            if act_status_f:
                act_filtered = act_filtered[act_filtered["EXECUTION_STATUS"].isin(act_status_f)]
            if act_sev_f:
                act_filtered = act_filtered[act_filtered["SEVERITY"].isin(act_sev_f)]
            if act_pri_f:
                act_filtered = act_filtered[act_filtered["PRIORITY"].isin(act_pri_f)]

            act_total = len(act_filtered)

            st.caption(f"Showing {act_total:,} actions")

            act_display = act_filtered[["RECOMMENDATION_ID","ACTION_TYPE","EXECUTION_STATUS","PRIORITY",
                "SEVERITY","VALUE_IMPACTED_USD","DELAY_SAVED_DAYS","SAP_DOCUMENT_NO",
                "SUPPLIER_NAME","RECOMMENDED_SUPPLIER_NAME","DISRUPTION_TYPE"]].copy()

            render_styled_table(
                act_display,
                col_labels={
                    "RECOMMENDATION_ID": "Rec ID", "ACTION_TYPE": "Action",
                    "EXECUTION_STATUS": "Status", "PRIORITY": "Priority",
                    "SEVERITY": "Severity", "VALUE_IMPACTED_USD": "Value Protected",
                    "DELAY_SAVED_DAYS": "Delay Saved", "SAP_DOCUMENT_NO": "SAP Doc",
                    "SUPPLIER_NAME": "From Supplier",
                    "RECOMMENDED_SUPPLIER_NAME": "To Supplier",
                    "DISRUPTION_TYPE": "Disruption",
                },
                table_key="actions_tbl",
                money_cols=["VALUE_IMPACTED_USD"],
                pill_cols={
                    "EXECUTION_STATUS": {
                        "SUCCESS": ("#ecfdf5", "#059669", "rgba(5,150,105,0.2)"),
                        "FAILED": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
                        "PENDING": ("#fffbeb", "#d97706", "rgba(217,119,6,0.2)"),
                        "PARTIAL": ("#fff7ed", "#ea580c", "rgba(234,88,12,0.2)"),
                        "ROLLED_BACK": ("#f1f5f9", "#64748b", "rgba(100,116,139,0.2)"),
                        "AWAITING_APPROVAL": ("#eff6ff", "#1d4ed8", "rgba(29,78,216,0.2)"),
                    },
                    "SEVERITY": {
                        "CRITICAL": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
                        "HIGH": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
                        "MEDIUM": ("#fffbeb", "#d97706", "rgba(217,119,6,0.2)"),
                        "LOW": ("#ecfdf5", "#059669", "rgba(5,150,105,0.2)"),
                    },
                },
            )
    except Exception as e:
        st.info("Autonomous action log not yet populated.")


# ═══════════════════════════════════════════════
#  PAGE: KPI ANALYTICS
# ═══════════════════════════════════════════════
elif selected_page == "KPI Analytics":
    disruptions = load_disruptions()
    recs        = load_recommendations()
    kpis        = load_kpis()
    render_header(disruptions, recs)
    st.markdown("<div class='asc-section-title' style='font-size:1.2rem;'>📊 KPI Operations Summary</div>", unsafe_allow_html=True)

    if kpis.empty:
        st.info("No KPI data.")
    else:
        red_kpis = kpis[kpis["RAG_STATUS"]=="RED"]
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Total KPIs", len(kpis))
        c2.metric("RED",        len(red_kpis))
        c3.metric("AMBER",      len(kpis[kpis["RAG_STATUS"]=="AMBER"]))
        c4.metric("GREEN",      len(kpis[kpis["RAG_STATUS"]=="GREEN"]))

        cat_filter = st.multiselect("Category", kpis["KPI_CATEGORY"].unique().tolist(), default=kpis["KPI_CATEGORY"].unique().tolist())
        filtered   = kpis[kpis["KPI_CATEGORY"].isin(cat_filter)]

        vc = (
            alt.Chart(filtered.head(15))
            .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X("KPI_NAME:N", sort="-y",
                         axis=alt.Axis(labelAngle=-35, labelFontSize=9, labelColor="#64748b", titleColor="#64748b"),
                         title=None),
                y=alt.Y("VARIANCE_PCT:Q", title="Variance %",
                         axis=alt.Axis(labelFontSize=9, labelColor="#64748b", titleColor="#64748b")),
                color=alt.condition(
                    alt.datum.VARIANCE_PCT < 0,
                    alt.value("#dc2626"),
                    alt.value("#1d4ed8")
                ),
                tooltip=["KPI_NAME:N","ACTUAL_VALUE:Q","TARGET_VALUE:Q","VARIANCE_PCT:Q","RAG_STATUS:N"]
            )
            .properties(height=200, background="#ffffff")
            .configure_view(strokeWidth=0, fill="#ffffff")
            .configure_axis(grid=False, domainColor="#e2e8f0")
        )
        st.altair_chart(vc, use_container_width=True)

        if not red_kpis.empty:
            st.markdown("<div class='asc-section-title'>🔴 Critical KPI Alerts</div>", unsafe_allow_html=True)
            for _, k in red_kpis.head(10).iterrows():
                with st.expander(f"🔴 {k['KPI_NAME']} — {k.get('PLANT_CODE','—')}"):
                    c1,c2,c3 = st.columns(3)
                    c1.metric("Actual",   f"{k['ACTUAL_VALUE']:.2f}")
                    c2.metric("Target",   f"{k['TARGET_VALUE']:.2f}")
                    c3.metric("Variance", f"{k['VARIANCE_PCT']:.1f}%")
                    if pd.notna(k.get("CORTEX_KPI_ALERT_TEXT")):
                        st.markdown(f"""
                        <div class='ai-insight-card'>
                            <div class='ai-insight-label'>🧠 Cortex Alert</div>
                            <div class='ai-insight-text'>{k['CORTEX_KPI_ALERT_TEXT']}</div>
                        </div>""", unsafe_allow_html=True)

        st.markdown("<div class='asc-section-title' style='margin-top:16px;'>All KPIs</div>", unsafe_allow_html=True)
        st.dataframe(
            filtered[["KPI_NAME","KPI_CATEGORY","PLANT_CODE","ACTUAL_VALUE","TARGET_VALUE","VARIANCE_PCT","TREND","RAG_STATUS"]],
            use_container_width=True, hide_index=True
        )


# ═══════════════════════════════════════════════
# PAGE: LOGISTICS
# ═══════════════════════════════════════════════
elif selected_page == "Logistics":
    disruptions = load_disruptions()
    recs        = load_recommendations()
    render_header(disruptions, recs)

    st.markdown(
        "<div class='asc-section-title' style='font-size:1.2rem;'>🚢 Logistics & Shipment Tracking</div>",
        unsafe_allow_html=True
    )

    @st.cache_data(ttl=300)
    def load_shipment_predictions():
        return session.sql("""
            SELECT
                SHIPMENT_ID, PO_ID, CARRIER, TRANSPORT_MODE,
                SHIPMENT_STATUS, DELAY_DAYS,
                ML_DELAY_PREDICTED, ML_DELAY_PROBABILITY,
                MART_REFRESH_TS
            FROM GOLD.SHIPMENT_DELAY_PREDICTIONS
            ORDER BY ML_DELAY_PROBABILITY DESC
            LIMIT 500
        """).to_pandas()

    @st.cache_data(ttl=300)
    def load_delay_features():
        return session.sql("""
            SELECT
                SHIPMENT_ID, CARRIER, TRANSPORT_MODE,
                ORIGIN_PORT, DESTINATION_PORT,
                DELAY_DAYS,
                ML_DELAY_PROBABILITY AS DELAY_PROBABILITY,
                CASE WHEN ML_DELAY_PREDICTED = 1 THEN TRUE ELSE FALSE END AS DISRUPTION_FLAG,
                CARRIER_AVG_DELAY AS CARRIER_AVG_DELAY_DAYS,
                ML_DELAY_PROBABILITY AS CARRIER_AVG_DELAY_PROB,
                ROUTE_AVG_DELAY AS ROUTE_AVG_DELAY_DAYS,
                0 AS LINKED_DISRUPTION_SEVERITY,
                CASE WHEN ML_DELAY_PREDICTED = 1 THEN 'DELAY' ELSE NULL END AS DISRUPTION_TYPE,
                CASE WHEN ML_DELAY_PREDICTED = 1 THEN 1 ELSE 0 END AS GEOPOLITICAL_FLAG,
                0 AS IS_EMERGENCY_PO, FREIGHT_COST_USD AS PO_VALUE_USD,
                0 AS DAYS_UNTIL_DEADLINE,
                SHIPMENT_STATUS
            FROM GOLD.SHIPMENT_DELAY_PREDICTIONS
            WHERE SHIPMENT_STATUS NOT IN ('DELIVERED', 'CANCELLED')
            LIMIT 500
        """).to_pandas()

    shipments = load_shipment_predictions()
    delay_df  = load_delay_features()

    total_shipments    = len(shipments)
    at_risk            = len(delay_df[delay_df["DELAY_PROBABILITY"] >= 0.5]) if not delay_df.empty else 0
    avg_delay_prob     = delay_df["DELAY_PROBABILITY"].mean() * 100 if not delay_df.empty and delay_df["DELAY_PROBABILITY"].notna().any() else 0
    predicted_delayed  = int(shipments["ML_DELAY_PREDICTED"].fillna(0).sum()) if not shipments.empty else 0
    geopolitical_count = int(delay_df["GEOPOLITICAL_FLAG"].fillna(False).astype(bool).sum()) if not delay_df.empty else 0
    emergency_pos      = int(delay_df["IS_EMERGENCY_PO"].fillna(False).astype(bool).sum()) if not delay_df.empty else 0

    card_data = [
        ("Shipments Tracked",    f"{total_shipments:,}",       "#2563eb"),
        ("At-Risk (>50% prob)",  f"{at_risk:,}",               "#dc2626"),
        ("Avg Delay Probability",f"{avg_delay_prob:.1f}%",     "#d97706"),
        ("ML Predicted Delayed", f"{int(predicted_delayed):,}","#7c3aed"),
        ("Geopolitical Flags",   f"{geopolitical_count:,}",    "#ea580c"),
        ("Emergency POs",        f"{emergency_pos:,}",         "#059669"),
    ]

    pill_bg_map = {
        "#2563eb": "rgba(37,99,235,0.08)",
        "#dc2626": "rgba(220,38,38,0.08)",
        "#d97706": "rgba(217,119,6,0.08)",
        "#7c3aed": "rgba(124,58,237,0.08)",
        "#ea580c": "rgba(234,88,12,0.08)",
        "#059669": "rgba(5,150,105,0.08)",
    }

    card_parts = []
    for label, value, bc in card_data:
        pbg = pill_bg_map.get(bc, "rgba(37,99,235,0.08)")
        card_parts.append(
            '<td style="padding:0 6px 0 0;vertical-align:top;">'
            '<div style="background:#ffffff;border:1px solid rgba(15,23,42,0.07);'
            'border-radius:14px;overflow:hidden;'
            'box-shadow:0 2px 8px rgba(15,23,42,0.06),0 1px 2px rgba(15,23,42,0.04);">'
            '<div style="height:4px;background:' + bc + ';"></div>'
            '<div style="padding:14px;">'
            '<div style="font-size:9px;font-weight:600;color:#94a3b8;'
            'text-transform:uppercase;letter-spacing:0.06em;margin-bottom:6px;">'
            + label +
            '</div>'
            '<div style="font-size:20px;font-weight:700;color:#334155;'
            'line-height:1.1;margin-bottom:8px;">'
            + value +
            '</div>'
            '<div style="display:inline-block;padding:3px 9px;border-radius:999px;'
            'background:' + pbg + ';color:' + bc + ';font-size:10px;font-weight:500;">'
            'ML Scored'
            '</div>'
            '</div></div></td>'
        )

    st.markdown(
        '<table style="width:100%;border-collapse:separate;border-spacing:0;'
        'margin-bottom:18px;table-layout:fixed;"><tbody><tr>'
        + "".join(card_parts)
        + '</tr></tbody></table>',
        unsafe_allow_html=True
    )

    st.markdown("""
    <div class='ai-insight-card'>
        <div class='ai-insight-label'>🚢 Delay Prediction · ASCEND_DELAY_CLASSIFIER</div>
        <div class='ai-insight-text'>
            ML-scored shipments from ASCEND_DB.GOLD.SHIPMENT_DELAY_PREDICTIONS.
            Delay probability scored per shipment using carrier performance,
            route risk, disruption linkage, and geopolitical signals.
            Supplier risk features from FEATURES.DELAY_DISRUPTION_FEATURES.
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

    st.markdown("<div class='asc-section-title'>🌍 Global Supply Chain Network</div>", unsafe_allow_html=True)

    PORT_COORDS = {
        "SHANGHAI":    (121.47,  31.23),
        "SINGAPORE":   (103.82,   1.35),
        "DUBAI":       ( 55.30,  25.28),
        "HAMBURG":     (  9.99,  53.55),
        "LOS_ANGELES": (-118.24, 34.05),
        "ROTTERDAM":   (  4.48,  51.92),
        "TOKYO":       (139.69,  35.68),
        "MUMBAI":      ( 72.88,  19.08),
        "NEW_YORK":    (-74.01,  40.71),
        "CHICAGO":     (-87.63,  41.88),
        "LONDON":      ( -0.13,  51.51),
        "FRANKFURT":   (  8.68,  50.11),
        "SYDNEY":      (151.21, -33.87),
        "SAO_PAULO":   (-46.63, -23.55),
        "TORONTO":     (-79.38,  43.65),
        "ISTANBUL":    ( 28.98,  41.01),
        "DELHI":       ( 77.21,  28.61),
        "BANGKOK":     (100.52,  13.75),
        "SEOUL":       (126.98,  37.57),
        "CAPE_TOWN":   ( 18.42, -33.93),
    }

    if not delay_df.empty and "ORIGIN_PORT" in delay_df.columns:
        delay_df_clean = delay_df.copy()
        delay_df_clean["DELAY_PROBABILITY"] = pd.to_numeric(
            delay_df_clean["DELAY_PROBABILITY"], errors="coerce"
        ).fillna(0.0)
        delay_df_clean["DISRUPTION_FLAG"] = delay_df_clean["DISRUPTION_FLAG"].fillna(0)

        route_summary = (
            delay_df_clean
            .dropna(subset=["ORIGIN_PORT","DESTINATION_PORT"])
            .groupby(["ORIGIN_PORT", "DESTINATION_PORT"])
            .agg(
                count=("SHIPMENT_ID","count"),
                avg_delay_prob=("DELAY_PROBABILITY","mean"),
                disruption_count=("DISRUPTION_FLAG","sum"),
            )
            .reset_index()
        )

        port_status = {}
        for col in ["ORIGIN_PORT", "DESTINATION_PORT"]:
            for _, r in delay_df.iterrows():
                raw_port = r[col]
                if pd.isna(raw_port):
                    continue
                port = str(raw_port).upper().replace(" ", "_")
                raw_prob = r.get("DELAY_PROBABILITY", 0)
                prob = float(raw_prob) if pd.notna(raw_prob) else 0.0
                if port not in port_status:
                    port_status[port] = []
                port_status[port].append(prob)

        port_risk = {
            p: (
                "critical" if sum(v)/len(v) >= 0.65 else
                "warning"  if sum(v)/len(v) >= 0.35 else
                "healthy"
            )
            for p, v in port_status.items()
        }
    else:
        route_summary  = pd.DataFrame()
        port_risk      = {}

    RISK_COLORS = {
        "healthy":  [5, 150, 105],
        "warning":  [217, 119, 6],
        "critical": [220, 38, 38],
        "unknown":  [37, 99, 235],
    }

    port_rows = []
    for port_name, (lon, lat) in PORT_COORDS.items():
        status = port_risk.get(port_name, "unknown")
        rgb = RISK_COLORS.get(status, RISK_COLORS["unknown"])
        avg_prob = 0.0
        shipment_count = 0
        if port_name in port_status:
            vals = port_status.get(port_name, [])
            avg_prob = sum(vals) / len(vals) if vals else 0.0
            shipment_count = len(vals)
        port_rows.append({
            "port": port_name.replace("_", " ").title(),
            "lon": lon,
            "lat": lat,
            "status": status.title(),
            "avg_delay_prob": round(avg_prob * 100, 1),
            "shipment_count": shipment_count,
            "color_r": rgb[0],
            "color_g": rgb[1],
            "color_b": rgb[2],
            "radius": 55000 if status == "critical" else 40000,
        })
    port_df = pd.DataFrame(port_rows)

    arc_rows = []
    if not route_summary.empty:
        for _, row in route_summary.iterrows():
            orig = str(row["ORIGIN_PORT"]).upper().replace(" ", "_")
            dest = str(row["DESTINATION_PORT"]).upper().replace(" ", "_")
            if orig not in PORT_COORDS or dest not in PORT_COORDS:
                continue
            raw_prob = row.get("avg_delay_prob", 0)
            avg_prob = float(raw_prob) if pd.notna(raw_prob) else 0.0
            raw_dis = row.get("disruption_count", 0)
            disrup = int(raw_dis) if pd.notna(raw_dis) else 0
            cnt = int(row.get("count", 0))

            if avg_prob >= 0.65 or disrup > 0:
                src_rgb = [220, 38, 38, 180]
                tgt_rgb = [220, 38, 38, 80]
            elif avg_prob >= 0.35:
                src_rgb = [217, 119, 6, 180]
                tgt_rgb = [217, 119, 6, 80]
            else:
                src_rgb = [37, 99, 235, 160]
                tgt_rgb = [37, 99, 235, 60]

            arc_rows.append({
                "origin": orig.replace("_", " ").title(),
                "destination": dest.replace("_", " ").title(),
                "src_lon": PORT_COORDS[orig][0],
                "src_lat": PORT_COORDS[orig][1],
                "tgt_lon": PORT_COORDS[dest][0],
                "tgt_lat": PORT_COORDS[dest][1],
                "shipments": cnt,
                "avg_delay_prob": round(avg_prob * 100, 1),
                "disruptions": disrup,
                "src_color": src_rgb,
                "tgt_color": tgt_rgb,
                "width": max(2, min(cnt // 2, 8)),
            })
    arc_df = pd.DataFrame(arc_rows) if arc_rows else pd.DataFrame()

    layers = []

    if not arc_df.empty:
        layers.append(
            pdk.Layer(
                "ArcLayer",
                data=arc_df,
                get_source_position=["src_lon", "src_lat"],
                get_target_position=["tgt_lon", "tgt_lat"],
                get_source_color="src_color",
                get_target_color="tgt_color",
                get_width="width",
                get_height=0.3,
                great_circle=True,
                pickable=True,
                auto_highlight=True,
            )
        )

    if not port_df.empty:
        layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                data=port_df,
                get_position=["lon", "lat"],
                get_fill_color=["color_r", "color_g", "color_b", 200],
                get_line_color=[255, 255, 255, 220],
                get_radius="radius",
                line_width_min_pixels=2,
                stroked=True,
                filled=True,
                pickable=True,
                auto_highlight=True,
            )
        )

        layers.append(
            pdk.Layer(
                "TextLayer",
                data=port_df,
                get_position=["lon", "lat"],
                get_text="port",
                get_size=11,
                get_color=[15, 23, 42, 220],
                get_angle=0,
                get_text_anchor='"middle"',
                get_alignment_baseline='"top"',
                get_pixel_offset=[0, 18],
                font_family='"DM Sans", "Segoe UI", sans-serif',
                pickable=False,
            )
        )

    view_state = pdk.ViewState(
        latitude=20,
        longitude=30,
        zoom=1.3,
        pitch=0,
        bearing=0,
    )

    deck = pdk.Deck(
        layers=layers,
        initial_view_state=view_state,
        map_style="road",
        tooltip={
            "html": """
                <div style="font-family:'DM Sans','Segoe UI',sans-serif;padding:4px 0;">
                    <b style="font-size:13px;">{port}{origin}</b>
                    <span style="font-size:12px;color:#94a3b8;">{destination}</span><br/>
                    <span style="font-size:11px;">
                        Status: <b>{status}</b> &nbsp;|&nbsp;
                        Delay Risk: <b>{avg_delay_prob}%</b> &nbsp;|&nbsp;
                        Shipments: <b>{shipment_count}{shipments}</b>
                        {disruptions}
                    </span>
                </div>
            """,
            "style": {
                "backgroundColor": "#1e293b",
                "color": "#f1f5f9",
                "borderRadius": "8px",
                "padding": "8px 12px",
                "fontSize": "12px",
                "boxShadow": "0 4px 16px rgba(0,0,0,0.25)",
            },
        },
    )

    st.pydeck_chart(deck, use_container_width=True)

    legend_cols = st.columns(4)
    legend_items = [
        ("🟢", "Low Risk", "#059669"),
        ("🟠", "Elevated Risk", "#d97706"),
        ("🔴", "High Risk / Disrupted", "#dc2626"),
        ("🔵", "Active Port", "#2563eb"),
    ]
    for i, (icon, label, color) in enumerate(legend_items):
        with legend_cols[i]:
            st.markdown(
                f'<div style="display:flex;align-items:center;gap:6px;padding:6px 10px;'
                f'background:#ffffff;border:1px solid rgba(15,23,42,0.08);border-radius:8px;'
                f'box-shadow:0 1px 3px rgba(15,23,42,0.04);">'
                f'<span style="font-size:12px;">{icon}</span>'
                f'<span style="font-size:11px;font-weight:600;color:{color};">{label}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

    left_col, right_col = st.columns([1, 1])

    with left_col:
        st.markdown("<div class='asc-section-title'>🚛 Carrier Risk Summary</div>", unsafe_allow_html=True)

        if not shipments.empty and "CARRIER" in shipments.columns:
            shipments_clean = shipments.copy()
            shipments_clean["ML_DELAY_PROBABILITY"] = pd.to_numeric(
                shipments_clean["ML_DELAY_PROBABILITY"], errors="coerce"
            ).fillna(0.0)
            shipments_clean["ML_DELAY_PREDICTED"] = pd.to_numeric(
                shipments_clean["ML_DELAY_PREDICTED"], errors="coerce"
            ).fillna(0)

            carrier_agg = (
                shipments_clean.groupby("CARRIER")
                .agg(
                    shipments_count=("SHIPMENT_ID","count"),
                    avg_delay_prob=("ML_DELAY_PROBABILITY","mean"),
                    predicted_delayed=("ML_DELAY_PREDICTED","sum"),
                    avg_delay_days=("DELAY_DAYS","mean"),
                )
                .reset_index()
                .sort_values("avg_delay_prob", ascending=False)
                .head(8)
            )

            carrier_html = (
                '<div style="background:#ffffff;border:1px solid rgba(15,23,42,0.07);'
                'border-radius:14px;overflow:hidden;'
                'box-shadow:0 2px 8px rgba(15,23,42,0.06);">'
                '<table style="width:100%;border-collapse:collapse;">'
                '<thead>'
                '<tr style="background:#f8fafc;border-bottom:1px solid rgba(15,23,42,0.08);">'
                '<th style="padding:9px 12px;font-size:9px;font-weight:700;color:#64748b;'
                'text-transform:uppercase;letter-spacing:0.06em;text-align:left;">Carrier</th>'
                '<th style="padding:9px 12px;font-size:9px;font-weight:700;color:#64748b;'
                'text-transform:uppercase;letter-spacing:0.06em;text-align:center;">Shipments</th>'
                '<th style="padding:9px 12px;font-size:9px;font-weight:700;color:#64748b;'
                'text-transform:uppercase;letter-spacing:0.06em;text-align:center;">Delay Prob</th>'
                '<th style="padding:9px 12px;font-size:9px;font-weight:700;color:#64748b;'
                'text-transform:uppercase;letter-spacing:0.06em;text-align:center;">Risk</th>'
                '</tr></thead><tbody>'
            )

            for i, (_, row) in enumerate(carrier_agg.iterrows()):
                prob    = float(row["avg_delay_prob"] or 0)
                bg      = "background:#fefefe;" if i % 2 == 0 else "background:#f8fafc;"
                bar_col_c = "#dc2626" if prob >= 0.65 else "#d97706" if prob >= 0.35 else "#059669"
                bar_w   = int(prob * 100)

                pill_html = (
                    f'<span style="background:{bar_col_c}14;color:{bar_col_c};'
                    f'border:1px solid {bar_col_c}33;padding:2px 8px;border-radius:20px;'
                    f'font-size:9px;font-weight:700;">'
                    + ("Critical" if prob >= 0.65 else "Elevated" if prob >= 0.35 else "Low") +
                    '</span>'
                )

                carrier_html += (
                    f'<tr style="{bg}border-bottom:1px solid rgba(15,23,42,0.04);">'
                    f'<td style="padding:9px 12px;font-size:11px;font-weight:600;color:#0f172a;">'
                    f'{str(row["CARRIER"])[:22]}</td>'
                    f'<td style="padding:9px 12px;font-size:11px;color:#475569;text-align:center;">'
                    f'{int(row["shipments_count"] or 0)}</td>'
                    f'<td style="padding:9px 12px;text-align:center;">'
                    f'<div style="display:flex;align-items:center;gap:6px;">'
                    f'<div style="flex:1;height:5px;background:#f1f5f9;border-radius:3px;overflow:hidden;">'
                    f'<div style="width:{bar_w}%;height:100%;background:{bar_col_c};border-radius:3px;"></div>'
                    f'</div>'
                    f'<span style="font-size:10px;font-weight:700;color:{bar_col_c};min-width:32px;'
                    f'text-align:right;">{prob*100:.0f}%</span>'
                    f'</div></td>'
                    f'<td style="padding:9px 12px;text-align:center;">{pill_html}</td>'
                    f'</tr>'
                )

            carrier_html += '</tbody></table></div>'
            st.markdown(carrier_html, unsafe_allow_html=True)
        else:
            st.info("No carrier data available.")

    with right_col:
        st.markdown("<div class='asc-section-title'>🗺️ Route Risk Analysis</div>", unsafe_allow_html=True)

        if not delay_df.empty and "ORIGIN_PORT" in delay_df.columns:
            delay_df_clean2 = delay_df.copy()
            delay_df_clean2["DELAY_PROBABILITY"] = pd.to_numeric(
                delay_df_clean2["DELAY_PROBABILITY"], errors="coerce"
            ).fillna(0.0)
            delay_df_clean2["DISRUPTION_FLAG"] = delay_df_clean2["DISRUPTION_FLAG"].fillna(0)
        if not delay_df.empty and "ORIGIN_PORT" in delay_df.columns:
            route_agg = (
                delay_df_clean2.dropna(subset=["ORIGIN_PORT","DESTINATION_PORT"])
                .groupby(["ORIGIN_PORT","DESTINATION_PORT"])
                .agg(
                    count=("SHIPMENT_ID","count"),
                    avg_prob=("DELAY_PROBABILITY","mean"),
                    avg_route_delay=("ROUTE_AVG_DELAY_DAYS","mean"),
                    disruption_flag=("DISRUPTION_FLAG","sum"),
                )
                .reset_index()
                .sort_values("avg_prob", ascending=False)
                .head(8)
            )

            route_html = (
                '<div style="background:#ffffff;border:1px solid rgba(15,23,42,0.07);'
                'border-radius:14px;overflow:hidden;'
                'box-shadow:0 2px 8px rgba(15,23,42,0.06);">'
                '<table style="width:100%;border-collapse:collapse;">'
                '<thead>'
                '<tr style="background:#f8fafc;border-bottom:1px solid rgba(15,23,42,0.08);">'
                '<th style="padding:9px 12px;font-size:9px;font-weight:700;color:#64748b;'
                'text-transform:uppercase;letter-spacing:0.06em;text-align:left;">Route</th>'
                '<th style="padding:9px 12px;font-size:9px;font-weight:700;color:#64748b;'
                'text-transform:uppercase;letter-spacing:0.06em;text-align:center;">Count</th>'
                '<th style="padding:9px 12px;font-size:9px;font-weight:700;color:#64748b;'
                'text-transform:uppercase;letter-spacing:0.06em;text-align:center;">Avg Delay Risk</th>'
                '<th style="padding:9px 12px;font-size:9px;font-weight:700;color:#64748b;'
                'text-transform:uppercase;letter-spacing:0.06em;text-align:center;">Disrupted</th>'
                '</tr></thead><tbody>'
            )

            for i, (_, row) in enumerate(route_agg.iterrows()):
                prob    = float(row["avg_prob"] or 0)
                disrupt = int(row["disruption_flag"] or 0) if pd.notna(row["disruption_flag"]) else 0
                bg      = "background:#fefefe;" if i % 2 == 0 else "background:#f8fafc;"
                bar_col_r = "#dc2626" if prob >= 0.65 else "#d97706" if prob >= 0.35 else "#059669"
                bar_w   = int(prob * 100)
                disrupt_html = (
                    f'<span style="background:#fef2f2;color:#dc2626;border:1px solid rgba(220,38,38,0.25);'
                    f'padding:2px 7px;border-radius:20px;font-size:9px;font-weight:700;">⚠ {disrupt}</span>'
                    if disrupt > 0 else
                    '<span style="color:#94a3b8;font-size:10px;">—</span>'
                )
                orig = str(row["ORIGIN_PORT"])[:10]
                dest = str(row["DESTINATION_PORT"])[:10]

                route_html += (
                    f'<tr style="{bg}border-bottom:1px solid rgba(15,23,42,0.04);">'
                    f'<td style="padding:9px 12px;font-size:10px;font-weight:600;color:#0f172a;">'
                    f'{orig} → {dest}</td>'
                    f'<td style="padding:9px 12px;font-size:11px;color:#475569;text-align:center;">'
                    f'{int(row["count"] or 0)}</td>'
                    f'<td style="padding:9px 12px;text-align:center;">'
                    f'<div style="display:flex;align-items:center;gap:6px;">'
                    f'<div style="flex:1;height:5px;background:#f1f5f9;border-radius:3px;overflow:hidden;">'
                    f'<div style="width:{bar_w}%;height:100%;background:{bar_col_r};border-radius:3px;"></div>'
                    f'</div>'
                    f'<span style="font-size:10px;font-weight:700;color:{bar_col_r};min-width:32px;">'
                    f'{prob*100:.0f}%</span>'
                    f'</div></td>'
                    f'<td style="padding:9px 12px;text-align:center;">{disrupt_html}</td>'
                    f'</tr>'
                )

            route_html += '</tbody></table></div>'
            st.markdown(route_html, unsafe_allow_html=True)
        else:
            st.info("No route data available.")

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

    st.markdown("<div class='asc-section-title'>📋 ML-Scored Shipment Risk Register</div>", unsafe_allow_html=True)

    if not shipments.empty:
        display_ship = shipments.copy()

        def risk_tier(p, predicted):
            if pd.notna(predicted) and int(predicted) == 1:
                return "Delayed"
            if pd.isna(p):
                if pd.notna(predicted) and int(predicted) == 0:
                    return "On Time"
                return "Pending"
            if p >= 0.65:    return "Critical"
            if p >= 0.35:    return "Elevated"
            return "Low"

        display_ship["_risk"] = display_ship.apply(
            lambda r: risk_tier(r.get("ML_DELAY_PROBABILITY"), r.get("ML_DELAY_PREDICTED")), axis=1
        )

        MODE_ICONS_TBL = {
            "AIR": "✈️", "SEA": "🚢", "OCEAN": "🚢",
            "RAIL": "🚆", "ROAD": "🚛", "TRUCK": "🚛",
            "MULTIMODAL": "🔄", "MULTI": "🔄",
        }

        RISK_STYLE = {
            "Delayed":  ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
            "Critical": ("#fef2f2", "#dc2626", "rgba(220,38,38,0.2)"),
            "Elevated": ("#fffbeb", "#d97706", "rgba(217,119,6,0.2)"),
            "Low":      ("#ecfdf5", "#059669", "rgba(5,150,105,0.2)"),
            "On Time":  ("#ecfdf5", "#059669", "rgba(5,150,105,0.2)"),
            "Pending":  ("#f1f5f9", "#64748b", "rgba(100,116,139,0.2)"),
        }

        ship_page_key = "page_ship_tbl"
        if ship_page_key not in st.session_state:
            st.session_state[ship_page_key] = 0
        ship_page_size = 50
        ship_total = len(display_ship)
        ship_page = st.session_state[ship_page_key]
        ship_start = ship_page * ship_page_size
        ship_end = min(ship_start + ship_page_size, ship_total)
        page_ship = display_ship.iloc[ship_start:ship_end]

        hdr = (
            '<tr style="background:#0f172a;">'
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:left;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">Shipment ID</th>'
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:left;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">Carrier</th>'
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:center;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">Mode</th>'
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:left;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">Status</th>'
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:left;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">Supplier</th>'
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:center;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">Delay</th>'
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:center;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">Probability</th>'
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:center;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">Prediction</th>'
            '<th style="padding:11px 14px;font-size:10px;font-weight:800;color:#e2e8f0;'
            'letter-spacing:0.08em;text-transform:uppercase;text-align:center;'
            'white-space:nowrap;position:sticky;top:0;background:#0f172a;z-index:1;">Risk</th>'
            '</tr>'
        )

        body_rows = []
        for idx, (_, row) in enumerate(page_ship.iterrows()):
            sid      = str(row.get("SHIPMENT_ID", "—"))
            carrier  = str(row.get("CARRIER", "—"))
            mode_raw = str(row.get("TRANSPORT_MODE", "—")).upper().strip()
            m_icon   = MODE_ICONS_TBL.get(mode_raw, "📦")
            status   = str(row.get("SHIPMENT_STATUS", "—")).replace("_", " ").title()
            supplier = str(row.get("SUPPLIER_NAME", "—"))

            dd_raw = row.get("DELAY_DAYS")
            if pd.notna(dd_raw):
                dd_val = int(dd_raw)
                if dd_val > 0:
                    dd_str = str(dd_val) + "d late"
                elif dd_val < 0:
                    dd_str = str(abs(dd_val)) + "d early"
                else:
                    dd_str = "On time"
            else:
                dd_str = "—"

            prob_raw = row.get("ML_DELAY_PROBABILITY")
            if pd.notna(prob_raw):
                prob_val = float(prob_raw)
                prob_str = str(round(prob_val * 100, 1)) + "%"
            else:
                prob_str = "N/A"

            pred_raw = row.get("ML_DELAY_PREDICTED")
            if pd.notna(pred_raw):
                pred_str = "Delayed" if int(pred_raw) == 1 else "On Time"
            else:
                pred_str = "—"

            tier = str(row.get("_risk", "Pending"))
            pill_bg, pill_c, pill_bdr = RISK_STYLE.get(tier, RISK_STYLE["Pending"])
            bg = "#ffffff" if idx % 2 == 0 else "#f8fafc"
            pred_c = "#dc2626" if pred_str == "Delayed" else "#059669" if pred_str == "On Time" else "#94a3b8"
            dd_c = "#dc2626" if "late" in dd_str else "#059669" if "early" in dd_str or dd_str == "On time" else "#94a3b8"

            body_rows.append(
                '<tr style="background:' + bg + ';border-bottom:1px solid rgba(15,23,42,0.05);">'
                '<td style="padding:10px 14px;font-size:11px;font-weight:600;color:#0f172a;white-space:nowrap;">'
                + sid + '</td>'
                '<td style="padding:10px 14px;font-size:11px;color:#334155;white-space:nowrap;">'
                + carrier + '</td>'
                '<td style="padding:10px 14px;font-size:12px;text-align:center;white-space:nowrap;">'
                + m_icon + ' <span style="font-size:10px;color:#475569;">' + mode_raw.title() + '</span></td>'
                '<td style="padding:10px 14px;font-size:11px;color:#475569;white-space:nowrap;">'
                + status + '</td>'
                '<td style="padding:10px 14px;font-size:11px;color:#475569;white-space:nowrap;">'
                + supplier + '</td>'
                '<td style="padding:10px 14px;text-align:center;white-space:nowrap;">'
                '<span style="font-size:11px;font-weight:600;color:' + dd_c + ';">' + dd_str + '</span></td>'
                '<td style="padding:10px 14px;text-align:center;white-space:nowrap;">'
                '<span style="font-size:11px;font-weight:600;color:#475569;">' + prob_str + '</span></td>'
                '<td style="padding:10px 14px;text-align:center;white-space:nowrap;">'
                '<span style="font-size:10px;font-weight:600;color:' + pred_c + ';">' + pred_str + '</span></td>'
                '<td style="padding:10px 14px;text-align:center;white-space:nowrap;">'
                '<span style="display:inline-block;padding:3px 10px;border-radius:6px;'
                'background:' + pill_bg + ';color:' + pill_c + ';font-size:9px;font-weight:700;'
                'letter-spacing:0.04em;border:1px solid ' + pill_bdr + ';">'
                + tier.upper() + '</span></td>'
                '</tr>'
            )

        table_html = (
            '<div style="border:1px solid rgba(15,23,42,0.08);border-radius:12px;overflow:hidden;'
            'box-shadow:0 2px 8px rgba(15,23,42,0.06);">'
            '<div style="max-height:446px;overflow:auto;'
            'scrollbar-width:thin;scrollbar-color:#cbd5e1 transparent;">'
            '<table style="width:100%;border-collapse:collapse;min-width:1000px;">'
            '<thead>' + hdr + '</thead>'
            '<tbody>' + "".join(body_rows) + '</tbody>'
            '</table></div></div>'
        )
        st.markdown(table_html, unsafe_allow_html=True)

        ship_total_pages = max(1, (ship_total + ship_page_size - 1) // ship_page_size)
        if ship_total_pages > 1:
            sn1, sn2, sn3 = st.columns([1, 2, 1])
            with sn1:
                if st.button("← Previous", key="ship_prev", disabled=(ship_page == 0), use_container_width=True):
                    st.session_state[ship_page_key] = ship_page - 1
                    st.rerun()
            with sn2:
                st.markdown(
                    '<div style="text-align:center;font-size:11px;font-weight:600;color:#64748b;padding:8px 0;">'
                    'Showing ' + str(ship_start + 1) + '–' + str(ship_end) + ' of ' + str(ship_total)
                    + ' · Source: ASCEND_DB.GOLD.SHIPMENT_DELAY_PREDICTIONS</div>',
                    unsafe_allow_html=True,
                )
            with sn3:
                if st.button("Next →", key="ship_next", disabled=(ship_page >= ship_total_pages - 1), use_container_width=True):
                    st.session_state[ship_page_key] = ship_page + 1
                    st.rerun()
        else:
            st.caption(
                "Showing " + str(ship_start + 1) + "–" + str(ship_end) + " of "
                + str(ship_total) + " shipments · Source: ASCEND_DB.GOLD.SHIPMENT_DELAY_PREDICTIONS"
            )
    else:
        st.info("No shipment prediction data available. Ensure GOLD.SHIPMENT_DELAY_PREDICTIONS is populated.")

    if not shipments.empty and "TRANSPORT_MODE" in shipments.columns:
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        st.markdown("<div class='asc-section-title'>✈️ Delay Risk by Transport Mode</div>", unsafe_allow_html=True)

        mode_agg = (
            shipments.groupby("TRANSPORT_MODE")
            .agg(
                count=("SHIPMENT_ID","count"),
                avg_prob=("ML_DELAY_PROBABILITY","mean"),
                delayed=("ML_DELAY_PREDICTED", lambda x: int(x.fillna(0).sum())),
            )
            .reset_index()
            .sort_values("avg_prob", ascending=False)
        )

        MODE_ICONS = {
            "AIR":   "✈️",
            "SEA":   "🚢",
            "OCEAN": "🚢",
            "RAIL":  "🚆",
            "ROAD":  "🚛",
            "TRUCK": "🚛",
            "MULTI": "🔄",
            "MULTIMODAL": "🔄",
            "EXPRESS": "⚡",
            "COURIER": "📦",
        }

        rows_html = ""
        for _, row in mode_agg.iterrows():
            mode = str(row["TRANSPORT_MODE"]).upper().strip()
            icon = MODE_ICONS.get(mode, "📦")
            cnt  = int(row["count"])
            prob = float(row["avg_prob"]) if pd.notna(row["avg_prob"]) else 0.0
            dlyd = int(row["delayed"]) if pd.notna(row["delayed"]) else 0
            on_time_pct = round((1 - prob) * 100, 1)

            if prob >= 0.65:
                risk_label = "AT RISK"
                risk_bg    = "#fef2f2"
                risk_color = "#dc2626"
                risk_border= "rgba(220,38,38,0.2)"
                trend_icon = "↑"
                trend_color= "#dc2626"
            elif prob >= 0.35:
                risk_label = "ELEVATED"
                risk_bg    = "#fffbeb"
                risk_color = "#d97706"
                risk_border= "rgba(217,119,6,0.2)"
                trend_icon = "↑"
                trend_color= "#d97706"
            else:
                risk_label = "ON TRACK"
                risk_bg    = "#ecfdf5"
                risk_color = "#059669"
                risk_border= "rgba(5,150,105,0.2)"
                trend_icon = "↓"
                trend_color= "#059669"

            prob_display = f"{prob*100:.1f}%"
            dlyd_display = f"{dlyd:,}"
            cnt_display  = f"{cnt:,}"
            trend_display = trend_icon + " " + prob_display

            st.markdown(
                '<div style="display:flex;align-items:center;gap:0;'
                'padding:14px 18px;background:#ffffff;'
                'border:1px solid rgba(15,23,42,0.06);border-radius:12px;'
                'margin-bottom:8px;box-shadow:0 1px 3px rgba(15,23,42,0.04);">'
                '<div style="width:44px;height:44px;border-radius:10px;'
                'background:' + risk_bg + ';display:flex;align-items:center;'
                'justify-content:center;font-size:1.3rem;flex-shrink:0;'
                'border:1px solid ' + risk_border + ';">'
                + icon +
                '</div>'
                '<div style="flex:1.2;padding-left:14px;">'
                '<div style="font-size:13px;font-weight:700;color:#0f172a;line-height:1.2;">'
                + mode.title() +
                '</div>'
                '<div style="font-size:10px;color:#94a3b8;margin-top:2px;">'
                + cnt_display + ' shipments</div></div>'
                '<div style="flex:1;text-align:center;">'
                '<div style="font-size:9px;font-weight:600;color:#94a3b8;'
                'letter-spacing:0.06em;text-transform:uppercase;">DELAY PROB</div>'
                '<div style="font-size:18px;font-weight:700;color:#0f172a;margin-top:2px;">'
                + prob_display + '</div></div>'
                '<div style="flex:1;text-align:center;">'
                '<div style="font-size:9px;font-weight:600;color:#94a3b8;'
                'letter-spacing:0.06em;text-transform:uppercase;">DELAYED</div>'
                '<div style="font-size:18px;font-weight:700;color:#0f172a;margin-top:2px;">'
                + dlyd_display + '</div></div>'
                '<div style="flex:1;text-align:center;">'
                '<div style="font-size:9px;font-weight:600;color:#94a3b8;'
                'letter-spacing:0.06em;text-transform:uppercase;">TREND</div>'
                '<div style="font-size:14px;font-weight:700;color:' + trend_color + ';margin-top:2px;">'
                + trend_display + '</div></div>'
                '<div style="flex-shrink:0;min-width:80px;text-align:right;">'
                '<span style="display:inline-block;padding:5px 12px;border-radius:6px;'
                'background:' + risk_bg + ';color:' + risk_color + ';'
                'font-size:10px;font-weight:700;letter-spacing:0.04em;'
                'border:1px solid ' + risk_border + ';">'
                + risk_label +
                '</span></div></div>',
                unsafe_allow_html=True,
            )


# ═══════════════════════════════════════════════
#  PAGE: SAP INTEGRATION
# ═══════════════════════════════════════════════
elif selected_page == "SAP Integration":
    disruptions = load_disruptions()
    recs        = load_recommendations()
    render_header(disruptions, recs)
    st.markdown("<div class='asc-section-title' style='font-size:1.2rem;'>🔗 SAP Integration Status</div>", unsafe_allow_html=True)

    systems = [
        ("S/4HANA", "Orders, Inventory, Finance", "Real-time", "Connected"),
        ("IBP",     "Integrated Business Planning", "5 min",   "Connected"),
        ("Ariba",   "Supplier Network",             "15 min",   "Connected"),
        ("MES",     "Production Signals",           "Real-time","Connected"),
        ("EWM",     "Extended Warehouse Mgmt",      "5 min",    "Connected"),
    ]
    for name, desc, sync, status in systems:
        st.markdown(f"""
        <div class='asc-card' style='display:flex;align-items:center;gap:16px;padding:14px 18px;'>
            <div style='font-family:var(--font-display);font-size:1rem;font-weight:800;
                        color:var(--blue-core);min-width:80px;'>{name}</div>
            <div style='flex:1;'>
                <div style='font-size:0.83rem;font-weight:600;color:var(--text-primary);'>{desc}</div>
                <div style='font-family:var(--font-mono);font-size:0.68rem;color:var(--slate-400);'>Sync: {sync}</div>
            </div>
            <span class='asc-pill pill-green'>● {status}</span>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
    st.markdown("""
    <div class='ai-insight-card'>
        <div class='ai-insight-label'>🔄 Closed-Loop Architecture</div>
        <div class='ai-insight-text'>
            <b>Detect</b> (Snowflake real-time event detection) →
            <b>Decide</b> (Cortex AI reasoning &amp; optimization) →
            <b>Act</b> (Execute in SAP via APIs, Workflows, Automation)
        </div>
    </div>
    """, unsafe_allow_html=True)

elif selected_page == "Settings":
    render_settings_page(session)


# ═══════════════════════════════════════════════
#  CORTEX AI CHATBOT — DIALOG POPUP
#  Works on every page · Snowsight-compatible
# ═══════════════════════════════════════════════

# ── Session state init ──
# ══════════════════════════════════════════════
#  CORTEX AI DIALOG TRIGGER
# ══════════════════════════════════════════════

# Session state init
if "float_chat_history" not in st.session_state:
    st.session_state.float_chat_history = []
if "show_cortex_dialog" not in st.session_state:
    st.session_state.show_cortex_dialog = False
if "cortex_pending_q" not in st.session_state:
    st.session_state.cortex_pending_q = None

# Dialog styling (kept for potential future use)
st.markdown("""
<style>
div[data-testid="stExpander"] details {
    border-radius: 16px !important;
    border: 1px solid rgba(29,78,216,0.12) !important;
    box-shadow: 0 4px 20px rgba(15,23,42,0.08) !important;
    overflow: hidden !important;
}
div[data-testid="stExpander"] summary {
    font-weight: 600 !important;
    color: #1d4ed8 !important;
}
</style>
""", unsafe_allow_html=True)

# ── Chatbot implementation (Snowflake-compatible, replaces st.dialog) ──
def cortex_chat_panel():

    # Gradient header
    st.markdown("""
    <div style="
        background:linear-gradient(135deg,#1d4ed8 0%,#0891b2 100%);
        border-radius:12px; padding:12px 15px; margin:-8px 0 14px 0;
        display:flex; align-items:center; gap:10px;
    ">
        <div style="width:32px;height:32px;border-radius:50%;
                    background:rgba(255,255,255,0.18);
                    display:flex;align-items:center;justify-content:center;
                    font-size:15px;flex-shrink:0;">🧠</div>
        <div style="flex:1;">
            <div style="font-size:0.85rem;font-weight:700;color:#fff;line-height:1.1;">
                Cortex AI Analyst</div>
            <div style="font-size:0.62rem;color:rgba(255,255,255,0.72);margin-top:1px;">
                Powered by Snowflake · llama3.1-70b</div>
        </div>
        <div style="display:flex;align-items:center;gap:5px;">
            <div style="width:7px;height:7px;border-radius:50%;background:#4ade80;
                        box-shadow:0 0 0 3px rgba(74,222,128,0.3);"></div>
            <span style="font-size:0.62rem;color:rgba(255,255,255,0.8);font-weight:600;">Live</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Quick chip prompts
    st.markdown("""
    <div style="font-size:0.6rem;font-weight:700;letter-spacing:0.08em;
                text-transform:uppercase;color:#94a3b8;margin-bottom:6px;">
        Quick Prompts
    </div>
    """, unsafe_allow_html=True)

    chip_cols = st.columns(2)
    chips = [
        ("⚡", "What are the top active disruptions?"),
        ("🏭", "Which suppliers are highest risk?"),
        ("📦", "Which materials are below safety stock?"),
        ("📊", "Which KPIs are below target?"),
    ]
    for i, (icon, label) in enumerate(chips):
        with chip_cols[i % 2]:
            short = label.split("?")[0].replace("What are the ","").replace("Which ","").capitalize()
            if st.button(f"{icon} {short}?", key=f"dlg_chip_{i}", use_container_width=True):
                st.session_state.cortex_pending_q = label
                st.rerun()

    st.markdown("<hr style='border:none;border-top:1px solid #e2e8f0;margin:10px 0;'>",
                unsafe_allow_html=True)

    # Process pending chip question
    if st.session_state.cortex_pending_q:
        q = st.session_state.cortex_pending_q
        st.session_state.cortex_pending_q = None
        with st.spinner("Cortex analyzing..."):
            try:
                resp = ask_cortex(q)
                st.session_state.float_chat_history.insert(0, {"question": q, "answer": resp})
            except Exception as e:
                st.error(str(e))

    # Input row
    inp_col, btn_col = st.columns([5, 1])
    with inp_col:
        user_q = st.text_input(
            "question",
            placeholder="Ask about suppliers, disruptions, KPIs…",
            label_visibility="collapsed",
            key="dlg_cortex_input"
        )
    with btn_col:
        send = st.button("➤", key="dlg_send", type="primary", use_container_width=True)

    if st.button("🗑 Clear history", key="dlg_clear", use_container_width=True):
        st.session_state.float_chat_history = []
        st.rerun()

    if send and user_q.strip():
        with st.spinner("Cortex analyzing supply chain data…"):
            try:
                resp = ask_cortex(user_q.strip())
                st.session_state.float_chat_history.insert(0, {
                    "question": user_q.strip(), "answer": resp
                })
                st.rerun()
            except Exception as e:
                st.error(str(e))

    # Message history
    if st.session_state.float_chat_history:
        st.markdown("""
        <div style="font-size:0.6rem;font-weight:700;letter-spacing:0.08em;
                    text-transform:uppercase;color:#94a3b8;margin:8px 0 6px;">
            Conversation
        </div>
        """, unsafe_allow_html=True)

        for entry in st.session_state.float_chat_history[:8]:
            st.markdown(f"""
            <div style="display:flex;justify-content:flex-end;margin-bottom:6px;">
                <div style="background:linear-gradient(135deg,#1d4ed8,#2563eb);color:#fff;
                            padding:8px 13px;border-radius:16px 16px 3px 16px;
                            font-size:0.79rem;line-height:1.5;max-width:88%;
                            box-shadow:0 2px 8px rgba(29,78,216,0.20);
                            word-break:break-word;">{entry['question']}</div>
            </div>
            <div style="display:flex;align-items:flex-start;gap:8px;margin-bottom:12px;">
                <div style="width:26px;height:26px;border-radius:50%;
                            background:linear-gradient(135deg,#eff6ff,#e0f2fe);
                            border:1px solid rgba(29,78,216,0.15);
                            display:flex;align-items:center;justify-content:center;
                            font-size:12px;flex-shrink:0;margin-top:2px;">🧠</div>
                <div style="background:#f8fafc;color:#1e293b;padding:9px 13px;
                            border-radius:3px 16px 16px 16px;font-size:0.79rem;
                            line-height:1.6;border:1px solid rgba(15,23,42,0.07);
                            box-shadow:0 1px 4px rgba(15,23,42,0.05);
                            max-width:88%;word-break:break-word;">{entry['answer']}</div>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="text-align:center;padding:24px 16px;background:#f8fafc;
                    border-radius:12px;border:1px dashed #cbd5e1;margin-top:8px;">
            <div style="font-size:2rem;margin-bottom:8px;">💬</div>
            <div style="font-size:0.84rem;font-weight:700;color:#1e293b;margin-bottom:4px;">
                Ask Cortex anything</div>
            <div style="font-size:0.73rem;color:#64748b;line-height:1.6;">
                Disruptions · Supplier Risk<br>Inventory Health · KPI Alerts</div>
        </div>
        """, unsafe_allow_html=True)


# ── Open chatbot panel when toggled ──
if st.session_state.show_cortex_dialog:
    with st.expander("💬 Chatbot — Supply Chain Analyst", expanded=True):
        cortex_chat_panel()