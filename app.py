import os
import json

from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize Flask
app = Flask(__name__)

# Ensure core folders exist
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FOLDERS = ['uploads', 'payloads', 'content_json', 'vector_db', 'logs']
for folder in FOLDERS:
    os.makedirs(os.path.join(BASE_DIR, folder), exist_ok=True)

# Register Event Grid subscriptions on application startup
def init_event_grid_subscriptions():
    try:
        from event_grid.service import event_grid_instance
        from function_app.service import blob_upload_trigger
        from agent.service import register_agent_subscriptions
        
        # Subscribe Function App to the Storage 'uploads' event topic
        event_grid_instance.subscribe("uploads", blob_upload_trigger)
        
        # Subscribe Agent to the AI Indexing 'push_trigger' event topic
        register_agent_subscriptions()
        
        print("[SYSTEM] Event Grid subscribers registered successfully.")
    except Exception as e:
        print(f"[SYSTEM] ERROR initializing Event Grid subscriptions: {str(e)}")

init_event_grid_subscriptions()

# ----------------------------------------------------
# Dashboard & Page Routes
# ----------------------------------------------------
@app.route('/')
def index():
    return render_template('index.html')

# ----------------------------------------------------
# API Routes
# ----------------------------------------------------
@app.route('/api/upload', methods=['POST'])
def api_upload():
    """
    APIM Upload endpoint. Sends the file stream directly to APIM service.
    """
    if 'file' not in request.files:
        return jsonify({"status": "error", "message": "No file uploaded"}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"status": "error", "message": "Selected file has no filename"}), 400

    uploader = request.form.get('uploader', 'User')
    api_key = request.form.get('api_key', '')
    
    file_name = file.filename
    file_content = file.read()

    try:
        from apim.service import APIMService
        apim = APIMService()
        result = apim.process_upload(
            file_name=file_name,
            file_content=file_content,
            api_key=api_key,
            uploader=uploader
        )
        return jsonify(result)
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server processing failed: {str(e)}"}), 500

@app.route('/api/pipeline/status', methods=['GET'])
def api_pipeline_status():
    """
    Returns the visual layout statuses of nodes and connector lines,
    as well as parsing the last active payload/content JSONs.
    """
    import pipeline_state
    state = pipeline_state.get_state()

    # Load Payload JSON content if available
    payload_data = None
    if state.get("last_payload_path") and os.path.exists(state["last_payload_path"]):
        try:
            with open(state["last_payload_path"], 'r', encoding='utf-8') as f:
                payload_data = json.load(f)
        except:
            pass

    # Load Content JSON content if available
    content_data = None
    if state.get("last_content_path") and os.path.exists(state["last_content_path"]):
        try:
            with open(state["last_content_path"], 'r', encoding='utf-8') as f:
                content_data = json.load(f)
        except:
            pass

    return jsonify({
        "status": state.get("status", "idle"),
        "nodes": state.get("nodes", {}),
        "connectors": state.get("connectors", {}),
        "payload_data": payload_data,
        "content_data": content_data
    })

@app.route('/api/pipeline/logs', methods=['GET'])
def api_pipeline_logs():
    """
    Fetches raw pipeline logs starting from a specific line offset.
    This enables real-time terminal log streaming in the client.
    """
    offset = request.args.get('offset', 0, type=int)
    log_file = os.path.join(BASE_DIR, 'logs', 'pipeline.log')
    
    logs = []
    next_offset = offset

    if os.path.exists(log_file):
        try:
            with open(log_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                next_offset = len(lines)
                
                # Fetch lines starting from offset
                for line in lines[offset:]:
                    if line.strip():
                        logs.append(json.loads(line.strip()))
        except Exception as e:
            logs.append({"module": "SYSTEM", "status": "error", "message": f"Log read error: {str(e)}"})
            
    return jsonify({
        "logs": logs,
        "next_offset": next_offset
    })

@app.route('/api/agent/query', methods=['POST'])
def api_agent_query():
    """
    Queries the Retrieval Agent. Grabs grounded document contexts and queries LLM.
    """
    data = request.json or {}
    query_text = data.get("query")
    if not query_text:
        return jsonify({"status": "error", "message": "Missing 'query' field in request"}), 400

    try:
        from agent.service import agent_instance
        result = agent_instance.query(query_text)
        return jsonify(result)
    except Exception as e:
        return jsonify({"status": "error", "message": f"Agent query failed: {str(e)}"}), 500

@app.route('/api/faiss/stats', methods=['GET'])
def api_faiss_stats():
    """
    Retrieves vector DB collection details.
    """
    try:
        from ai_indexing.service import LocalVectorDatabase
        db = LocalVectorDatabase()
        
        # Unique documents count
        unique_docs = set()
        for meta in db.metadata:
            if "file_name" in meta:
                unique_docs.add(meta["file_name"])

        # Determine mode
        openai_key = os.getenv("OPENAI_API_KEY")
        force_offline = os.getenv("FORCE_OFFLINE", "false").lower() == "true"
        mode = "Azure/Standard OpenAI" if (openai_key and not force_offline) else "TF-IDF Offline Fallback"

        # List metadata chunks (only basic info to save payload size)
        items = []
        for idx, meta in enumerate(db.metadata):
            items.append({
                "file_name": meta.get("file_name", "Unknown"),
                "page_number": meta.get("page_number", 1),
                "chunk_index": meta.get("chunk_index", 0)
            })

        return jsonify({
            "doc_count": len(unique_docs),
            "chunk_count": len(db.metadata),
            "embedding_mode": mode,
            "items": items
        })
    except Exception as e:
        return jsonify({"status": "error", "message": f"Failed to gather FAISS stats: {str(e)}"}), 500

if __name__ == '__main__':
    # Reset pipeline state on start
    import pipeline_state
    pipeline_state.reset_state()
    
    port = int(os.getenv("PORT", 5000))
    app.run(host='127.0.0.1', port=port, debug=True)
