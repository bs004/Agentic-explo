import streamlit as st
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils import api

st.set_page_config(page_title="Agents — AgentOS", page_icon="🤖", layout="wide")

OPENAI_MODELS = ["gpt-4.1", "gpt-4.1-mini", "gpt-4o", "gpt-4o-mini"]
ANTHROPIC_MODELS = ["claude-opus-4-7", "claude-sonnet-4-6", "claude-haiku-4-5-20251001"]
CHANNELS = ["none", "telegram", "slack", "whatsapp"]


# --------------------------------------------------------------------------- #
# Helpers                                                                      #
# --------------------------------------------------------------------------- #

def _model_options(provider: str) -> list[str]:
    return ANTHROPIC_MODELS if provider == "anthropic" else OPENAI_MODELS


def _agent_form(prefix: str, defaults: dict | None = None) -> dict | None:
    """Render agent fields. Returns dict on submit, None if cancelled."""
    d = defaults or {}
    tool_list = []
    try:
        tool_list = [t["name"] for t in api.list_tools()]
    except Exception:
        pass

    with st.form(key=f"agent_form_{prefix}", clear_on_submit=True):
        c1, c2 = st.columns(2)
        name = c1.text_input("Name *", value=d.get("name", ""))
        role = c2.text_input("Role", value=d.get("role", "assistant"))

        system_prompt = st.text_area(
            "System Prompt",
            value=d.get("system_prompt", "You are a helpful assistant."),
            height=120,
        )

        c1, c2 = st.columns(2)
        provider = c1.selectbox(
            "Provider",
            ["openai", "anthropic"],
            index=0 if d.get("provider", "openai") == "openai" else 1,
        )
        model_opts = _model_options(provider)
        saved_model = d.get("model", model_opts[-1])
        model_idx = model_opts.index(saved_model) if saved_model in model_opts else len(model_opts) - 1
        model = c2.selectbox("Model", model_opts, index=model_idx)

        c1, c2, c3 = st.columns(3)
        temperature = c1.slider("Temperature", 0.0, 2.0, float(d.get("temperature", 0.7)), 0.1)
        max_iterations = c2.number_input("Max Iterations", 1, 50, int(d.get("max_iterations", 10)))
        max_tokens = c3.number_input("Max Tokens", 100, 8000, int(d.get("max_tokens", 2000)), 100)

        tools = st.multiselect(
            "Tools",
            options=tool_list,
            default=[t for t in d.get("tools", []) if t in tool_list],
        )

        c1, c2 = st.columns(2)
        memory_enabled = c1.checkbox("Enable memory", value=d.get("memory_enabled", True))
        memory_window = c2.number_input(
            "Memory window", 1, 100, int(d.get("memory_window", 10)),
            disabled=not memory_enabled,
        )

        channel = st.selectbox(
            "Channel",
            CHANNELS,
            index=CHANNELS.index(d.get("channel", "none")) if d.get("channel", "none") in CHANNELS else 0,
        )

        st.markdown("**Schedule** (optional)")
        c1, c2 = st.columns(2)
        schedule_enabled = c1.checkbox("Enable schedule", value=d.get("schedule_enabled", False))
        schedule_cron = c2.text_input(
            "Cron (UTC)", value=d.get("schedule_cron") or "", placeholder="0 9 * * *",
            disabled=not schedule_enabled,
        )
        schedule_input = st.text_input(
            "Scheduled input text", value=d.get("schedule_input") or "",
            disabled=not schedule_enabled,
        )

        submitted = st.form_submit_button("💾 Save Agent", use_container_width=True)

    if submitted:
        if not name.strip():
            st.error("Name is required.")
            return None
        return {
            "name": name.strip(),
            "role": role.strip() or "assistant",
            "system_prompt": system_prompt,
            "provider": provider,
            "model": model,
            "temperature": temperature,
            "max_iterations": int(max_iterations),
            "max_tokens": int(max_tokens),
            "tools": tools,
            "memory_enabled": memory_enabled,
            "memory_window": int(memory_window),
            "channel": channel,
            "schedule_enabled": schedule_enabled,
            "schedule_cron": schedule_cron.strip() or None,
            "schedule_input": schedule_input.strip() or None,
            "guardrails": {},
            "skills": [],
        }
    return None


# --------------------------------------------------------------------------- #
# Page                                                                         #
# --------------------------------------------------------------------------- #

st.title("🤖 Agents")
st.caption("Create and configure AI agents — personality, tools, memory, and channel bindings.")

if "agent_view" not in st.session_state:
    st.session_state.agent_view = "list"   # "list" | "new" | "edit"
if "editing_agent" not in st.session_state:
    st.session_state.editing_agent = None

# ── Load agents ──────────────────────────────────────────────────────────────
try:
    agents = api.list_agents()
except Exception as e:
    st.error(f"Cannot reach backend: {e}")
    st.stop()

# ── View: list ───────────────────────────────────────────────────────────────
if st.session_state.agent_view == "list":
    col_header, col_btn = st.columns([5, 1])
    col_header.markdown(f"**{len(agents)} agent{'s' if len(agents) != 1 else ''}** configured")
    if col_btn.button("＋ New Agent", use_container_width=True):
        st.session_state.agent_view = "new"
        st.rerun()

    if not agents:
        st.info("No agents yet. Click **＋ New Agent** to create your first one.")
    else:
        for agent in agents:
            with st.container(border=True):
                c1, c2, c3 = st.columns([4, 1, 1])

                with c1:
                    st.markdown(f"**{agent['name']}** · `{agent['role']}`")
                    st.caption(
                        f"🔧 {agent['model']}  "
                        f"· tools: {', '.join(agent['tools']) or 'none'}  "
                        f"· channel: {agent['channel']}  "
                        f"· memory: {'on' if agent['memory_enabled'] else 'off'}"
                    )
                    prompt_preview = agent["system_prompt"][:120] + ("…" if len(agent["system_prompt"]) > 120 else "")
                    st.markdown(f"<small style='color:#8b949e'>{prompt_preview}</small>", unsafe_allow_html=True)

                with c2:
                    if st.button("✏️ Edit", key=f"edit_{agent['id']}", use_container_width=True):
                        st.session_state.editing_agent = agent
                        st.session_state.agent_view = "edit"
                        st.rerun()

                with c3:
                    if st.button("🗑️ Delete", key=f"del_{agent['id']}", use_container_width=True):
                        try:
                            api.delete_agent(agent["id"])
                            st.success(f"Deleted '{agent['name']}'")
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))

# ── View: new agent ───────────────────────────────────────────────────────────
elif st.session_state.agent_view == "new":
    st.subheader("New Agent")
    if st.button("← Back to list"):
        st.session_state.agent_view = "list"
        st.rerun()

    payload = _agent_form("new")
    if payload is not None:
        try:
            api.create_agent(payload)
            st.success(f"Agent \"{payload['name']}\" created!")
            st.session_state.agent_view = "list"
            st.rerun()
        except Exception as e:
            st.error(str(e))

# ── View: edit agent ──────────────────────────────────────────────────────────
elif st.session_state.agent_view == "edit":
    agent = st.session_state.editing_agent
    st.subheader(f"Edit Agent — {agent['name']}")
    if st.button("← Back to list"):
        st.session_state.agent_view = "list"
        st.session_state.editing_agent = None
        st.rerun()

    payload = _agent_form("edit", defaults=agent)
    if payload is not None:
        try:
            api.update_agent(agent["id"], payload)
            st.success(f"Agent \"{payload['name']}\" updated!")
            st.session_state.agent_view = "list"
            st.session_state.editing_agent = None
            st.rerun()
        except Exception as e:
            st.error(str(e))
