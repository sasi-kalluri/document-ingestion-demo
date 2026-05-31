import os
import json
import time
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables, overriding system-level variables if specified in .env
load_dotenv(override=True)

from ai_indexing.service import LocalVectorDatabase, SimpleTFIDF, AIIndexingService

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

class AgentService:
    def __init__(self):
        self.db = LocalVectorDatabase()

    def handle_push_trigger(self, event_data):
        """
        Subscribed to Event Grid 'push_trigger' topic.
        Fires automatically when a document is fully indexed.
        """
        data = event_data.get("data", {})
        file_name = data.get("file_name")
        payload_path = data.get("payload_path")
        content_path = data.get("content_path")

        import pipeline_state
        log_pipeline_event("Agent", "info", f"Agent received push notification for: {file_name}")
        time.sleep(0.3)

        # 1. Read Payload JSON
        try:
            with open(payload_path, 'r', encoding='utf-8') as f:
                payload = json.load(f)
            log_pipeline_event("Agent", "success", f"Agent successfully ingested Payload JSON metadata", payload)
        except Exception as e:
            log_pipeline_event("Agent", "error", f"Agent failed to read Payload JSON. Error: {str(e)}")
            pipeline_state.update_node("agent", "error")
            pipeline_state.set_overall_status("failed")
            return

        # 2. Log readiness
        log_pipeline_event("Agent", "success", f"Agent knowledge base updated. Ready to answer questions on: {file_name}", {
            "file_name": file_name,
            "content_source": content_path
        })
        
        pipeline_state.update_node("agent", "success")
        pipeline_state.set_overall_status("completed")

    def query(self, question, top_k=3):
        """
        Processes a user question:
        1. Embed the query
        2. Search local FAISS database for relevant chunks
        3. Formulate LLM prompt
        4. Synthesize final answer (OpenAI or Mock RAG Fallback)
        """
        log_pipeline_event("Agent", "info", f"Received user query: '{question}'")
        self.db.load() # Refresh vector DB

        if not self.db.vectors:
            log_pipeline_event("Agent", "warning", "Query failed: Vector database is empty.")
            return {
                "answer": "I don't have any documents indexed yet. Please upload a PDF or DOCX file first!",
                "sources": []
            }

        # 1. Embed query
        openai_key = os.getenv("OPENAI_API_KEY")
        force_offline = os.getenv("FORCE_OFFLINE", "false").lower() == "true"
        use_openai = openai_key and not force_offline
        
        query_vector = None
        if use_openai:
            try:
                from openai import OpenAI
                client = OpenAI(api_key=openai_key)
                response = client.embeddings.create(
                    input=[question],
                    model="text-embedding-3-small"
                )
                query_vector = response.data[0].embedding
            except Exception as e:
                log_pipeline_event("Agent", "warning", f"Failed to generate query embedding via OpenAI: {str(e)}. Falling back to TF-IDF.")
                use_openai = False

        if not use_openai:
            # Fallback to TF-IDF
            tfidf = SimpleTFIDF(self.db.vocabulary, self.db.idf)
            query_vector = tfidf.transform(question)

        # 2. Search FAISS index
        search_results = self.db.search(query_vector, top_k=top_k)
        
        if not search_results:
            log_pipeline_event("Agent", "warning", "No relevant chunks found in search index.")
            return {
                "answer": "I couldn't find any relevant information in the uploaded documents to answer your question.",
                "sources": []
            }

        # 3. Retrieve chunks and construct context
        context_chunks = []
        sources = []
        for score, meta in search_results:
            # We want to ignore very low similarity scores if using TF-IDF (e.g. score == 0)
            if not use_openai and score <= 0:
                continue
            context_chunks.append(f"Source Document: {meta['file_name']} (Page {meta['page_number']})\nContent: {meta['text']}")
            sources.append({
                "file_name": meta['file_name'],
                "page_number": meta['page_number'],
                "text": meta['text'],
                "score": round(score, 4)
            })

        if not context_chunks:
             return {
                "answer": "I couldn't find any documents matching the keywords in your query.",
                "sources": []
            }

        context_str = "\n\n---\n\n".join(context_chunks)

        # 4. Request answer from LLM
        answer = ""
        if use_openai:
            try:
                log_pipeline_event("Agent", "info", "Sending grounded context to OpenAI Chat Completion...")
                from openai import OpenAI
                client = OpenAI(api_key=openai_key)
                prompt = (
                    "You are a professional Azure Ingestion Agent. Use ONLY the following retrieved document context "
                    "to answer the question. Cite the page number and document name in your answer where appropriate. "
                    "If the answer cannot be found in the context, say you do not know.\n\n"
                    f"CONTEXT:\n{context_str}\n\n"
                    f"QUESTION: {question}"
                )
                
                chat_response = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.2
                )
                answer = chat_response.choices[0].message.content
                log_pipeline_event("Agent", "success", "Successfully generated response from OpenAI Chat Completion.")
            except Exception as e:
                log_pipeline_event("Agent", "warning", f"OpenAI Chat Completion failed: {str(e)}. Falling back to local synthesizer.")
                answer = self._generate_mock_rag_answer(question, sources)
        else:
            log_pipeline_event("Agent", "info", "Offline mode active. Running local mock RAG synthesizer...")
            answer = self._generate_mock_rag_answer(question, sources)

        return {
            "answer": answer,
            "sources": sources
        }

    def _generate_mock_rag_answer(self, question, sources):
        """
        Simulates an intelligent agent synthesizing a response from context
        using a keyword-based rule synthesizer.
        """
        time.sleep(0.8) # Simulate thinking time
        
        # Best source chunk
        best_source = sources[0]
        text = best_source["text"]
        doc = best_source["file_name"]
        page = best_source["page_number"]
        
        # Attempt to extract a specific sentence or context containing key terms
        # Split text into sentences
        sentences = [s.strip() for s in text.replace('!', '.').replace('?', '.').split('.') if s.strip()]
        
        # Try to find a sentence matching any words in the question
        q_words = [w.lower() for w in question.split() if len(w) > 4]
        best_sentence = text
        max_matches = 0
        
        for sent in sentences:
            matches = sum(1 for w in q_words if w in sent.lower())
            if matches > max_matches:
                max_matches = matches
                best_sentence = sent

        # Create a professional-looking summary synthesis
        answer_parts = [
            f"Based on the indexed document **{doc}** (Page {page}), here is the relevant information:",
            f"\n> \"... {best_sentence} ...\"",
            f"\n*Summary:* The document details that this section is related to the query \"*{question}*\". If you need more details, please review the full text of page {page}."
        ]
        
        log_pipeline_event("Agent", "success", f"Generated local mock answer using context from {doc} (Page {page}).")
        return "\n".join(answer_parts)

# Initialize Agent and register with Event Grid on startup
agent_instance = AgentService()

# Dynamic subscription helper
def register_agent_subscriptions():
    from event_grid.service import event_grid_instance
    event_grid_instance.subscribe("push_trigger", agent_instance.handle_push_trigger)
