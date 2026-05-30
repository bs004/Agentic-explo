"""Built-in tools available to agents."""
from __future__ import annotations

import json
import datetime
import httpx
from langchain_core.tools import tool

try:
    from duckduckgo_search import DDGS
    _ddgs_available = True
except ImportError:
    _ddgs_available = False


@tool
def web_search(query: str, max_results: int = 5) -> str:
    """Search the web for current information. Returns a list of relevant results."""
    if not _ddgs_available:
        return "Web search unavailable (duckduckgo-search not installed)."
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        if not results:
            return f"No results found for: {query}"
        lines = []
        for r in results:
            lines.append(f"Title: {r.get('title', '')}\nURL: {r.get('href', '')}\nSnippet: {r.get('body', '')}\n")
        return "\n---\n".join(lines)
    except Exception as e:
        return f"Search error: {e}"


@tool
def calculator(expression: str) -> str:
    """Evaluate a mathematical expression. E.g. '2 + 2', '100 * 1.08', 'sqrt(144)'."""
    import math
    safe_globals = {
        "__builtins__": {},
        "abs": abs, "round": round, "min": min, "max": max,
        "sum": sum, "pow": pow,
        **{k: getattr(math, k) for k in dir(math) if not k.startswith("_")},
    }
    try:
        result = eval(expression, safe_globals)  # noqa: S307
        return str(result)
    except Exception as e:
        return f"Calculation error: {e}"


@tool
def get_current_datetime() -> str:
    """Get the current date and time in UTC."""
    return datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")


@tool
def http_get(url: str, params: str = "") -> str:
    """Make an HTTP GET request to a URL. params should be a JSON string."""
    try:
        query_params = json.loads(params) if params.strip() else {}
        with httpx.Client(timeout=10) as client:
            response = client.get(url, params=query_params)
        return response.text[:3000]
    except Exception as e:
        return f"HTTP error: {e}"


@tool
def read_file(path: str) -> str:
    """Read the contents of a local file (relative to the data/ directory)."""
    import os
    safe_path = os.path.join("data", "agent_files", os.path.basename(path))
    try:
        with open(safe_path) as f:
            return f.read()
    except FileNotFoundError:
        return f"File not found: {path}"
    except Exception as e:
        return f"Read error: {e}"


@tool
def write_file(path: str, content: str) -> str:
    """Write content to a local file (relative to the data/agent_files/ directory)."""
    import os
    os.makedirs("data/agent_files", exist_ok=True)
    safe_path = os.path.join("data", "agent_files", os.path.basename(path))
    try:
        with open(safe_path, "w") as f:
            f.write(content)
        return f"File written: {path}"
    except Exception as e:
        return f"Write error: {e}"


TOOL_REGISTRY: dict[str, object] = {
    "web_search": web_search,
    "calculator": calculator,
    "get_current_datetime": get_current_datetime,
    "http_get": http_get,
    "read_file": read_file,
    "write_file": write_file,
}

TOOL_DESCRIPTIONS: dict[str, str] = {
    "web_search": "Search the web for real-time information",
    "calculator": "Evaluate mathematical expressions",
    "get_current_datetime": "Get the current UTC date and time",
    "http_get": "Make HTTP GET requests to external APIs",
    "read_file": "Read files from the agent data directory",
    "write_file": "Write files to the agent data directory",
}


def get_tools_for_agent(tool_names: list[str]) -> list:
    return [TOOL_REGISTRY[name] for name in tool_names if name in TOOL_REGISTRY]
