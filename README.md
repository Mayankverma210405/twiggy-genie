# Twiggy Genie

An AI-powered food ordering platform that enables users to
discover restaurants, manage carts and place orders through
natural language using the Model Context Protocol (MCP).

Built for India AI Open 2026 - Round 2, AI Engineer (Build).

## Architecture

- Twiggy Commerce API
- Twiggy MCP Server
- Genie AI Web Assistant

## Technology Stack

| Component | Technology |
|-----------|------------|
| Backend | Python, FastAPI |
| Database | PostgreSQL (planned) |
| MCP Server | Official Python MCP SDK (planned) |
| Frontend | React, TypeScript (planned) |

## Dataset

- 120 restaurants
- 3,000 dishes
- 6 cities
- 40 sample evaluation intents

## Implementation Status

- [x] Project initialization
- [x] Dataset validation
- [x] FastAPI application
- [x] Health check endpoint
- [ ] PostgreSQL integration
- [ ] Authentication and user profiles
- [ ] Restaurant and menu search
- [ ] Cart management
- [ ] Order lifecycle simulator
- [ ] MCP server
- [ ] Dietary and allergen guardrails
- [ ] AI ordering agent
- [ ] Streaming web interface
- [ ] End-to-end evaluations
- [ ] Deployment

## Local Development

Requires Python 3.12.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

Place the official dataset at data/raw/twiggy_genie_v1.zip.

### Validate Dataset

```bash
python3 scripts/validate_data.py
```

### Start Backend

```bash
python -m uvicorn backend.main:app --reload
```

## AI Usage Log

### 22 December 2026

ChatGPT assisted with architecture planning, dataset analysis,
validation scripts, FastAPI initialization and environment
troubleshooting.
