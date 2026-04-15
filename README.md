# 📊 AI Log Analyzer (Cypher)

[![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi)](https://fastapi.tiangolo.com/)
[![OpenAI](https://img.shields.io/badge/OpenAI-412991?style=for-the-badge&logo=openai)](https://openai.com/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-0066FF?style=for-the-badge&logo=chroma)](https://www.trychroma.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](https://opensource.org/licenses/MIT)

**AI Log Analyzer** is a sophisticated, real-time log monitoring and autonomous troubleshooting platform. Powered by the **Cypher AI Agent**, it doesn't just show you logs—it understands them, identifies root causes, and suggests precise code fixes using RAG (Retrieval-Augmented Generation) and GPT-4o-mini.

---

## ✨ Key Features

### 🤖 Cypher AI Agent
- **Autonomous Troubleshooting**: Automatically triggers on error detection to find the root cause.
- **Code Context Awareness**: Uses RAG to search your local codebase for relevant logic during analysis.
- **Interactive Assistant**: Chat with Cypher to ask questions about your system's health.

### 🛠️ Autonomous Code Fixer
- **Verbatim Suggestions**: Generates precise code changes for identified bugs.
- **Single-Click Application**: Apply fixes directly from the UI (integrated with the backend).
- **Function-Level Analysis**: Extracts full function context to ensure fixes are syntactically correct.

### 📈 Real-Time Monitoring
- **WebSocket Streaming**: Ultra-low latency log feed directly to your browser.
- **Synthetic Simulation**: Built-in simulator with 6 distinct operation types to test your monitoring setup.
- **Analytics Dashboard**: Visual trends for log levels, error frequencies, and top-failing operations.

### 💰 Observability & Cost Control
- **Token Ledger**: Real-time tracking of AI token usage and estimated costs.
- **Grafana Integration**: Optional support for shipping logs to Grafana Loki.

---

## 🛠️ Tech Stack

- **Backend**: Python 3.9+, FastAPI, Uvicorn.
- **AI Engine**: OpenAI GPT-4o-mini, LangChain (conceptual logic).
- **Vector Database**: ChromaDB (for codebase RAG).
- **Frontend**: HTML5, Vanilla JavaScript, Chart.js.
- **Real-time**: WebSockets.

---

## 🚀 Getting Started

### Prerequisites
- Python 3.9 or higher.
- An **OpenAI API Key**.
- [Optional] Docker for containerized deployment.

### 1. Installation
Clone the repository and install dependencies:
```bash
git clone https://github.com/MehraShyvanshu/AI-Log-Analyzer.git
cd AI-Log-Analyzer
pip install -r backend/requirements.txt
```

### 2. Configuration
Create a `.env` file in the root directory:
```env
OPENAI_API_KEY=your_key_here
```

### 3. Run Locally
Start the unified backend and frontend server:
```bash
python run.py
```
Visit `http://localhost:8000` to access the dashboard.

---

## 🐳 Deployment

### Using Docker
To run the AI Log Analyzer in a container:

1. **Build the Image**:
   ```bash
   docker build -t ai-log-analyzer .
   ```
2. **Run the Container**:
   ```bash
   docker run -d -p 8000:8000 --env-file .env ai-log-analyzer
   ```

### Production Considerations
- Ensure the `.chroma_db` directory is persisted via a Docker volume if using RAG features.
- Update `ALLOWED_HOSTS` in a production environment if exposed publicly.

---

## 📂 Project Structure

```text
.
├── backend/
│   ├── agent.py          # Cypher AI Logic & GPT Integration
│   ├── rag.py            # Vector search & Codebase context
│   ├── main.py           # FastAPI Endpoints
│   ├── code_fixer.py     # Logic for applying auto-fixes
│   └── logger.py         # Custom logging & Simulation engine
├── frontend/
│   ├── index.html        # UI structure & Styling
│   └── app.js            # WebSocket & Frontend Logic
├── run.py                # Main entry point (Uvicorn wrapper)
└── API_GUIDE.md          # Technical documentation for API/WS
```

---

## 📖 API Documentation
For a full list of REST endpoints and WebSocket protocols, refer to the [API_GUIDE.md](./API_GUIDE.md).

---

## 🤝 Contributing
Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---
*Built with ❤️ for better observability.* 🚀
