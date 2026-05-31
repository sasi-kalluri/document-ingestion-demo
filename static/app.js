document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    const fileInfo = document.getElementById('file-info');
    const selectedFileName = document.getElementById('selected-file-name');
    const removeFileBtn = document.getElementById('remove-file-btn');
    const uploadSubmitBtn = document.getElementById('upload-submit-btn');
    const uploadForm = document.getElementById('upload-form');
    const uploaderNameInput = document.getElementById('uploader-name');
    const apiKeyInput = document.getElementById('api-key');
    
    const chatInput = document.getElementById('chat-input');
    const chatSendBtn = document.getElementById('chat-send-btn');
    const chatBox = document.getElementById('chat-box');
    
    const tabButtons = document.querySelectorAll('.tab-btn');
    const tabPanels = document.querySelectorAll('.tab-content-panel');
    const logTerminal = document.getElementById('log-terminal');
    const clearLogsBtn = document.getElementById('clear-logs-btn');
    
    const payloadViewer = document.getElementById('payload-viewer');
    const contentViewer = document.getElementById('content-viewer');
    
    const faissDocsCount = document.getElementById('faiss-docs-count');
    const faissChunksCount = document.getElementById('faiss-chunks-count');
    const faissMode = document.getElementById('faiss-mode');
    const faissItemsList = document.getElementById('faiss-items-list');

    const modalBackdrop = document.getElementById('modal-backdrop');
    const modalTitle = document.getElementById('modal-title');
    const modalBodyContent = document.getElementById('modal-body-content');
    const modalCloseBtn = document.getElementById('modal-close-btn');

    // State Variables
    let selectedFile = null;
    let pipelineActive = false;
    let logOffset = 0;
    let pollingInterval = null;
    let logPollingInterval = null;

    // Service descriptions for the modals
    const serviceDescriptions = {
        'apim': {
            title: 'Azure API Management (APIM)',
            responsibilities: [
                'Acts as the secure front entry gateway for the ingestion API.',
                'Enforces request rate limits (throttling) and API Key verification.',
                'Local simulation: <strong>apim/service.py</strong> validates file extensions and API keys.'
            ],
            calls: 'Directly writes document to Storage Account raw folder.'
        },
        'storage': {
            title: 'Azure Storage Account (Raw Blobs)',
            responsibilities: [
                'Highly available storage for original document assets.',
                'Fires a <strong>BlobCreated</strong> event notification when a file upload is completed.',
                'Local simulation: Saves files physically in the <strong>uploads/</strong> workspace folder.'
            ],
            calls: 'Notifies Event Grid of file creations.'
        },
        'eg-upload': {
            title: 'Azure Event Grid (Upload Topic)',
            responsibilities: [
                'Subscribes to Storage Account notifications.',
                'Routes upload event metadata reliably to the registered Function App listener.',
                'Local simulation: <strong>event_grid/service.py</strong> uses in-memory subscribers.'
            ],
            calls: 'Triggers the Function App listener.'
        },
        'function': {
            title: 'Azure Function App',
            responsibilities: [
                'Serverless event handler triggered by Event Grid BlobCreated events.',
                'Parses storage details and invokes the Logic App orchestrator.',
                'Local simulation: <strong>function_app/service.py</strong> executes asynchronously on callback.'
            ],
            calls: 'Invokes the Logic App.'
        },
        'logic-app': {
            title: 'Azure Logic App (Workflow)',
            responsibilities: [
                'Orchestrates ingestion: creates Payload metadata JSON, calls extraction, saves JSONs, triggers indexing.',
                'Saves Payload JSON to <strong>payloads/</strong> and Content JSON to <strong>content_json/</strong>.',
                'Local simulation: <strong>logic_app/service.py</strong> manages sequence calls.'
            ],
            calls: 'Calls Content Understanding for extraction, then invokes AI Indexing.'
        },
        'ai-indexing': {
            title: 'Azure AI Search (Indexing Pipeline)',
            responsibilities: [
                'Ingests extracted document text content and splits text into overlap chunks.',
                'Generates vector embeddings and indexes them in the database.',
                'Local simulation: <strong>ai_indexing/service.py</strong> generates vectors via OpenAI or TF-IDF and stores them in a local JSON index simulating FAISS.'
            ],
            calls: 'Fires an "Indexing Completed" event back to Event Grid.'
        },
        'eg-push': {
            title: 'Azure Event Grid (Push Topic)',
            responsibilities: [
                'Subscribes to AI Indexing completion events.',
                'Pushes document indexing metadata directly to the Retrieval Agent.',
                'Local simulation: Routes completion events to the local Agent service.'
            ],
            calls: 'Notifies the Agent.'
        },
        'agent': {
            title: 'Cognitive OpenAI Retrieval Agent',
            responsibilities: [
                'Keeps session state of indexed files and handles chatbot Q&A.',
                'Queries FAISS vector database to retrieve the top-K grounded text chunks matching the user question.',
                'Submits grounded context + user prompt to OpenAI ChatCompletion (or Mock LLM) to get the final answer.',
                'Local simulation: <strong>agent/service.py</strong> handles indexing notifications and queries.'
            ],
            calls: 'Returns final grounded responses back to the user.'
        }
    };

    // ----------------------------------------------------
    // Drag and Drop File Handlers
    // ----------------------------------------------------
    dropZone.addEventListener('click', () => fileInput.click());

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('dragover');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        if (e.dataTransfer.files.length > 0) {
            handleFileSelection(e.dataTransfer.files[0]);
        }
    });

    fileInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleFileSelection(e.target.files[0]);
        }
    });

    function handleFileSelection(file) {
        const ext = file.name.split('.').pop().toLowerCase();
        if (ext !== 'pdf' && ext !== 'docx') {
            alert('Unsupported file format. Please upload a PDF or DOCX file.');
            return;
        }
        selectedFile = file;
        selectedFileName.textContent = `${file.name} (${formatBytes(file.size)})`;
        dropZone.style.display = 'none';
        fileInfo.style.display = 'flex';
        uploadSubmitBtn.disabled = false;
    }

    removeFileBtn.addEventListener('click', () => {
        selectedFile = null;
        fileInput.value = '';
        dropZone.style.display = 'flex';
        fileInfo.style.display = 'none';
        uploadSubmitBtn.disabled = true;
    });

    function formatBytes(bytes, decimals = 2) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const dm = decimals < 0 ? 0 : decimals;
        const sizes = ['Bytes', 'KB', 'MB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
    }

    // ----------------------------------------------------
    // Form Submission & Upload
    // ----------------------------------------------------
    uploadForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (!selectedFile || pipelineActive) return;

        pipelineActive = true;
        uploadSubmitBtn.disabled = true;
        uploadSubmitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Ingestion In Progress...';
        
        // Reset Visualizer States
        resetVisualizer();

        const formData = new FormData();
        formData.append('file', selectedFile);
        formData.append('uploader', uploaderNameInput.value || 'User');
        formData.append('api_key', apiKeyInput.value || '');

        addLogEntry('system', `[APIM] Initiating file ingestion request for: ${selectedFile.name}`);

        try {
            const response = await fetch('/api/upload', {
                method: 'POST',
                body: formData
            });

            const result = await response.json();
            if (response.ok) {
                addLogEntry('success', `[APIM] APIM approved request. File uploaded successfully.`);
                // Start polling pipeline status and logs
                startPipelinePolling();
            } else {
                addLogEntry('error', `[APIM] Upload rejected: ${result.message || 'Unknown error'}`);
                pipelineActive = false;
                uploadSubmitBtn.disabled = false;
                uploadSubmitBtn.innerHTML = '<i class="fa-solid fa-play"></i> Run Ingestion Pipeline';
            }
        } catch (error) {
            addLogEntry('error', `[APIM] Connection failed: ${error.message}`);
            pipelineActive = false;
            uploadSubmitBtn.disabled = false;
            uploadSubmitBtn.innerHTML = '<i class="fa-solid fa-play"></i> Run Ingestion Pipeline';
        }
    });

    // ----------------------------------------------------
    // Pipeline Polling & Log Streaming
    // ----------------------------------------------------
    function startPipelinePolling() {
        // Clear old loops if any
        if (pollingInterval) clearInterval(pollingInterval);
        if (logPollingInterval) clearInterval(logPollingInterval);

        // Fetch logs and pipeline status rapidly during ingestion
        pollingInterval = setInterval(fetchPipelineStatus, 800);
        logPollingInterval = setInterval(fetchLogs, 500);
    }

    async function fetchPipelineStatus() {
        try {
            const response = await fetch('/api/pipeline/status');
            const status = await response.json();

            updateVisualizerNodes(status.nodes);
            updateVisualizerConnectors(status.connectors);

            // Update JSON tabs if metadata is ready
            if (status.payload_data) {
                payloadViewer.textContent = JSON.stringify(status.payload_data, null, 2);
            }
            if (status.content_data) {
                contentViewer.textContent = JSON.stringify(status.content_data, null, 2);
            }

            // If pipeline is fully complete or errored, stop polling
            if (status.status === 'completed' || status.status === 'failed') {
                clearInterval(pollingInterval);
                pipelineActive = false;
                uploadSubmitBtn.disabled = false;
                uploadSubmitBtn.innerHTML = '<i class="fa-solid fa-play"></i> Run Ingestion Pipeline';
                
                // Enable Chatbot if successful
                if (status.status === 'completed') {
                    chatInput.disabled = false;
                    chatSendBtn.disabled = false;
                    addLogEntry('success', '[SYSTEM] Pipeline execution complete. Grounded Chatbot is now ONLINE.');
                    
                    // Add a welcome message from Agent referencing the document
                    const welcomeMsg = `I have finished indexing **${selectedFile.name}**! Ask me anything about its contents.`;
                    appendAgentMessage(welcomeMsg);
                } else {
                    addLogEntry('error', '[SYSTEM] Pipeline execution failed. See logs for details.');
                }
                
                // Final log fetch and refresh database stats
                setTimeout(fetchLogs, 1000);
                setTimeout(fetchFAISSStats, 1000);
                
                // Keep log poll alive for 3 more seconds then kill it
                setTimeout(() => clearInterval(logPollingInterval), 3000);
            }
        } catch (err) {
            console.error('Error fetching pipeline status:', err);
        }
    }

    async function fetchLogs() {
        try {
            const response = await fetch(`/api/pipeline/logs?offset=${logOffset}`);
            const data = await response.json();
            
            if (data.logs && data.logs.length > 0) {
                data.logs.forEach(log => {
                    addLogEntry(log.status.toLowerCase(), `[${log.module}] ${log.message}`);
                });
                logOffset = data.next_offset;
            }
        } catch (err) {
            console.error('Error fetching logs:', err);
        }
    }

    function addLogEntry(level, message) {
        const line = document.createElement('div');
        line.className = `log-line ${level}`;
        
        const timestamp = new Date().toLocaleTimeString();
        line.textContent = `[${timestamp}] ${message}`;
        
        logTerminal.appendChild(line);
        logTerminal.scrollTop = logTerminal.scrollHeight;
    }

    clearLogsBtn.addEventListener('click', () => {
        logTerminal.innerHTML = '';
        addLogEntry('system', 'Terminal logs cleared.');
    });

    // ----------------------------------------------------
    // Visualizer Node State Updators
    // ----------------------------------------------------
    function resetVisualizer() {
        const nodes = ['apim', 'storage', 'eg-upload', 'function', 'logic-app', 'ai-indexing', 'eg-push', 'agent'];
        nodes.forEach(node => {
            const el = document.getElementById(`node-${node}`);
            if (el) {
                el.className = 'pipeline-card';
                el.querySelector('.node-status span').textContent = 'Idle';
            }
        });
        
        const connectors = ['apim-storage', 'storage-eg', 'eg-fa', 'fa-la', 'la-ai', 'ai-eg', 'eg-agent'];
        connectors.forEach(conn => {
            const el = document.getElementById(`conn-${conn}`);
            if (el) el.classList.remove('active');
        });
    }

    function updateVisualizerNodes(nodeStates) {
        Object.keys(nodeStates).forEach(nodeKey => {
            const el = document.getElementById(`node-${nodeKey}`);
            if (!el) return;

            const state = nodeStates[nodeKey]; // idle, processing, success, error
            
            // Set corresponding classes
            el.classList.remove('processing', 'success', 'error');
            if (state !== 'idle') {
                el.classList.add(state);
            }
            
            // Update Text
            const statusSpan = el.querySelector('.node-status span');
            if (statusSpan) {
                statusSpan.textContent = state.charAt(0).toUpperCase() + state.slice(1);
            }
        });
    }

    function updateVisualizerConnectors(connStates) {
        Object.keys(connStates).forEach(connKey => {
            const el = document.getElementById(`conn-${connKey}`);
            if (!el) return;

            if (connStates[connKey] === 'active') {
                el.classList.add('active');
            } else {
                el.classList.remove('active');
            }
        });
    }

    // ----------------------------------------------------
    // Interactive Chat Console Handlers
    // ----------------------------------------------------
    chatSendBtn.addEventListener('click', submitUserQuery);
    chatInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') submitUserQuery();
    });

    async function submitUserQuery() {
        const queryText = chatInput.value.trim();
        if (!queryText) return;

        // Display user message
        appendUserMessage(queryText);
        chatInput.value = '';
        
        // Show typing indicator
        const typingBubble = showTypingIndicator();

        try {
            const response = await fetch('/api/agent/query', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ query: queryText })
            });
            
            const result = await response.json();
            
            // Remove typing bubble
            typingBubble.remove();
            
            if (response.ok) {
                appendAgentMessage(result.answer, result.sources);
            } else {
                appendAgentMessage(`Error processing query: ${result.message || 'Server error'}`);
            }
        } catch (error) {
            typingBubble.remove();
            appendAgentMessage(`Connection error: ${error.message}`);
        }
    }

    function appendUserMessage(text) {
        const msgDiv = document.createElement('div');
        msgDiv.className = 'chat-message user';
        
        msgDiv.innerHTML = `
            <div class="message-bubble">${escapeHtml(text)}</div>
            <div class="message-meta">User • ${new Date().toLocaleTimeString()}</div>
        `;
        
        chatBox.appendChild(msgDiv);
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    function showTypingIndicator() {
        const msgDiv = document.createElement('div');
        msgDiv.className = 'chat-message agent typing';
        
        msgDiv.innerHTML = `
            <div class="message-bubble"><i class="fa-solid fa-ellipsis fa-bounce"></i> Thinking...</div>
            <div class="message-meta">Agent • Just now</div>
        `;
        
        chatBox.appendChild(msgDiv);
        chatBox.scrollTop = chatBox.scrollHeight;
        return msgDiv;
    }

    function appendAgentMessage(markdownText, sources = []) {
        const msgDiv = document.createElement('div');
        msgDiv.className = 'chat-message agent';
        
        let htmlContent = parseBasicMarkdown(markdownText);
        
        // Append citations if available
        if (sources && sources.length > 0) {
            htmlContent += '<div class="citations-container">';
            sources.forEach(src => {
                htmlContent += `
                    <div class="citation-block">
                        <div class="citation-title"><i class="fa-solid fa-quote-left"></i> ${escapeHtml(src.file_name)} (Page ${src.page_number}) - Similarity Match: ${(src.score * 100).toFixed(1)}%</div>
                        <div class="citation-text">"...${escapeHtml(src.text.substring(0, 140))}..."</div>
                    </div>
                `;
            });
            htmlContent += '</div>';
        }
        
        msgDiv.innerHTML = `
            <div class="message-bubble">${htmlContent}</div>
            <div class="message-meta">Agent • ${new Date().toLocaleTimeString()}</div>
        `;
        
        chatBox.appendChild(msgDiv);
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    function escapeHtml(text) {
        const map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' };
        return text.replace(/[&<>"']/g, function(m) { return map[m]; });
    }

    function parseBasicMarkdown(text) {
        // Very basic parser for bold (**text**) and blockquotes (> text)
        let html = escapeHtml(text);
        html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
        html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');
        html = html.replace(/^&gt; (.*$)/gim, '<blockquote>$1</blockquote>');
        html = html.replace(/\n/g, '<br>');
        return html;
    }

    // ----------------------------------------------------
    // Tab switching controls
    // ----------------------------------------------------
    tabButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            tabButtons.forEach(b => b.classList.remove('active'));
            tabPanels.forEach(p => p.classList.remove('active'));
            
            btn.classList.add('active');
            const targetPanelId = btn.getAttribute('data-tab');
            document.getElementById(targetPanelId).classList.add('active');

            if (targetPanelId === 'tab-faiss') {
                fetchFAISSStats();
            }
        });
    });

    async function fetchFAISSStats() {
        try {
            const response = await fetch('/api/faiss/stats');
            const data = await response.json();
            
            faissDocsCount.textContent = data.doc_count;
            faissChunksCount.textContent = data.chunk_count;
            faissMode.textContent = data.embedding_mode;
            
            faissItemsList.innerHTML = '';
            if (data.items && data.items.length > 0) {
                data.items.forEach(item => {
                    const li = document.createElement('li');
                    li.innerHTML = `
                        <span class="item-name"><i class="fa-solid fa-file-invoice"></i> ${escapeHtml(item.file_name)}</span>
                        <span class="item-meta">Page ${item.page_number} (Chunk ${item.chunk_index})</span>
                    `;
                    faissItemsList.appendChild(li);
                });
            } else {
                faissItemsList.innerHTML = '<li class="empty-item">Vector database index is currently empty.</li>';
            }
        } catch (err) {
            console.error('Error fetching FAISS stats:', err);
        }
    }

    // ----------------------------------------------------
    // Modal Overlay Control (Details panel)
    // ----------------------------------------------------
    const allNodeCards = document.querySelectorAll('.pipeline-card');
    allNodeCards.forEach(card => {
        card.addEventListener('click', () => {
            const nodeKey = card.id.replace('node-', '');
            const desc = serviceDescriptions[nodeKey];
            if (!desc) return;
            
            modalTitle.textContent = desc.title;
            
            let bulletList = '';
            desc.responsibilities.forEach(resp => {
                bulletList += `<li>${resp}</li>`;
            });
            
            modalBodyContent.innerHTML = `
                <p><strong>Responsibilities:</strong></p>
                <ul>${bulletList}</ul>
                <br>
                <p><strong>Flow connection:</strong> ${desc.calls}</p>
            `;
            
            modalBackdrop.style.display = 'flex';
        });
    });

    modalCloseBtn.addEventListener('click', () => {
        modalBackdrop.style.display = 'none';
    });

    modalBackdrop.addEventListener('click', (e) => {
        if (e.target === modalBackdrop) {
            modalBackdrop.style.display = 'none';
        }
    });

    // ----------------------------------------------------
    // Init Connection checks
    // ----------------------------------------------------
    async function checkServerStatus() {
        const statusText = document.getElementById('api-status');
        const statusDot = document.querySelector('.status-dot');
        
        try {
            statusDot.className = 'status-dot loading';
            const response = await fetch('/api/pipeline/status');
            if (response.ok) {
                statusDot.className = 'status-dot online';
                statusText.textContent = 'Simulator Online';
                
                // Fetch stats initially
                fetchFAISSStats();
                
                // Initialize logging subscription check
                fetchLogs();
            }
        } catch (err) {
            statusDot.className = 'status-dot';
            statusText.textContent = 'Offline (Server disconnected)';
        }
    }
    
    checkServerStatus();
});
