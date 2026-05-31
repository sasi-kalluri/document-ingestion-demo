import os
import uuid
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

class LogicAppService:
    def __init__(self, payloads_dir=None, content_dir=None):
        base_dir = os.path.dirname(os.path.dirname(__file__))
        self.payloads_dir = payloads_dir or os.path.join(base_dir, 'payloads')
        self.content_dir = content_dir or os.path.join(base_dir, 'content_json')
        
        os.makedirs(self.payloads_dir, exist_ok=True)
        os.makedirs(self.content_dir, exist_ok=True)

    def run_orchestration(self, file_name, file_path, uploader):
        """
        Executes the main orchestration workflow.
        1. Generate and save Payload JSON
        2. Send file to Content Understanding
        3. Save Content JSON
        4. Trigger AI Indexing
        """
        import pipeline_state
        log_pipeline_event("LogicApp", "info", f"Logic App workflow initiated for: {file_name}")
        time.sleep(0.4) # Simulating workflow startup delay

        # Step 1: Create Payload JSON
        event_id = str(uuid.uuid4())
        now = datetime.now()
        payload_data = {
            "event_id": event_id,
            "upload_date": now.strftime("%Y-%m-%d"),
            "upload_time": now.strftime("%H:%M:%S"),
            "uploader": uploader,
            "file_name": file_name,
            "file_location": file_path
        }

        payload_filename = f"{os.path.splitext(file_name)[0]}_{event_id[:8]}.payload.json"
        payload_path = os.path.join(self.payloads_dir, payload_filename)
        
        with open(payload_path, 'w', encoding='utf-8') as f:
            json.dump(payload_data, f, indent=2)

        # Update state with payload info
        pipeline_state.set_payload_path(payload_path)

        log_pipeline_event("LogicApp", "success", f"Step 1/3: Payload JSON created: {payload_filename}", {
            "event_id": event_id,
            "payload_path": payload_path
        })
        time.sleep(0.3)

        # Step 2: Send file to Content Understanding
        log_pipeline_event("LogicApp", "info", f"Step 2/3: Invoking Content Understanding service...")
        
        from content_understanding.service import ContentUnderstandingService
        cu_service = ContentUnderstandingService()
        
        try:
            content_json = cu_service.extract_document_content(file_path)
        except Exception as e:
            log_pipeline_event("LogicApp", "error", f"Step 2/3 Failed: Content extraction failed. Error: {str(e)}")
            pipeline_state.update_node("logic-app", "error")
            pipeline_state.set_overall_status("failed")
            return

        # Step 3: Save Content JSON
        content_filename = f"{os.path.splitext(file_name)[0]}_{event_id[:8]}.content.json"
        content_path = os.path.join(self.content_dir, content_filename)
        
        with open(content_path, 'w', encoding='utf-8') as f:
            json.dump(content_json, f, indent=2)

        # Update state with content info
        pipeline_state.set_content_path(content_path)

        log_pipeline_event("LogicApp", "success", f"Step 3/3: Content JSON saved: {content_filename}", {
            "content_path": content_path
        })
        time.sleep(0.3)

        # Trigger AI Indexing Module
        log_pipeline_event("LogicApp", "info", f"Orchestration workflow invoking AI Indexing Service...")
        
        pipeline_state.update_node("logic-app", "success")
        pipeline_state.update_connector("la-ai", "active")
        pipeline_state.update_node("ai-indexing", "processing")

        try:
            from ai_indexing.service import AIIndexingService
            ai_indexer = AIIndexingService()
            ai_indexer.index_document(payload_path, content_path)
        except Exception as e:
            log_pipeline_event("LogicApp", "error", f"AI Indexing trigger failed. Error: {str(e)}")
            pipeline_state.update_node("ai-indexing", "error")
            pipeline_state.set_overall_status("failed")
            return

        log_pipeline_event("LogicApp", "success", f"Workflow execution successfully finished for {file_name}")
