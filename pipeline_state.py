import os
import json
import threading

STATE_FILE = os.path.join(os.path.dirname(__file__), 'logs', 'pipeline_state.json')
_lock = threading.Lock()

def reset_state():
    with _lock:
        state = {
            "status": "idle",
            "nodes": {
                "apim": "idle",
                "storage": "idle",
                "eg-upload": "idle",
                "function": "idle",
                "logic-app": "idle",
                "ai-indexing": "idle",
                "eg-push": "idle",
                "agent": "idle"
            },
            "connectors": {
                "apim-storage": "inactive",
                "storage-eg": "inactive",
                "eg-fa": "inactive",
                "fa-la": "inactive",
                "la-ai": "inactive",
                "ai-eg": "inactive",
                "eg-agent": "inactive"
            },
            "last_payload_path": None,
            "last_content_path": None
        }
        _save(state)
        return state

def update_node(node, status):
    with _lock:
        state = _load()
        state["nodes"][node] = status
        _save(state)

def update_connector(connector, status):
    with _lock:
        state = _load()
        state["connectors"][connector] = status
        _save(state)

def set_overall_status(status):
    with _lock:
        state = _load()
        state["status"] = status
        _save(state)

def set_payload_path(path):
    with _lock:
        state = _load()
        state["last_payload_path"] = path
        _save(state)

def set_content_path(path):
    with _lock:
        state = _load()
        state["last_content_path"] = path
        _save(state)

def get_state():
    with _lock:
        return _load()

def _load():
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, 'r') as f:
                return json.load(f)
        except:
            pass
    return {
        "status": "idle",
        "nodes": {
            "apim": "idle", "storage": "idle", "eg-upload": "idle", "function": "idle",
            "logic-app": "idle", "ai-indexing": "idle", "eg-push": "idle", "agent": "idle"
        },
        "connectors": {
            "apim-storage": "inactive", "storage-eg": "inactive", "eg-fa": "inactive",
            "fa-la": "inactive", "la-ai": "inactive", "ai-eg": "inactive", "eg-agent": "inactive"
        },
        "last_payload_path": None,
        "last_content_path": None
    }

def _save(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)
