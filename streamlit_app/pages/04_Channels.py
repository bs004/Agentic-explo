import streamlit as st
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils import api

st.set_page_config(page_title="Channels — AgentOS", page_icon="📡", layout="wide")

st.title("📡 Channels")
st.caption("External messaging integrations — let users talk to agents via Telegram, Slack, or WhatsApp.")

try:
    statuses = api.channel_status()
    tg_info = api.telegram_info()
except Exception as e:
    st.error(f"Cannot reach backend: {e}")
    st.stop()

# ── Status cards ──────────────────────────────────────────────────────────────
cols = st.columns(3)
for col, s in zip(cols, statuses):
    with col:
        with st.container(border=True):
            icon = "✅" if s["configured"] else "⚪"
            st.markdown(f"**{icon} {s['channel'].capitalize()}**")
            if s["configured"]:
                st.caption(f"Agent: **{s['agent_name']}**")
            else:
                st.caption("Not configured")

st.markdown("---")

# ── Telegram setup ────────────────────────────────────────────────────────────
tg_status = next((s for s in statuses if s["channel"] == "telegram"), None)

with st.expander("📬 Telegram — Setup Guide", expanded=True):
    if tg_info.get("configured") and tg_status and tg_status["configured"]:
        st.success(
            f"✅ Telegram bot is active and linked to agent **{tg_status['agent_name']}**. "
            "Send a message to your bot to start chatting."
        )
    else:
        st.info("Follow these steps to enable the Telegram channel:")

        steps = [
            ("1", "Open Telegram and search for **@BotFather**"),
            ("2", "Send `/newbot` and follow the prompts to create a new bot"),
            ("3", "Copy the HTTP API token BotFather gives you"),
            ("4", "Add it to your `.env` file: `TELEGRAM_BOT_TOKEN=<token>`"),
            ("5", "In the **Agents** page, set an agent's **Channel** to `telegram`"),
            ("6", "Restart the backend — the bot starts polling automatically"),
        ]
        for num, text in steps:
            st.markdown(f"**{num}.** {text}")

        if not tg_info.get("configured"):
            st.warning("`TELEGRAM_BOT_TOKEN` is not set in `.env` — the bot cannot start until you add it.")
        elif tg_status and not tg_status["configured"]:
            st.warning("Token is configured, but no agent has `channel = telegram` yet. Set one in the Agents page.")

# ── Coming soon ────────────────────────────────────────────────────────────────
st.markdown("---")
c1, c2 = st.columns(2)
with c1:
    with st.container(border=True):
        st.markdown("**🟣 Slack** · Coming soon")
        st.caption("Slack bot integration via the Events API. Agents respond to messages in any channel.")

with c2:
    with st.container(border=True):
        st.markdown("**🟢 WhatsApp** · Coming soon")
        st.caption("WhatsApp Business API. Requires a Meta-approved phone number.")
