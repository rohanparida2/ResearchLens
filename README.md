# ResearchLens
## AI-Powered Research Document Analysis and Intelligence Platform

[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688)](https://fastapi.tiangolo.com/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB)](https://python.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15+-336791)](https://postgresql.org)

ResearchLens is a full-stack AI-powered research document intelligence platform. Upload research papers, journal articles, conference papers, and technical reports as PDFs, and the system will automatically extract, analyze, and make them fully searchable and understandable using AI/NLP, RAG (Retrieval-Augmented Generation), and large language models.

---

## Features

| Feature | Description |
|---|---|
| 📤 **Document Upload** | Drag & drop PDF, DOCX, and TXT uploads with validation and secure storage |
| 🔍 **Text Extraction** | PyMuPDF + pdfplumber with automatic section detection |
| 🧠 **AI Analysis** | LLM-powered extraction of research problem, objectives, methodology, findings, limitations |
| 💬 **RAG Q&A** | Ask questions grounded in the document with page/section references |
| 📊 **Dashboard** | Chart.js visualizations: keywords, citations, document stats |
| ⚖️ **Comparison** | Side-by-side AI comparison of two research papers |
| 🔍 **Research Gaps** | AI-identified gaps from limitations and future work sections |
| 📖 **Citation Analysis** | Extract and analyze all references with year/category distribution |
| 📄 **PDF Reports** | ReportLab-generated downloadable analysis reports |
| 🔐 **Auth** | JWT authentication with bcrypt password hashing |

---

## Technology Stack

**Frontend:** HTML5, CSS3, JavaScript (ES6+), Chart.js  
**Backend:** Python 3.11+, FastAPI, SQLAlchemy  
**Database:** PostgreSQL  
**Document Processing:** PyMuPDF (fitz), pdfplumber, python-docx  
**AI/LLM:** Google Gemini API (default) or OpenAI API  
**Embeddings:** Sentence Transformers (`all-MiniLM-L6-v2`)  
**Vector Store:** FAISS (faiss-cpu)  
**Report Generation:** ReportLab  
**Authentication:** JWT (python-jose), bcrypt (passlib)  

---

## Project Structure

```
ResearchLens/
├── backend/
│   └── app/
│       ├── main.py               # FastAPI application
│       ├── core/
│       │   ├── config.py         # Settings (env vars)
│       │   └── security.py       # JWT auth utilities
│       ├── db/
│       │   └── database.py       # SQLAlchemy engine & session
│       ├── models/
│       │   ├── user.py           # User model
│       │   ├── document.py       # Document, Section, Chunk, Keyword
│       │   ├── analysis.py       # Analysis, ResearchFinding
│       │   ├── rag.py            # Question, Answer
│       │   ├── citation.py       # Citation
│       │   ├── comparison.py     # Comparison
│       │   └── report.py         # Report
│       ├── services/
│       │   ├── pdf_service.py    # PDF extraction & section detection
│       │   ├── ai_service.py     # Gemini/OpenAI LLM calls
│       │   ├── rag_service.py    # FAISS vector indexing & search
│       │   ├── citation_service.py  # Reference extraction
│       │   ├── file_service.py   # File upload/storage
│       │   └── report_service.py # ReportLab PDF generation
│       └── api/routes/
│           ├── auth.py           # /api/auth/*
│           ├── documents.py      # /api/documents/*
│           ├── qa.py             # /api/qa/*
│           ├── compare.py        # /api/compare/*
│           ├── reports.py        # /api/reports/*
│           └── dashboard.py      # /api/dashboard/*
├── frontend/
│   ├── index.html                # Landing page
│   ├── css/
│   │   ├── main.css              # Global styles
│   │   └── landing.css           # Landing page styles
│   ├── js/
│   │   ├── api.js                # API client
│   │   └── utils.js              # Utilities, charts, toast
│   └── pages/
│       ├── login.html
│       ├── register.html
│       ├── dashboard.html
│       ├── library.html
│       ├── upload.html
│       ├── document.html         # Main analysis view
│       ├── compare.html
│       └── reports.html
├── uploads/                      # Uploaded PDF files
├── vector_store/                 # FAISS indexes per document
├── reports/                      # Generated PDF reports
├── requirements.txt
├── .env.example
└── run.py                        # Entry point
```

---

## Setup & Installation

### Prerequisites

- Python 3.11+
- PostgreSQL 14+ (optional; SQLite is used by default)
- Git

### 1. Clone the Repository

```bash
git clone <repository-url>
cd ResearchLens
```

### 2. Create Virtual Environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Set Up Environment Variables

```bash
cp .env.example .env
```

Edit `.env` and set:
- `GEMINI_API_KEY` — Create a key in [Google AI Studio](https://aistudio.google.com/apikey); Gemini is the default provider
- `AI_PROVIDER` — `gemini` (default) or `openai`
- `GEMINI_MODEL` — Defaults to `gemini-3.8-flash`
- `APP_SECRET_KEY` — A random secret string (required outside local development)
- `DATABASE_URL` — Optional; defaults to a local SQLite database

Gemini's free tier is subject to model availability and usage limits. Review Google's current [pricing](https://ai.google.dev/gemini-api/docs/pricing) and [data-use terms](https://ai.google.dev/gemini-api/docs/terms) before uploading sensitive research. To use OpenAI instead, set `AI_PROVIDER=openai` and configure `OPENAI_API_KEY`.

### 5. Create the Database

The application uses SQLite by default and creates its database and tables on first startup. Set `DATABASE_URL` only if you want to use PostgreSQL.

### 6. Run the Application

From the project root, start the bundled launcher:

```powershell
venv\Scripts\python.exe run.py
```

The API server and browser app will start at `http://127.0.0.1:8000`. For development auto-reload, set `RELOAD=true` before starting the launcher.

### 7. Access the Platform

Open your browser and navigate to:
- **Landing Page:** `http://127.0.0.1:8000/`
- **API overview:** `http://127.0.0.1:8000/api`
- **API health:** `http://127.0.0.1:8000/api/health`
- **API Documentation:** `http://127.0.0.1:8000/api/docs`
- **Register:** `http://127.0.0.1:8000/pages/register.html`

The HTML frontend is served by the same FastAPI process as the API, so open these URLs through the launcher rather than opening the HTML files directly. AI-powered document analysis and answers require the API key for the selected provider in `.env`.

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/auth/register` | Register new user |
| `POST` | `/api/auth/login` | Login (returns JWT) |
| `GET` | `/api/auth/me` | Get current user |
| `POST` | `/api/documents/upload` | Upload PDF |
| `GET` | `/api/documents/` | List all documents |
| `GET` | `/api/documents/{id}` | Get document + analysis |
| `DELETE` | `/api/documents/{id}` | Delete document |
| `GET` | `/api/documents/{id}/citations` | Get citations |
| `POST` | `/api/qa/{doc_id}/ask` | Ask a question (RAG) |
| `GET` | `/api/qa/{doc_id}/history` | Q&A history |
| `POST` | `/api/compare/` | Compare two papers |
| `GET` | `/api/compare/history` | Comparison history |
| `POST` | `/api/reports/{doc_id}/generate` | Generate PDF report |
| `GET` | `/api/reports/{report_id}/download` | Download report |
| `GET` | `/api/dashboard/stats` | Dashboard statistics |

---

## Document Processing Pipeline

```
Upload PDF
    ↓
File Validation (type, size, PDF header)
    ↓
PyMuPDF Text Extraction (fallback: pdfplumber)
    ↓
Section Detection (Abstract, Introduction, Methodology, etc.)
    ↓
OpenAI LLM Analysis (research problem, findings, methodology, etc.)
    ↓
Citation Extraction & Classification
    ↓
Sentence Transformer Embeddings (all-MiniLM-L6-v2)
    ↓
FAISS Vector Index Built
    ↓
Status → "analyzed" — Ready for Q&A, Reports, Comparison
```

---

## AI & RAG Architecture

- **Text Chunking:** Documents are split into ~800-word chunks with 100-word overlap, preserving page and section context
- **Embedding Model:** `all-MiniLM-L6-v2` (runs locally, no API needed)
- **Vector Store:** FAISS `IndexFlatIP` with normalized embeddings (cosine similarity)
- **Retrieval:** Top-K semantic search over document chunks
- **Generation:** OpenAI GPT model with strict document-grounded prompting
- **Source Attribution:** Every answer includes page numbers and section names

---

## AI Disclaimer

> ResearchLens is an AI-powered research document understanding and analysis tool. AI-generated summaries, interpretations, and research-gap suggestions may contain errors and should be verified against the original research paper. The platform does not replace academic supervision, peer review, or expert research judgment.

---

## License

MIT License — For educational and research use.

---

## CSE (AI & ML) Major Project

This platform demonstrates practical implementation of:
- Full-stack web development (FastAPI + HTML/CSS/JS)
- REST API design and implementation
- Relational database modeling (PostgreSQL + SQLAlchemy)
- PDF processing and information extraction
- Natural Language Processing
- Large Language Models (OpenAI GPT)
- Text embeddings (Sentence Transformers)
- Semantic search
- Retrieval-Augmented Generation (RAG)
- Information extraction from unstructured text
- Document comparison and analysis
- AI-powered analytics and visualization
- JWT authentication and security
- Automated PDF report generation (ReportLab)
