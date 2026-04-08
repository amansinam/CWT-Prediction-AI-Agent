# 🚀 CrowdWisdomTrading — Prediction Market AI Agent System

An intelligent system that discovers top traders across prediction markets (Polymarket, Kalshi) and recommends traders to copy based on your queries using LLM reasoning, niche classification, and retrieval-augmented generation (RAG).

## 📋 Overview

**CrowdWisdomTrading** combines multiple AI agents to:
1. **Discover traders** from Polymarket & Kalshi APIs
2. **Classify traders** into prediction market niches
3. **Enrich knowledge** with RAG (research context)
4. **Recommend traders** for specific events/queries
5. **Learn over time** with a closed feedback loop

Perfect for:
- 📈 Finding consistent prediction market traders
- 🎯 Identifying specialists in specific domains  
- 💼 Copy-trading based on AI recommendations
- 🔬 Research on prediction market patterns

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     CrowdWisdomTrading                           │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  INPUT: User Query (event/question)                              │
│    │                                                              │
│    ▼                                                              │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │ 1. TRADER DISCOVERY                                     │    │
│  │    ├─ PolymarketTrackerAgent (LLM + tools)            │    │
│  │    ├─ KalshiTrackerAgent (LLM + tools)                │    │
│  │    └─ Output: {id, win_rate, score, niche}            │    │
│  └─────────────────────────────────────────────────────────┘    │
│    │                                                              │
│    ▼                                                              │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │ 2. NICHE CLASSIFICATION (NicheMappingAgent)            │    │
│  │    ├─ Keyword matching                                 │    │
│  │    ├─ LLM ranking                                      │    │
│  │    └─ Output: ONE niche per trader                     │    │
│  └─────────────────────────────────────────────────────────┘    │
│    │                                                              │
│    ▼                                                              │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │ 3. RAG ENRICHMENT (ResearchAgent → RAGStore)           │    │
│  │    ├─ Fetch event research                             │    │
│  │    ├─ Store in vector-ready format                     │    │
│  │    └─ Retrieve context for recommendation              │    │
│  └─────────────────────────────────────────────────────────┘    │
│    │                                                              │
│    ▼                                                              │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │ 4. RECOMMENDATION (RecommendationAgent)                │    │
│  │    ├─ Classify event niche                             │    │
│  │    ├─ Filter traders by niche                          │    │
│  │    ├─ Rank by win_rate + score                         │    │
│  │    └─ Output: Best trader + explanation                │    │
│  └─────────────────────────────────────────────────────────┘    │
│    │                                                              │
│    ▼                                                              │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │ 5. LEARNING LOOP                                        │    │
│  │    ├─ Store feedback                                   │    │
│  │    ├─ Update trader scores                             │    │
│  │    └─ Persist improvements to disk                     │    │
│  └─────────────────────────────────────────────────────────┘    │
│    │                                                              │
│    ▼                                                              │
│  OUTPUT: {                                                        │
│    "event": "Will Bitcoin hit $50k?",                           │
│    "niche": "Crypto",                                           │
│    "recommended_trader_id": "0xABC123...",                      │
│    "win_rate": 0.78,                                            │
│    "reason": "Strong Crypto specialist | Win rate: 78%"        │
│  }                                                               │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 🎯 Key Features

### 1. **Multi-Agent Coordination**
- **PolymarketTrackerAgent**: Discovers traders from Polymarket
- **KalshiTrackerAgent**: Discovers traders from Kalshi
- **NicheMappingAgent**: Classifies traders into 5 niches
- **ResearchAgent**: Enriches knowledge with web research
- **RecommendationAgent**: Returns best trader for any event
- **ChatAgent**: Interactive copy-trade advisor

### 2. **Intelligent Niche Classification**
- Supports 5 niches: **Sports**, **Politics**, **Crypto**, **Finance**, **Weather**
- Deterministic: Each trader gets **ONE primary niche**
- Hybrid approach: Keywords first, LLM fallback
- Confidence scoring

### 3. **RAG (Retrieval-Augmented Generation)**
```python
# Store research findings
rag.add({
    "event": "Bitcoin $50k",
    "niche": "Crypto",
    "snippet": "ETF inflows accelerate Q1 2026"
})

# Retrieve context for recommendations
context = rag.search_by_niche("Crypto")
```

### 4. **Persistent Trader Memory**
- Loads existing traders before pipeline
- Merges new traders with existing (no data loss)
- Automatic backup to `traders_backup.json`
- JSON validation before saving

### 5. **Closed Learning Loop**
```
Trader Performance Evaluated
         ↓
Score Updated (+0.05 to -0.15)
         ↓
Feedback Recorded
         ↓
Future Recommendations Improved
```

### 6. **Error Resilience**
- Network failures → Deterministic fallback traders
- Always returns ≥5 traders minimum
- Clear error logging for debugging
- Timeout: 10 seconds (fast failure detection)

---

## 📦 Installation

### Prerequisites
- Python 3.9+
- Virtual environment (recommended)
- OpenRouter API key ([get one free](https://openrouter.ai))

### Setup

```bash
# Clone or download the project
cd crowdwisdom-trading

# Create virtual environment
python -m venv venv
source venv/Scripts/activate  # Windows
source venv/bin/activate      # macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env  # Edit with your API keys
```

### Environment Variables

```bash
# .env
# Get free key at https://openrouter.ai
OPENROUTER_API_KEY=sk-or-v1-xxxxx

# Model (use gpt-3.5-turbo for reliability)
OPENROUTER_MODEL=openai/gpt-3.5-turbo

# Optional: Apify for web scraping
APIFY_TOKEN=apify_api_xxxxx

# Logging
LOG_LEVEL=INFO
DATA_DIR=./data
LOG_DIR=./logs
```

---

## 🚀 Usage

### Mode 1: Full Pipeline (Discovery → Recommendation → Learning)
```bash
python main.py --mode full --top-n 10
```

### Mode 2: Polymarket Traders Only
```bash
python main.py --mode polymarket --top-n 5 --json-output
```

### Mode 3: Kalshi Traders Only
```bash
python main.py --mode kalshi --top-n 5
```

### Mode 4: Research Specific Event
```bash
python main.py --mode research --query "Bitcoin price 2026" --niche Crypto
```

### Mode 5: Interactive Chat
```bash
python main.py --mode chat
# Then ask: "Who should I copy for NBA Finals?"
```

### Mode 6: Demo (No API Keys Required)
```bash
python main.py --mode demo
```

### Mode 7: Recommendation Query
```bash
python main.py --mode recommendation --query "Best trader for Fed rate decision?"
```

---

## 💡 Example Output

### JSON Output
```json
{
  "event": "Will Bitcoin hit $50k by June?",
  "niche": "Crypto",
  "recommended_trader_id": "0xBTC_ANALYST_001",
  "win_rate": 0.78,
  "score": 0.82,
  "platform": "polymarket",
  "reason": "Strong Crypto specialist | Win rate: 78% | Score: 0.82/1.0",
  "confidence": 0.92
}
```

### CLI Output
```
🏆 Top Traders Discovered
┏─────────────┳─────────────────────┳─────────┳──────────────┳──────────────────┳──────────────┓
┃ Platform    ┃ Trader ID           ┃   Score ┃   Win Rate   ┃ Primary Niche    ┃ Recommend    ┃
┡─────────────╇─────────────────────╇─────────╇──────────────╇──────────────────╇──────────────┡
│ polymarket  │ 0xBTC_ANALYST_001   │ 0.820   │     78.00%   │ Crypto           │ [COPY]       │
│ kalshi      │ 0xELECTION_PRO_001  │ 0.760   │     72.00%   │ Politics         │ [COPY]       │
│ polymarket  │ 0xSPORTS_GURU_001   │ 0.710   │     68.00%   │ Sports           │ [WATCH]      │
└─────────────┴─────────────────────┴─────────┴──────────────┴──────────────────┴──────────────┘
```

---

## 🔧 API Reference

### RecommendationAgent

```python
from agents.recommendation_agent import RecommendationAgent

# Initialize
agent = RecommendationAgent(llm, niche_agent)

# Get recommendation
result = await agent.recommend(
    event="Will Trump win 2026 midterms?",
    traders=[...],
    rag_context="Recent polling shows..."
)
# Returns: {event, niche, recommended_trader_id, reason, confidence}
```

### TraderStore (Persistence)

```python
from tools.trader_store import TraderStore

store = TraderStore("./data")

# Load existing traders
traders = store.load()

# Save with merge (doesn't overwrite)
store.save(traders, mode="merge")

# Get stats
stats = store.stats()  # Returns: {traders_count, backup_exists, ...}
```

### RAGStore (Knowledge)

```python
from rag.store import RAGStore

rag = RAGStore()

# Add research
rag.add_many([{
    "event": "Bitcoin $50k",
    "niche": "Crypto",
    "snippet": "..."
}])

# Retrieve context
context = rag.search("Bitcoin", top_k=5)
niches = rag.search_by_niche("Crypto")
```

---

## 📊 Data Persistence

### Files
```
data/
├── traders.json              # Main trader database
├── traders_backup.json       # Automatic backup
├── feedback_loop.jsonl       # Learning loop records
└── rag_store.json           # Research knowledge
```

### Trader Schema
```python
{
    "id": "0xABC123...",
    "platform": "polymarket",  # or "kalshi"
    "win_rate": 0.78,
    "total_trades": 156,
    "score": 0.82,             # Consistency score
    "primary_niche": "Crypto", # ONE ONLY
    "source": "real",          # or "fallback"
    "niche_confidence": 0.92
}
```

---

## 🧠 How It Works

### 1. Trader Discovery
```
API Call (Polymarket/Kalshi)
    ↓
    LLMAgent with tools → analyze wallets
    ↓
    Parse results → normalize schema
    ↓
    Fallback to deterministic traders if API fails
    ↓
    Return ≥5 traders ALWAYS
```

### 2. Niche Classification
```
Market titles / active niches
    ↓
    Keyword matching (fast path)
    ↓
    If ambiguous → LLM ranking
    ↓
    ONE niche per trader (deterministic)
    ↓
    Log confidence score
```

### 3. Recommendation
```
User Query: "Best trader for Bitcoin?"
    ↓
    Classify event niche → "Crypto"
    ↓
    Filter traders by niche
    ↓
    Rank: score(trader) = win_rate*0.5 + score*0.5
    ↓
    Generate reason + confidence
    ↓
    Return best trader + explanation
```

### 4. Learning Loop
```
Trader recommended
    ↓
    LLM evaluates performance (simulated)
    ↓
    score_delta = [-0.15, +0.15]
    ↓
    new_score = old_score + delta*0.1
    ↓
    Save feedback + updated scores
    ↓
    Future recommendations use updated scores
```

---

## 📋 Example: Demo Queries

Run the demo to see all features in action:

```bash
python examples/demo_queries.py
```

Includes queries for:
- 🪙 Bitcoin price prediction
- 🗳️ US election outcomes
- 🏀 NBA Finals prediction
- 💰 Federal Reserve decisions
- 🌪️ Hurricane forecasting

Each shows: Query → Processing → Recommendation → Explanation

---

## 🔐 API Keys

### OpenRouter (Required)
1. Sign up at https://openrouter.ai
2. Generate API key
3. Add to `.env`: `OPENROUTER_API_KEY=sk-or-v1-xxxxx`
4. Uses `openai/gpt-3.5-turbo` by default (stable, widely available)

### Apify (Optional)
- For enhanced web scraping capabilities
- Get free tier at https://apify.com
- Add to `.env`: `APIFY_TOKEN=apify_api_xxxxx`

---

## 🛠️ Tech Stack

| Component | Tech | Purpose |
|-----------|------|---------|
| **LLM** | OpenRouter (gpt-3.5-turbo) | Agent reasoning |
| **Agents** | Custom ReAct framework | Tool-calling coordination |
| **API Client** | httpx | Async HTTP |
| **Storage** | JSON + JSONL | Persistent memory |
| **CLI/Display** | Rich | Beautiful terminal output |
| **Logging** | Python logging | Debug & monitoring |

---

## 🐛 Troubleshooting

### Issue: `getaddrinfo failed` (Network Error)
**Solution**: System automatically falls back to deterministic traders. Check your internet connection.

### Issue: Empty trader table
**Solution**: Ensure traders are loaded before pipeline:
```python
traders = store.load()  # Load existing
traders += new_traders   # Add discovered
```

### Issue: LLM 404 errors
**Solution**: 
- Verify `OPENROUTER_API_KEY` in `.env`
- Check with: `python -c "from tools.llm_client import LLMClient; import asyncio; asyncio.run(LLMClient().simple('hi'))"`

### Issue: Traders not persisting
**Solution**: Check permissions on `./data` directory, ensure JSON valid:
```bash
python -c "import json; json.load(open('data/traders.json'))"
```

---

## 📈 Performance

| Metric | Value | Notes |
|--------|-------|-------|
| API Timeout | 10 seconds | Fast failure detection |
| Min Traders | 5 per platform | Guaranteed output |
| Niche Classification | <100ms | Keyword matching + LLM |
| Recommendation | <500ms | Filtering + ranking |
| Persistence | Real-time | No data loss |

---

## 🚦 Future Enhancements

- [ ] Vector embeddings (FAISS) for semantic RAG search
- [ ] Real trader performance tracking (API integration)
- [ ] Multi-niche support per trader (expert specialization)
- [ ] Web UI dashboard
- [ ] Mobile app for recommendations
- [ ] Real-time market monitoring
- [ ] Advanced risk analysis

---

## 📝 License

MIT License — See LICENSE file

---

## 👨‍💻 Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing`)
5. Open Pull Request

---

## 📧 Support

For issues, questions, or suggestions:
- Open an issue on GitHub
- Check existing documentation
- Run `python main.py --mode demo` to verify setup

---

**Built with ❤️ for prediction market enthusiasts**
# CWT-Prediction-AI-Agent
