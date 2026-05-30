import streamlit as st
import sys, os

sys.path.insert(0, os.path.dirname(__file__))
from utils import api

st.set_page_config(
    page_title="AgentOS — AI Orchestration Platform",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("🤖 AgentOS")
st.caption("AI Agent Orchestration Platform")

st.markdown("---")

# Backend health
col1, col2 = st.columns([1, 3])
with col1:
    if api.is_backend_up():
        st.success("Backend online")
    else:
        st.error("Backend offline — run `./setup.sh` first")

st.markdown("---")

# Quick stats
try:
    agents = api.list_agents()
    workflows = api.list_workflows()
    executions = api.list_executions()
    user_workflows = [w for w in workflows if not w.get("is_template")]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Agents", len(agents))
    c2.metric("Workflows", len(user_workflows))
    c3.metric("Executions", len(executions))
    completed = sum(1 for e in executions if e["status"] == "completed")
    c4.metric("Completed", completed)

except Exception:
    st.info("Start the backend to see stats: `./setup.sh`")

st.markdown("---")
st.markdown("""
### Quick Start

1. **Agents** → create agents with a name, system prompt, model, and tools
2. **Workflows** → wire agents together; or load one of the 2 pre-built templates
3. **Monitor** → run a workflow and watch the agents collaborate in real time
4. **Channels** → connect an agent to Telegram so users can chat with it directly
""")
