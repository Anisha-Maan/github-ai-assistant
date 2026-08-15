# 🚀 GitHub AI Assistant - Quick Start Guide

Welcome to your fully functional, AI-powered GitHub Repository Assistant! This project analyzes, visualizes, grades, and lets you chat with any public GitHub repository.

Follow these instructions to spin up the entire application locally using Docker.

## 🔑 Prerequisites

Before you start, make sure you have the following installed on your machine:
1. **Docker Desktop** (or Docker engine & Docker Compose)
2. **Git** (optional, for version control)

## ⚙️ 1. Environment Configuration

To allow the backend to fetch massive repositories without hitting strict rate limits and to generate AI insights, you need two API keys.

1. Navigate to the `backend` folder.
2. Open the `.env` file (`backend/.env`).
3. Ensure your keys are correctly set. Your file should look like this:

```env
# GitHub Personal Access Token (Classic or Fine-grained) - Used to avoid rate limits
GITHUB_TOKEN=your_github_token_here

# Google Gemini API Key - Used for AI Summaries and Chat
GEMINI_API_KEY=your_gemini_api_key_here
```

*(Note: Never commit your real `.env` file to public version control!)*

## 🐳 2. Start the Application

The entire application (FastAPI backend and Next.js frontend) has been beautifully containerized. You can launch it with a single command!

1. Open your terminal (e.g. PowerShell or Command Prompt).
2. Navigate to the root directory of this project (`github-ai-assistant/`).
3. Run the following Docker Compose command:

```bash
docker-compose up --build
```

Docker will now download the base images, install the Python and Node.js dependencies, compile the Next.js standalone application, and start the servers. *(The first build may take a few minutes).*

## 🔗 3. Access the Application

Once the terminal output settles and you see messages indicating the servers are running, the application is live!

- **🎨 Frontend Dashboard**: [http://localhost:3000](http://localhost:3000)
  - *Open this link in your browser to paste a GitHub URL and start analyzing!*
  
- **⚙️ Backend API Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
  - *Open this link to view the interactive FastAPI Swagger UI where you can explore the raw API endpoints.*

## 🛑 How to Stop the Application

When you are done testing, you can stop the servers gracefully:
1. Go back to the terminal where Docker is running.
2. Press `Ctrl + C`.
3. To fully remove the created containers, you can run: `docker-compose down`

---
*Built with Next.js, FastAPI, Google Gemini, and Tailwind/Vanilla CSS.*
