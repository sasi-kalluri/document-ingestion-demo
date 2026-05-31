import os
import json
import time
from datetime import datetime

# Helper to write structured logs for the UI pipeline visualizer
def log_pipeline_event(module, status, message, details=None):
    log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'logs')
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, 'pipeline.log')
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "module": module,
        "status": status,
        "message": message,
        "details": details or {}
    }
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(json.dumps(log_entry) + '\n')

def blob_upload_trigger(event_data):
    """
    Simulates an Azure Function triggered by Event Grid (Microsoft.Storage.BlobCreated).
    Exposes an EventGridTrigger configuration.
    Processes the storage event and kicks off the Logic App.
    """
    import pipeline_state
    log_pipeline_event("FunctionApp", "info", "Function triggered by Event Grid BlobCreated event", event_data)

    # Simulate cold start/execution latency
    time.sleep(0.4)

    # Extract details from Event Grid payload
    data = event_data.get("data", {})
    file_name = data.get("file_name")
    file_path = data.get("file_path")
    uploader = data.get("uploader", "Anonymous")

    if not file_name or not file_path:
        log_pipeline_event("FunctionApp", "error", "Missing file metadata in event payload. Aborting trigger.")
        pipeline_state.update_node("function", "error")
        pipeline_state.set_overall_status("failed")
        return

    pipeline_state.update_node("function", "success")
    pipeline_state.update_connector("fa-la", "active")
    pipeline_state.update_node("logic-app", "processing")

    log_pipeline_event("FunctionApp", "success", f"Trigger successfully parsed upload event for: {file_name}", {
        "function_name": "BlobTrigger_DocumentUpload",
        "file_name": file_name,
        "file_path": file_path,
        "uploader": uploader
    })

    # Trigger Logic App workflow orchestrator
    try:
        from logic_app.service import LogicAppService
        logic_app = LogicAppService()
        logic_app.run_orchestration(file_name, file_path, uploader)
    except Exception as e:
        log_pipeline_event("FunctionApp", "error", f"Failed to trigger Logic App workflow. Error: {str(e)}")
        pipeline_state.update_node("logic-app", "error")
        pipeline_state.set_overall_status("failed")
