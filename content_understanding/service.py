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

class ContentUnderstandingService:
    def __init__(self):
        pass

    def extract_document_content(self, file_path):
        """
        Simulates Azure Content Understanding (formerly Form Recognizer / Document Intelligence).
        Extracts raw text content and structures it page-by-page.
        Supports PDF and DOCX format.
        """
        file_name = os.path.basename(file_path)
        ext = os.path.splitext(file_name)[1].lower()
        
        log_pipeline_event("ContentUnderstanding", "info", f"Starting document extraction for: {file_name}")
        time.sleep(0.6) # Simulating Azure OCR analysis time

        content_pages = []
        metadata = {}

        try:
            if ext == '.pdf':
                content_pages, metadata = self._extract_pdf(file_path)
            elif ext == '.docx':
                content_pages, metadata = self._extract_docx(file_path)
            else:
                raise ValueError(f"Unsupported file format for extraction: {ext}")
            
            total_chars = sum(len(page["text"]) for page in content_pages)
            log_pipeline_event("ContentUnderstanding", "success", f"Extraction completed for: {file_name}", {
                "num_pages": len(content_pages),
                "total_characters": total_chars,
                "metadata": metadata
            })

            return {
                "document_name": file_name,
                "document_type": ext[1:].upper(),
                "extraction_timestamp": datetime.now().isoformat(),
                "status": "success",
                "metadata": metadata,
                "pages": content_pages
            }

        except Exception as e:
            log_pipeline_event("ContentUnderstanding", "error", f"Extraction failed for: {file_name}. Error: {str(e)}")
            raise e

    def _extract_pdf(self, file_path):
        content_pages = []
        try:
            from pypdf import PdfReader
            reader = PdfReader(file_path)
            num_pages = len(reader.pages)
            
            for idx, page in enumerate(reader.pages):
                text = page.extract_text() or ""
                content_pages.append({
                    "page_number": idx + 1,
                    "text": text.strip()
                })
            
            metadata = {
                "num_pages": num_pages,
                "producer": reader.metadata.producer if reader.metadata else "Unknown",
                "creator": reader.metadata.creator if reader.metadata else "Unknown"
            }
        except ImportError:
            # Fallback if dependencies are not fully loaded during testing
            log_pipeline_event("ContentUnderstanding", "warning", "pypdf not installed. Falling back to mock text parser.")
            content_pages = [{"page_number": 1, "text": f"Mock PDF text extraction fallback for {os.path.basename(file_path)}."}]
            metadata = {"num_pages": 1, "producer": "MockPDFReader"}
        
        return content_pages, metadata

    def _extract_docx(self, file_path):
        content_pages = []
        try:
            import docx
            doc = docx.Document(file_path)
            
            # Simple simulation: group doc paragraphs into simulated 'pages' of ~10 paragraphs
            full_text_paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            
            # Grouping paragraphs into pseudo-pages for unified schema
            chunk_size = 10
            pseudo_pages = [full_text_paragraphs[i:i + chunk_size] for i in range(0, len(full_text_paragraphs), chunk_size)]
            
            if not pseudo_pages:
                content_pages.append({"page_number": 1, "text": ""})
            else:
                for idx, paragraphs in enumerate(pseudo_pages):
                    content_pages.append({
                        "page_number": idx + 1,
                        "text": "\n\n".join(paragraphs).strip()
                    })

            metadata = {
                "num_paragraphs": len(doc.paragraphs),
                "num_pages": len(content_pages)
            }
        except ImportError:
            log_pipeline_event("ContentUnderstanding", "warning", "python-docx not installed. Falling back to mock text parser.")
            content_pages = [{"page_number": 1, "text": f"Mock DOCX text extraction fallback for {os.path.basename(file_path)}."}]
            metadata = {"num_pages": 1, "num_paragraphs": 1}
        
        return content_pages, metadata
