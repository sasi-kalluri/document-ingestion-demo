import os
import time
import json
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

class APIMService:
    def __init__(self, upload_dir=None):
        if upload_dir is None:
            self.upload_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'uploads')
        else:
            self.upload_dir = upload_dir
        os.makedirs(self.upload_dir, exist_ok=True)

    def process_upload(self, file_name, file_content, api_key=None, uploader="Anonymous"):
        """
        Simulates APIM Gateway ingestion.
        1. Validates API key (simulation)
        2. Validates file extension (PDF, DOCX)
        3. Saves to simulated Storage Account (uploads/)
        4. Triggers Event Grid event
        """
        import pipeline_state
        pipeline_state.reset_state()
        pipeline_state.set_overall_status("running")
        pipeline_state.update_node("apim", "processing")
        
        log_pipeline_event("APIM", "info", f"Received request to upload: {file_name} by {uploader}")
        
        # 1. API Key validation simulation
        # For simulation, any API key starting with 'sec_' or just general bypass is accepted
        if api_key and not api_key.startswith("sec_") and api_key != "default_key":
            log_pipeline_event("APIM", "error", f"Unauthorized request for {file_name}. Invalid API Key.")
            pipeline_state.update_node("apim", "error")
            pipeline_state.set_overall_status("failed")
            raise ValueError("Unauthorized: Invalid API Key")

        # 2. File extension check
        ext = os.path.splitext(file_name)[1].lower()
        if ext not in ['.pdf', '.docx']:
            log_pipeline_event("APIM", "error", f"Unsupported file format {ext} for {file_name}")
            pipeline_state.update_node("apim", "error")
            pipeline_state.set_overall_status("failed")
            raise ValueError("Unsupported Media Type: Only PDF and DOCX files are allowed.")

        # Rate Limiting simulation
        time.sleep(0.3)

        # 3. Save file to storage
        target_path = os.path.join(self.upload_dir, file_name)
        try:
            with open(target_path, 'wb') as f:
                f.write(file_content)
        except Exception as e:
            pipeline_state.update_node("apim", "error")
            pipeline_state.set_overall_status("failed")
            raise e
        
        pipeline_state.update_node("apim", "success")
        pipeline_state.update_connector("apim-storage", "active")
        pipeline_state.update_node("storage", "processing")
        
        log_pipeline_event("APIM", "success", f"Document saved to storage: {file_name}", {
            "file_name": file_name,
            "uploader": uploader,
            "size_bytes": len(file_content),
            "location": target_path
        })
        
        time.sleep(0.3)
        pipeline_state.update_node("storage", "success")
        pipeline_state.update_connector("storage-eg", "active")
        pipeline_state.update_node("eg-upload", "processing")

        # 4. Trigger Event Grid (Upload Trigger)
        # Import dynamically to avoid circular references
        from event_grid.service import event_grid_instance
        
        event_payload = {
            "event_type": "Microsoft.Storage.BlobCreated",
            "subject": f"/blobServices/default/containers/uploads/blobs/{file_name}",
            "data": {
                "file_name": file_name,
                "file_path": target_path,
                "uploader": uploader,
                "size": len(file_content),
                "timestamp": datetime.now().isoformat()
            }
        }
        
        # Publish event asynchronously (or sequentially in our simulation)
        event_grid_instance.publish("uploads", event_payload)
        
        return {
            "status": "success",
            "message": "File successfully uploaded and queued for ingestion",
            "file_path": target_path
        }
