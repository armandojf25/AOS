"""AOS Operations Dashboard — Streamlit.

Provides real-time monitoring, approval management, and agent control.
"""

import json
import time
from datetime import datetime

import streamlit as st
import httpx

# --- Configuration ---
API_URL = "http://localhost:8080/api/v1"
st.set_page_config(page_title="AOS Dashboard", page_icon="🤖", layout="wide")

# --- Sidebar ---
st.sidebar.title("🤖 AOS Dashboard")
page = st.sidebar.radio("Navigation", [
    "Overview",
    "Agents",
    "Tasks",
    "Cost Accounting",
    "Approvals",
    "Memory",
    "Traces",
])


def api_get(path: str) -> dict | list | None:
    """Safe API GET request."""
    try:
        resp = httpx.get(f"{API_URL}{path}", timeout=5)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


# --- Pages ---

if page == "Overview":
    st.title("System Overview")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Agents", "3", help="Active agent instances")
    with col2:
        st.metric("Tasks (24h)", "0", help="Tasks processed today")
    with col3:
        st.metric("Cost (24h)", "$0.00", help="Total cost today")
    with col4:
        st.metric("Pending Approvals", "0", help="Awaiting human review")

    st.subheader("Architecture")
    st.markdown("""
    ```
    Client → Gateway (Rust/Axum) → NATS JetStream → Sidecar (Rust)
                                                       ↓ IPC (UDS+MsgPack)
                                                   Orchestrator (Python/LangGraph)
                                                       ↓
                                              Specialist Agents
                                           (Researcher, Coder, Writer)
    ```
    """)

    st.subheader("Provider Status")
    st.json({
        "openai": {"status": "not_configured", "detected": False},
        "anthropic": {"status": "not_configured", "detected": False},
        "ollama": {"status": "available", "detected": True},
        "mock": {"status": "active", "detected": True},
    })


elif page == "Agents":
    st.title("Agent Registry")

    agents = api_get("/agents")
    if agents:
        for agent in agents:
            with st.expander(f"🤖 {agent['name']} — {agent.get('status', 'active')}"):
                st.json(agent)
    else:
        st.info("No agents connected. Start the system with `make dev`.")

    st.subheader("Hot-Swap Agent")
    with st.form("hot_swap"):
        agent_name = st.selectbox("Agent", ["researcher", "coder", "writer"])
        new_version = st.text_input("New Version", "2.0.0")
        submitted = st.form_submit_button("Deploy New Version")
        if submitted:
            st.success(f"Deploying {agent_name} v{new_version}...")


elif page == "Tasks":
    st.title("Task Management")

    with st.form("new_task"):
        query = st.text_area("Query", placeholder="Enter a task for the agents...")
        col1, col2 = st.columns(2)
        with col1:
            max_iter = st.number_input("Max Iterations", 1, 10, 3)
        with col2:
            mock_mode = st.checkbox("Mock Mode", True)
        submitted = st.form_submit_button("Submit Task")
        if submitted and query:
            st.info(f"Task submitted: {query[:100]}...")

    st.subheader("Recent Tasks")
    st.dataframe({"Task ID": [], "Status": [], "Duration": [], "Cost": []})


elif page == "Cost Accounting":
    st.title("Cost Accounting")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Cost", "$0.00")
    with col2:
        st.metric("Input Tokens", "0")
    with col3:
        st.metric("Output Tokens", "0")

    st.subheader("Cost by Agent")
    st.bar_chart({"researcher": 0, "coder": 0, "writer": 0})

    st.subheader("Cost by Model")
    st.bar_chart({"gpt-4o": 0, "mock": 0})


elif page == "Approvals":
    st.title("Human-in-the-Loop Approvals")

    st.info("No pending approvals. The system will pause here when an agent requests a sensitive action.")

    st.subheader("Approval History")
    st.dataframe({
        "Request ID": [],
        "Agent": [],
        "Action": [],
        "Level": [],
        "Status": [],
        "Resolved By": [],
    })


elif page == "Memory":
    st.title("Agent Memory")

    tab1, tab2 = st.tabs(["Working Memory (NATS KV)", "Semantic Memory (ChromaDB)"])

    with tab1:
        st.info("Working memory entries per agent (TTL-based, fast access)")
        st.dataframe({"Agent": [], "Key": [], "Value": [], "TTL": []})

    with tab2:
        st.info("Long-term semantic memory with similarity search")
        search_query = st.text_input("Search semantic memory", placeholder="Enter search query...")
        if search_query:
            st.write("No results found.")


elif page == "Traces":
    st.title("Trace Explorer")

    st.info("Select a trace to view the full span tree with cost breakdown.")
    st.dataframe({
        "Trace ID": [],
        "Duration (ms)": [],
        "Total Cost": [],
        "Spans": [],
        "Status": [],
    })
