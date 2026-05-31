import os
import json
import threading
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

class EventGridSimulator:
    def __init__(self):
        self._subscribers = {}
        self._lock = threading.Lock()

    def subscribe(self, topic, handler):
        """
        Registers a callback handler for a specific event topic.
        """
        with self._lock:
            if topic not in self._subscribers:
                self._subscribers[topic] = []
            self._subscribers[topic].append(handler)
        log_pipeline_event("EventGrid", "info", f"New handler registered for topic: {topic}")

    def publish(self, topic, event_data):
        """
        Publishes an event to a topic. Handlers are executed in separate threads
        to simulate the asynchronous behavior of Azure Event Grid.
        """
        import pipeline_state
        if topic == "uploads":
            pipeline_state.update_node("eg-upload", "success")
            pipeline_state.update_connector("eg-fa", "active")
            pipeline_state.update_node("function", "processing")
        elif topic == "push_trigger":
            pipeline_state.update_node("eg-push", "success")
            pipeline_state.update_connector("eg-agent", "active")
            pipeline_state.update_node("agent", "processing")

        log_pipeline_event("EventGrid", "info", f"Event published to topic '{topic}'", event_data)
        
        with self._lock:
            handlers = list(self._subscribers.get(topic, []))
        
        if not handlers:
            log_pipeline_event("EventGrid", "info", f"No active subscribers for topic '{topic}'")
            return

        for handler in handlers:
            # Spawn a thread to simulate async cloud event processing
            thread = threading.Thread(
                target=self._dispatch_event,
                args=(handler, topic, event_data),
                daemon=True
            )
            thread.start()

    def _dispatch_event(self, handler, topic, event_data):
        try:
            # Simulate network/routing latency
            time.sleep(0.5)
            log_pipeline_event("EventGrid", "success", f"Dispatching event for topic '{topic}' to subscriber: {handler.__name__}")
            handler(event_data)
        except Exception as e:
            log_pipeline_event("EventGrid", "error", f"Failed dispatching topic '{topic}' to {handler.__name__}. Error: {str(e)}")

# Global singleton instance of Event Grid for app-wide import
event_grid_instance = EventGridSimulator()
