import streamlit as st
import sys, os, uuid
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils import api

st.set_page_config(page_title="Workflows — AgentOS", page_icon="🔗", layout="wide")

CONDITIONS = ["always", "on_success", "on_failure", "on_keyword:success", "on_keyword:error", "on_keyword:done"]


# --------------------------------------------------------------------------- #
# Graph visualisation (streamlit-agraph)                                      #
# --------------------------------------------------------------------------- #

def _render_graph(nodes: list[dict], edges: list[dict], agents_by_id: dict):
    try:
        from streamlit_agraph import agraph, Node, Edge, Config  # type: ignore
        g_nodes = [
            Node(
                id=n["id"],
                label=agents_by_id.get(n.get("agent_id"), {}).get("name", n["id"]),
                size=30,
                color="#4f6ef7",
                font={"color": "#e6edf3"},
            )
            for n in nodes
        ]
        g_edges = [
            Edge(
                source=e["source"],
                target=e["target"],
                label=e.get("condition", "always"),
            )
            for e in edges
        ]
        config = Config(
            width=750,
            height=280,
            directed=True,
            physics=False,
            hierarchical=False,
        )
        agraph(nodes=g_nodes, edges=g_edges, config=config)
    except ImportError:
        # Fallback: plain text description when agraph isn't installed
        st.caption("Install `streamlit-agraph` for graph visualization.")
        for n in nodes:
            name = agents_by_id.get(n.get("agent_id"), {}).get("name", n["id"])
            targets = [
                f"{e['target']} [{e.get('condition','always')}]"
                for e in edges if e["source"] == n["id"]
            ]
            line = f"**{name}**" + (f" → {', '.join(targets)}" if targets else " → END")
            st.markdown(line)


# --------------------------------------------------------------------------- #
# Workflow builder UI                                                          #
# --------------------------------------------------------------------------- #

def _workflow_builder(wf: dict, agents: list[dict]):
    agents_by_id = {a["id"]: a for a in agents}
    agent_name_to_id = {a["name"]: a["id"] for a in agents}
    agent_names = [a["name"] for a in agents]

    # Use session state for in-progress edits
    ss_key = f"wf_edit_{wf['id']}"
    if ss_key not in st.session_state:
        st.session_state[ss_key] = {
            "nodes": list(wf.get("nodes", [])),
            "edges": list(wf.get("edges", [])),
        }
    state = st.session_state[ss_key]
    nodes: list[dict] = state["nodes"]
    edges: list[dict] = state["edges"]

    node_agent_names = [
        agents_by_id.get(n.get("agent_id"), {}).get("name", f"?{n['id']}")
        for n in nodes
    ]

    # ── Tabs ──────────────────────────────────────────────────────────────
    t_graph, t_nodes, t_edges = st.tabs(["🗺️ Graph", "🤖 Nodes (Agents)", "🔗 Edges (Connections)"])

    # Graph tab
    with t_graph:
        if nodes:
            _render_graph(nodes, edges, agents_by_id)
        else:
            st.info("Add agents in the **Nodes** tab to see the graph.")

    # Nodes tab
    with t_nodes:
        st.markdown("**Agents currently in this workflow:**")
        if not nodes:
            st.caption("None — add one below.")
        for i, node in enumerate(nodes):
            name = agents_by_id.get(node.get("agent_id"), {}).get("name", node["id"])
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{i+1}.** {name}")
            if c2.button("Remove", key=f"rm_node_{node['id']}"):
                # Also remove edges that reference this node
                state["nodes"] = [n for n in nodes if n["id"] != node["id"]]
                state["edges"] = [
                    e for e in edges
                    if e["source"] != node["id"] and e["target"] != node["id"]
                ]
                st.rerun()

        st.markdown("---")
        st.markdown("**Add an agent:**")
        if agents:
            with st.form(key=f"add_node_{wf['id']}"):
                selected_name = st.selectbox("Agent", agent_names)
                if st.form_submit_button("＋ Add to workflow"):
                    agent_id = agent_name_to_id[selected_name]
                    new_id = f"node_{uuid.uuid4().hex[:8]}"
                    state["nodes"].append({
                        "id": new_id,
                        "agent_id": agent_id,
                        "position": {"x": 100 + len(nodes) * 220, "y": 200},
                        "data": {"label": selected_name},
                    })
                    st.rerun()
        else:
            st.caption("No agents found. Create one in the **Agents** page first.")

    # Edges tab
    with t_edges:
        st.markdown("**Current connections:**")
        if not edges:
            st.caption("None — add one below.")
        for edge in edges:
            src_name = agents_by_id.get(
                next((n["agent_id"] for n in nodes if n["id"] == edge["source"]), ""), {}
            ).get("name", edge["source"])
            tgt_name = agents_by_id.get(
                next((n["agent_id"] for n in nodes if n["id"] == edge["target"]), ""), {}
            ).get("name", edge["target"])
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{src_name}** → `{edge.get('condition','always')}` → **{tgt_name}**")
            if c2.button("Remove", key=f"rm_edge_{edge['id']}"):
                state["edges"] = [e for e in edges if e["id"] != edge["id"]]
                st.rerun()

        if len(nodes) >= 2:
            st.markdown("---")
            st.markdown("**Add a connection:**")
            with st.form(key=f"add_edge_{wf['id']}"):
                c1, c2, c3 = st.columns(3)
                src = c1.selectbox("From", node_agent_names, key=f"edge_src_{wf['id']}")
                condition = c2.selectbox("Condition", CONDITIONS, key=f"edge_cond_{wf['id']}")
                targets = [n for n in node_agent_names if n != src]
                tgt = c3.selectbox("To", targets if targets else node_agent_names)
                if st.form_submit_button("＋ Add connection"):
                    src_node = nodes[node_agent_names.index(src)]
                    tgt_node_name = tgt
                    tgt_node = nodes[node_agent_names.index(tgt_node_name)]
                    state["edges"].append({
                        "id": f"edge_{uuid.uuid4().hex[:8]}",
                        "source": src_node["id"],
                        "target": tgt_node["id"],
                        "condition": condition,
                        "label": condition,
                    })
                    st.rerun()
        elif nodes:
            st.caption("Add at least 2 agents to define connections.")

    # Save / discard
    st.markdown("---")
    c1, c2 = st.columns(2)
    if c1.button("💾 Save workflow", use_container_width=True, type="primary"):
        try:
            api.update_workflow(wf["id"], {"nodes": state["nodes"], "edges": state["edges"]})
            st.success("Workflow saved!")
            del st.session_state[ss_key]
            st.rerun()
        except Exception as e:
            st.error(str(e))

    if c2.button("↩ Discard changes", use_container_width=True):
        del st.session_state[ss_key]
        st.rerun()


# --------------------------------------------------------------------------- #
# Page                                                                         #
# --------------------------------------------------------------------------- #

st.title("🔗 Workflows")
st.caption("Wire agents into collaborative pipelines with conditional routing.")

if "wf_view" not in st.session_state:
    st.session_state.wf_view = "list"
if "active_wf" not in st.session_state:
    st.session_state.active_wf = None

try:
    workflows = api.list_workflows()
    agents = api.list_agents()
    templates = api.list_templates()
except Exception as e:
    st.error(f"Cannot reach backend: {e}")
    st.stop()

user_wfs = [w for w in workflows if not w.get("is_template")]

# ── List view ────────────────────────────────────────────────────────────────
if st.session_state.wf_view == "list":

    # Templates section
    if templates:
        st.subheader("📦 Pre-built Templates")
        for tmpl in templates:
            with st.container(border=True):
                c1, c2 = st.columns([5, 1])
                c1.markdown(f"**{tmpl['name']}**")
                c1.caption(f"{tmpl['description']}  ·  {len(tmpl['nodes'])} agents · {len(tmpl['edges'])} edges")
                if c2.button("Use", key=f"tmpl_{tmpl['id']}", use_container_width=True):
                    try:
                        new_wf = api.create_workflow({
                            "name": f"{tmpl['name']} (copy)",
                            "description": tmpl["description"],
                            "nodes": tmpl["nodes"],
                            "edges": tmpl["edges"],
                        })
                        st.session_state.active_wf = new_wf
                        st.session_state.wf_view = "builder"
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))

        st.markdown("---")

    # User workflows
    c_head, c_btn = st.columns([5, 1])
    c_head.subheader("My Workflows")
    if c_btn.button("＋ New", use_container_width=True):
        st.session_state.wf_view = "new"
        st.rerun()

    if not user_wfs:
        st.info("No workflows yet. Create one or use a template above.")
    else:
        for wf in user_wfs:
            with st.container(border=True):
                c1, c2, c3 = st.columns([4, 1, 1])
                c1.markdown(f"**{wf['name']}**")
                c1.caption(
                    f"{wf.get('description') or '—'}  "
                    f"· {len(wf['nodes'])} agents · {len(wf['edges'])} edges"
                )
                if c2.button("⚙️ Edit", key=f"edit_wf_{wf['id']}", use_container_width=True):
                    st.session_state.active_wf = wf
                    st.session_state.wf_view = "builder"
                    st.rerun()
                if c3.button("🗑️ Delete", key=f"del_wf_{wf['id']}", use_container_width=True):
                    try:
                        api.delete_workflow(wf["id"])
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))

# ── New workflow form ─────────────────────────────────────────────────────────
elif st.session_state.wf_view == "new":
    st.subheader("New Workflow")
    if st.button("← Back"):
        st.session_state.wf_view = "list"
        st.rerun()

    with st.form("new_wf_form"):
        name = st.text_input("Name *")
        desc = st.text_input("Description")
        submitted = st.form_submit_button("Create & open builder")

    if submitted:
        if not name.strip():
            st.error("Name is required.")
        else:
            try:
                new_wf = api.create_workflow({"name": name.strip(), "description": desc.strip(), "nodes": [], "edges": []})
                st.session_state.active_wf = new_wf
                st.session_state.wf_view = "builder"
                st.rerun()
            except Exception as e:
                st.error(str(e))

# ── Builder view ──────────────────────────────────────────────────────────────
elif st.session_state.wf_view == "builder":
    wf = st.session_state.active_wf
    c1, c2 = st.columns([1, 5])
    if c1.button("← Back"):
        st.session_state.wf_view = "list"
        st.session_state.active_wf = None
        st.rerun()
    c2.subheader(f"Workflow: {wf['name']}")

    _workflow_builder(wf, agents)
