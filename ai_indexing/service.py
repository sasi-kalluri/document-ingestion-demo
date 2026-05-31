import os
import json
import math
import re
import time
from datetime import datetime
import numpy as np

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

class SimpleTFIDF:
    def __init__(self, vocabulary=None, idf=None):
        self.vocabulary = vocabulary or {}
        self.idf = idf or {}

    def fit_transform(self, corpus):
        """
        corpus: list of strings (documents/chunks).
        Fits vocabulary and idf, returns a list of TF-IDF vectors (as lists of floats).
        """
        tokenized_corpus = []
        doc_counts = {}
        
        for doc in corpus:
            words = [w.lower() for w in re.findall(r'\b\w{2,}\b', doc)]
            tokenized_corpus.append(words)
            unique_words = set(words)
            for w in unique_words:
                doc_counts[w] = doc_counts.get(w, 0) + 1
        
        all_words = sorted(list(doc_counts.keys()))
        self.vocabulary = {word: idx for idx, word in enumerate(all_words)}
        
        N = len(corpus)
        self.idf = {}
        for word, count in doc_counts.items():
            # Standard smooth IDF: ln((1 + N) / (1 + count)) + 1
            self.idf[word] = math.log((1 + N) / (1 + count)) + 1.0
            
        vectors = []
        for words in tokenized_corpus:
            vectors.append(self._vectorize(words))
        return vectors

    def transform(self, text):
        """
        text: string.
        Returns a single TF-IDF vector (as a list of floats) for the given text.
        """
        words = [w.lower() for w in re.findall(r'\b\w{2,}\b', text)]
        return self._vectorize(words)

    def _vectorize(self, words):
        if not self.vocabulary:
            return []
        
        tf = {}
        for w in words:
            if w in self.vocabulary:
                tf[w] = tf.get(w, 0) + 1
                
        vector = [0.0] * len(self.vocabulary)
        for w, count in tf.items():
            idx = self.vocabulary[w]
            vector[idx] = count * self.idf.get(w, 1.0)
            
        return vector

class LocalVectorDatabase:
    def __init__(self, db_dir=None):
        if db_dir is None:
            self.db_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'vector_db')
        else:
            self.db_dir = db_dir
        self.index_path = os.path.join(self.db_dir, 'index.json')
        self.vectors = []
        self.metadata = []
        self.vocabulary = {}
        self.idf = {}
        self.load()

    def load(self):
        if os.path.exists(self.index_path):
            try:
                with open(self.index_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.vectors = data.get("vectors", [])
                    self.metadata = data.get("metadata", [])
                    self.vocabulary = data.get("vocabulary", {})
                    self.idf = data.get("idf", {})
            except Exception as e:
                print(f"[DB ERROR] Failed to load vector database: {e}")
                self.vectors = []
                self.metadata = []
                self.vocabulary = {}
                self.idf = {}

    def save(self):
        os.makedirs(self.db_dir, exist_ok=True)
        try:
            data = {
                "vectors": self.vectors,
                "metadata": self.metadata,
                "vocabulary": self.vocabulary,
                "idf": self.idf
            }
            with open(self.index_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"[DB ERROR] Failed to save vector database: {e}")

    def add_items(self, new_vectors, new_metadata):
        self.vectors.extend(new_vectors)
        self.metadata.extend(new_metadata)
        self.save()

    def search(self, query_vector, top_k=3):
        """
        Simulates FAISS cosine similarity search.
        Handles vector dimension mismatches safely.
        """
        if not self.vectors:
            return []

        q_vec = np.array(query_vector)
        q_norm = np.linalg.norm(q_vec)

        if q_norm == 0:
            return []

        results = []

        for idx, vec in enumerate(self.vectors):
            try:
                v_vec = np.array(vec)

                # Skip vectors with different dimensions
                if len(v_vec) != len(q_vec):
                    continue

                v_norm = np.linalg.norm(v_vec)

                if v_norm == 0:
                    similarity = 0.0
                else:
                    similarity = float(
                        np.dot(q_vec, v_vec) / (q_norm * v_norm)
                    )

                results.append((similarity, self.metadata[idx]))

            except Exception as e:
                print(f"[SEARCH WARNING] Skipping invalid vector {idx}: {e}")
                continue

        results.sort(key=lambda x: x[0], reverse=True)
        return results[:top_k]

class AIIndexingService:
    def __init__(self):
        self.db = LocalVectorDatabase()

    def index_document(self, payload_path, content_path):
        import pipeline_state
        
        with open(payload_path, 'r', encoding='utf-8') as f:
            payload = json.load(f)
        with open(content_path, 'r', encoding='utf-8') as f:
            content = json.load(f)

        file_name = payload.get("file_name")
        log_pipeline_event("AIIndexing", "info", f"Starting indexing for content JSON: {os.path.basename(content_path)}")

        pages = content.get("pages", [])
        chunks = []
        for p in pages:
            page_num = p.get("page_number", 1)
            text = p.get("text", "")
            
            # Smart chunking: size 1000 characters, 200 character overlap
            chunk_size = 1000
            overlap = 200
            
            if len(text) <= chunk_size:
                if text.strip():
                    chunks.append({
                        "file_name": file_name,
                        "page_number": page_num,
                        "chunk_index": 0,
                        "text": text.strip()
                    })
            else:
                start = 0
                chunk_idx = 0
                while start < len(text):
                    end = start + chunk_size
                    chunk_text = text[start:end].strip()
                    if chunk_text:
                        chunks.append({
                            "file_name": file_name,
                            "page_number": page_num,
                            "chunk_index": chunk_idx,
                            "text": chunk_text
                        })
                    start += (chunk_size - overlap)
                    chunk_idx += 1

        if not chunks:
            chunks.append({
                "file_name": file_name,
                "page_number": 1,
                "chunk_index": 0,
                "text": "Empty document."
            })

        openai_key = os.getenv("OPENAI_API_KEY")
        force_offline = os.getenv("FORCE_OFFLINE", "false").lower() == "true"
        use_openai = bool(openai_key and not force_offline)

        log_pipeline_event("AIIndexing", "info", f"Offline mode active. Refitting local TF-IDF model with new document chunks." if not use_openai else "OpenAI mode active. Generating embeddings using text-embedding-3-small.")
        log_pipeline_event("AIIndexing", "info", f"Generating embeddings for {len(chunks)} text chunks...")

        new_vectors = []
        new_metadata = []

        if use_openai:
            from openai import OpenAI
            client = OpenAI(api_key=openai_key)
            self.db.load()
            
            for c in chunks:
                try:
                    response = client.embeddings.create(
                        input=[c["text"]],
                        model="text-embedding-3-small"
                    )
                    emb = response.data[0].embedding
                    new_vectors.append(emb)
                    new_metadata.append(c)
                except Exception as e:
                    log_pipeline_event("AIIndexing", "error", f"OpenAI embedding generation failed for chunk: {str(e)}")
                    raise e
        else:
            self.db.load()
            
            all_chunks = []
            for meta in self.db.metadata:
                all_chunks.append(meta["text"])
            
            for c in chunks:
                all_chunks.append(c["text"])
                new_metadata.append(c)
            
            tfidf = SimpleTFIDF()
            all_vectors = tfidf.fit_transform(all_chunks)
            
            self.db.vocabulary = tfidf.vocabulary
            self.db.idf = tfidf.idf
            
            self.db.vectors = all_vectors[:len(self.db.metadata)]
            new_vectors = all_vectors[len(self.db.metadata):]

        self.db.add_items(new_vectors, new_metadata)

        log_pipeline_event("AIIndexing", "success", f"Indexed {len(chunks)} chunks for {file_name} in vector DB.", {
            "total_indexed_chunks": len(self.db.metadata),
            "using_openai": "true" if use_openai else ""
        })

        pipeline_state.update_node("ai-indexing", "success")
        pipeline_state.update_connector("ai-eg", "active")
        pipeline_state.update_node("eg-push", "processing")

        # Trigger Event Grid (push_trigger event)
        from event_grid.service import event_grid_instance
        
        event_payload = {
            "event_type": "Microsoft.AI.IndexingCompleted",
            "subject": f"/aiSearch/indexes/vector_db/docs/{file_name}",
            "data": {
                "file_name": file_name,
                "payload_path": payload_path,
                "content_path": content_path,
                "chunk_count": len(chunks),
                "timestamp": datetime.now().isoformat()
            }
        }
        
        event_grid_instance.publish("push_trigger", event_payload)