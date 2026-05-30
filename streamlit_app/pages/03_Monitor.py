import time
import streamlit as st
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils import api

st.set_page_config(page_title="Monitor — AgentOS", page_icon="📊", layout="wide")

LOG_COLORS = {
    "thought":     "#d29922",
    "tool_call":   "#4f6ef7",
    "tool_result": "#39c5cf",
    "message":     "#3fb950",
    "error":       "#f85149",
}
STATUS_ICONS = {
    "pending": "⏳",
    "running": "🔄",
    "completed": "✅",
    "failed": "❌",
}


def _color_log(log: dict) -> str:
    color = LOG_COLORS.get(log.get("log_type", "message"), "#e6edf3")
    ts = log.get("created_at", "")[:19].replace("T", " ")
    agent = log.get("agent_name", "?")
    content = log.get("content", "")
    return (
        f"<span style='color:#555;font-size:11px'>{ts}</span> "
        f"<span style='color:#8b949e'>[{agent}]</span> "
        f"<span style='color:{color}'>{content}</span><br>"
    )


# --------------------------------------------------------------------------- #
# Page                                                                         #
# --------------------------------------------------------------------------- #

st.title("📊 Monitor")
st.caption("Run workflows and watch agents collaborate in real time.")

try:
    workflows = [w for w in api.list_workflows() if not w.get("is_template")]
    executions = api.list_executions()
except Exception as e:
    st.error(f"Cannot reach backend: {e}")
    st.stop()

left, right = st.columns([1, 2])

# ── Left: Run + history ──────────────────────────────────────────────────────
with left:
    with st.container(border=True):
        st.subheader("Run a Workflow")
        if not workflows:
            st.info("No workflows yet — create one in **Workflows**.")
        else:
            wf_names = [w["name"] for w in workflows]
            wf_idx = st.selectbox("Workflow", range(len(wf_names)), format_func=lambda i: wf_names[i])
            selected_wf = workflows[wf_idx]
            input_text = st.text_area("Input", placeholder="What should the agents do?", height=100)
            run_btn = st.button("▶ Run", use_container_width=True, type="primary", disabled=not input_text.strip())

            if run_btn:
                try:
                    execution = api.trigger_execution(selected_wf["id"], input_text.strip())
                    st.session_state["active_exec_id"] = execution["id"]
                    st.session_state["watching"] = True
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

    st.subheader("History")
    if not executions:
        st.caption("No executions yet.")
    else:
        for ex in executions[:20]:
            icon = STATUS_ICONS.get(ex["status"], "❓")
            label = f"{icon} {ex['workflow_name']} — {ex['started_at'][:16].replace('T',' ')}"
            if st.button(label, key=f"hist_{ex['id']}", use_container_width=True):
                st.session_state["active_exec_id"] = ex["id"]
                st.session_state["watching"] = False
                st.rerun()

# ── Right: Live log stream ────────────────────────────────────────────────────
with right:
    active_id = st.session_state.get("active_exec_id")

    if not active_id:
        st.info("Select a workflow and click **▶ Run**, or pick a past execution from history.")
    else:
        # Fetch current execution state
        try:
            execution = api.get_execution(active_id)
        except Exception as e:
            st.error(str(e))
            st.stop()

        icon = STATUS_ICONS.get(execution["status"], "❓")
        st.subheader(f"{icon} {execution['workflow_name']}")
        st.caption(
            f"ID: `{active_id[:8]}…`  "
            f"· trigger: {execution['trigger']}  "
            f"· tokens: {execution['total_tokens']:,}  "
            f"· cost: ${execution['total_cost_usd']:.5f}"
        )

        # Fetch logs
        try:
            logs = api.get_execution_logs(active_id)
        except Exception:
            logs = []

        # Render log stream
        log_html = "".join(_color_log(l) for l in logs)
        if not logs:
            if execution["status"] == "running":
                log_html = "<span style='color:#8b949e;font-size:13px'>Waiting for first event…</span>"
            else:
                log_html = "<span style='color:#8b949e;font-size:13px'>No logs recorded.</span>"

        st.markdown(
            f"""<div style='
                background:#0d1117;border:1px solid #30363d;border-radius:8px;
                padding:14px;font-family:monospace;font-size:12px;line-height:1.8;
                max-height:400px;overflow-y:auto;
            '>{log_html}</div>""",
            unsafe_allow_html=True,
        )

        # Final output
        if execution["output_text"]:
            st.markdown("**Final Output**")
            st.markdown(
                f"""<div style='
                    background:#0d1117;border:1px solid #30363d;border-radius:8px;
                    padding:14px;font-size:13px;color:#e6edf3;
                    max-height:240px;overflow-y:auto;white-space:pre-wrap;
                '>{execution['output_text']}</div>""",
                unsafe_allow_html=True,
            )

        # Auto-refresh while running
        if execution["status"] == "running" and st.session_state.get("watching"):
            with st.spinner("Agents are working…"):
                time.sleep(1)
            st.rerun()

        if execution["status"] in ("completed", "failed"):
            st.session_state["watching"] = False
            if execution["status"] == "completed":
                st.success("Execution completed.")
            else:
                st.error("Execution failed.")
