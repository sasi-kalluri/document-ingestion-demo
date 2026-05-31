# Azure Document Ingestion Architecture (Local Simulation)

This project simulates a complete, decoupled Azure Document Ingestion and Retrieval-Augmented Generation (RAG) Architecture locally. It provides a visual dashboard to watch files flow in real-time through simulated Azure services, extract text content, build a vector database index, and query the index via a grounded cognitive chat agent.

## Ingestion Flow
1. **User Uploads Document** via Web UI Dashboard.
2. **APIM Gateway (`apim/service.py`)** receives the request, validates the API key, ensures the file type is supported (PDF/DOCX), and writes it to simulated storage.
3. **Storage Account (`/uploads`)** represents blob storage.
4. **Event Grid (`event_grid/service.py`)** detects raw document creation and broadcasts a `Storage.BlobCreated` event.
5. **Function App (`function_app/service.py`)** handles the event asynchronously and invokes the Logic App.
6. **Logic App (`logic_app/service.py`)** runs the workflow orchestration:
   * Generates a metadata `Payload JSON` in `/payloads`.
   * Sends the document to **Content Understanding (`content_understanding/service.py`)** for parsing.
   * Saves the parsed text structure as `Content JSON` in `/content_json`.
   * Passes the file metadata to the Indexing service.
7. **AI Indexing (`ai_indexing/service.py`)** chunks the text, computes vector embeddings (using OpenAI or offline TF-IDF), and indexes it in a local FAISS-like vector database in `/vector_db`.
8. **Event Grid (`event_grid/service.py`)** triggers a push notification indicating `AI.IndexingCompleted`.
9. **Cognitive Agent (`agent/service.py`)** registers the newly completed index, ready to ground user queries.

---

## Folder Structure
```
document-ingestion-demo/
│
├── agent/                  # GenAI RAG chatbot service
├── ai_indexing/            # Text chunking and FAISS vector indexer
├── apim/                   # Gateway simulator (API key check, routing)
├── content_understanding/   # Document parser (PDF to Text, DOCX to Text)
├── event_grid/             # Asynchronous Pub-Sub broker simulator
├── function_app/           # EventGridTrigger serverless handlers
├── logic_app/              # Workflow orchestrator
│
├── uploads/                # Simulates raw blob container
├── payloads/               # Simulates structured payload database
├── content_json/           # Simulates extracted text schema container
├── vector_db/              # Simulates Azure AI Search vector database
├── logs/                   # Log file containing pipeline activities
│
├── templates/              # HTML layout templates
├── static/                 # Stylesheet and Frontend JS engine
│
├── .env                    # System parameters & API keys
├── app.py                  # Main Flask runner & route coordinator
└── requirements.txt        # Package dependencies
```

---

## Setup & Running Locally

### 1. Prerequisites
Ensure you have **Python 3.8+** installed.

### 2. Install Dependencies
Run the following command to install the required libraries:
```bash
pip install -r requirements.txt
```

### 3. Configure API Credentials (Optional)
Open `.env` in the root directory:
```ini
PORT=5000
OPENAI_API_KEY=your_openai_api_key_here
FORCE_OFFLINE=false
```
* **Offline Mode (Default):** If you leave `OPENAI_API_KEY` blank or set `FORCE_OFFLINE=true`, the simulator will run completely offline using an embedded TF-IDF keyword vectorizer and a smart rule-based local synthesizer to answer questions.
* **Online Mode:** If you add a valid OpenAI API key, the system will generate actual OpenAI embeddings (`text-embedding-3-small`) and use `gpt-4o-mini` for RAG responses.

### 4. Run the Application
Start the Flask dev server:
```bash
python app.py
```
Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your web browser.

---

## Manual Verification Flow
1. Open the UI dashboard at `http://127.0.0.1:5000`.
2. Enter a uploader name and click **browse files** to select a sample PDF or DOCX file.
3. Click **Run Ingestion Pipeline**.
4. Observe the **Live Ingestion Pipeline** flowchart animate stage-by-stage as each card switches status and glowing connection lines light up.
5. In the **Terminal Logs** panel on the right, inspect the output from each service as the file progresses.
6. Once the pipeline reaches the **OpenAI Agent** successfully, inspect the **Payload JSON** and **Content JSON** tabs to view the generated structure.
7. Click the **FAISS Indexes** tab to inspect the registered text chunks.
8. Go to the **Cognitive Agent Chat** box on the bottom left and enter a query (e.g. asking about specific figures or text in your document).
9. Receive a response from the Agent with citations showing page numbers and similarity scores.
