# MCP Server Claude - OpenAI Agent Builder Integration

Server MCP + Proxy OpenAI-compatible che consente di usare **tutti i modelli Claude** nell'**Agent Builder di OpenAI**.

## Modelli Disponibili

| Alias | Model ID | Descrizione |
|-------|----------|-------------|
| `claude-opus-4` | claude-opus-4-20250514 | Il più potente, ragionamento complesso |
| `claude-sonnet-4` | claude-sonnet-4-20250514 | Equilibrio potenza/velocità |
| `claude-haiku-3.5` | claude-haiku-3-5-20241022 | Veloce ed economico |
| `claude-opus-4.6` | claude-opus-4-6 | Ultima generazione Opus |
| `claude-sonnet-4.6` | claude-sonnet-4-6 | Ultima generazione Sonnet |
| `claude-haiku-4.5` | claude-haiku-4-5-20251001 | Ultima generazione Haiku |

## Componenti

### 1. MCP Server (`server.py`)
Server che implementa il **Model Context Protocol** (MCP) per esporre i modelli Claude come tool.

**Tool disponibili:**
- `list_models` - Elenca tutti i modelli Claude disponibili
- `chat` - Invia messaggi a Claude (multi-turno, system prompt, vision)
- `chat_stream` - Chat con supporto streaming
- `create_embedding_proxy` - Info sulle alternative per embeddings

### 2. OpenAI-Compatible Proxy (`openai_proxy.py`)
Server REST che espone l'API Claude nel formato OpenAI (`/v1/chat/completions`), pronto per l'integrazione come **Custom Model Provider** in Agent Builder.

**Endpoint:**
- `GET /v1/models` - Lista modelli
- `POST /v1/chat/completions` - Chat completions (streaming e non)
- `GET /health` - Health check

**Funzionalita:**
- Traduzione completa messaggi OpenAI <-> Anthropic
- Streaming SSE compatibile
- Supporto tool/function calling
- Supporto immagini (vision)
- Alias modelli OpenAI -> Claude (`gpt-4` -> `claude-opus-4`, ecc.)

## Setup

```bash
cd mcp-server-claude
pip install -r requirements.txt
cp .env.example .env
# Modifica .env con la tua ANTHROPIC_API_KEY
```

## Uso

### Avvio MCP Server (per integrazione MCP)
```bash
python server.py
```

### Avvio Proxy OpenAI-compatible (per Agent Builder)
```bash
python openai_proxy.py
# Server disponibile su http://localhost:9090/v1
```

## Configurazione in OpenAI Agent Builder

1. Vai su **Agent Builder** > **Settings** > **Custom Model Provider**
2. Configura:
   - **Base URL**: `http://localhost:9090/v1` (o il tuo URL pubblico)
   - **API Key**: la tua `ANTHROPIC_API_KEY`
   - **Model**: `claude-sonnet-4` (o qualsiasi alias dalla tabella sopra)
3. Salva e inizia a usare Claude nel tuo agente!

## Configurazione MCP in Claude Desktop / Cursor / VS Code

Aggiungi al tuo file di configurazione MCP:

```json
{
  "mcpServers": {
    "claude-models": {
      "command": "python",
      "args": ["/percorso/mcp-server-claude/server.py"],
      "env": {
        "ANTHROPIC_API_KEY": "sk-ant-..."
      }
    }
  }
}
```

## Esempi

### Chat via Proxy (curl)
```bash
curl http://localhost:9090/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-ant-..." \
  -d '{
    "model": "claude-sonnet-4",
    "messages": [
      {"role": "system", "content": "Sei un esperto legale italiano."},
      {"role": "user", "content": "Spiega la differenza tra dolo e colpa."}
    ],
    "temperature": 0.3,
    "max_tokens": 2000
  }'
```

### Chat con streaming
```bash
curl http://localhost:9090/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "claude-opus-4.6",
    "messages": [{"role": "user", "content": "Ciao!"}],
    "stream": true
  }'
```

### Con Function Calling
```bash
curl http://localhost:9090/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "claude-sonnet-4",
    "messages": [{"role": "user", "content": "Che tempo fa a Roma?"}],
    "tools": [{
      "type": "function",
      "function": {
        "name": "get_weather",
        "description": "Ottieni il meteo",
        "parameters": {
          "type": "object",
          "properties": {"city": {"type": "string"}},
          "required": ["city"]
        }
      }
    }]
  }'
```
