# LangChain & LangGraph Real Estate Agent POC 🏠🤖

A state-of-the-art AI assistant for the real estate industry, powered by **LangChain**, **LangGraph**, and **Groq (Llama 3.1)**. This agent provides a conversational interface for property analytics, search, and lead tracking.

## ✨ Features

- **Property Analytics:** Retrieve real-time view counts and engagement data for specific listings.
- **Advanced Search:** Find properties using complex filters like city, state, bedrooms, bathrooms, and price ranges.
- **Lead Tracking:** Monitor property visitors and leads with automated filtering and Base-64 data decoding.
- **Stateful Intelligence:** Built on LangGraph to handle multi-step reasoning, tool execution, and dynamic routing.
- **High Performance:** Optimized with **Groq** for ultra-fast LLM responses.

## 🛠️ Tech Stack

- **Framework:** [LangChain](https://www.langchain.com/) & [LangGraph](https://langchain-ai.github.io/langgraph/)
- **LLM Engine:** [Groq](https://groq.com/) (Llama-3.1-8b-instant)
- **Programming Language:** Python 3.9+
- **APIs:** AWS Lambda-based Property Services

## 🚀 Getting Started

### Prerequisites

- Python 3.9+ installed
- A [Groq API Key](https://console.groq.com/keys)

### Installation

1. **Clone the repository:**
   ```bash
   git clone <your-repo-url>
   cd langgraphPOC
   ```

2. **Create a virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables:**
   Create a `.env` file in the root directory and add the following (no defaults used in code):
   ```env
   GROQ_API_KEY="your_groq_api_key"
   
   PROPERTY_VIEWS_URL="your_property_views_endpoint"
   PROPERTY_DETAILS_URL="your_property_details_endpoint"
   
   # Property Visitors Config
   PROPERTY_VISITORS_URL="your_visitors_base_url"
   PROPERTY_VISITORS_API_KEY="your_api_key"
   PROPERTY_VISITORS_READER_AGENT="your_email@example.com"
   PROPERTY_VISITORS_ORIGIN="your_origin_url"
   ```

## 🖥️ Usage

Run the main entry point to start interacting with the agent:

```bash
python main.py
```

### Example Queries:
- *"How many views are there for property ABC12345?"*
- *"Show me 3 bedroom houses in Seattle under $1,000,000."*
- *"Give me a list of recent visitors for property XYZ789."*

## 📁 Project Structure

- `agent.py`: Core LangGraph definition and node logic.
- `main.py`: Interactive CLI wrapper for the agent.
- `tools/`: Modular LangChain tools for interacting with external real estate APIs.
- `.env`: (Local only) Sensitive configuration and API keys.
- `requirements.txt`: Project dependencies.

---
Built with ❤️ for Real Estate Innovation.
