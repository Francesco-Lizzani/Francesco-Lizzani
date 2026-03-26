#!/usr/bin/env python3
"""Launcher for Studio Legale AI - Multi-Model Legal Workflow."""

import os
import sys
from pathlib import Path


def main():
    # Load .env file if present
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip())

    has_claude = bool(os.environ.get("ANTHROPIC_API_KEY"))
    has_openai = bool(os.environ.get("OPENAI_API_KEY"))

    print("\n" + "=" * 60)
    print("  STUDIO LEGALE AI - Workflow Multi-Modello")
    print("  Claude + OpenAI | 4 Nodi")
    print("=" * 60)

    if not has_claude and not has_openai:
        print()
        print("  ATTENZIONE: Nessuna API key configurata.")
        print()
        print("  Per utilizzare i modelli Claude:")
        print("    export ANTHROPIC_API_KEY='sk-ant-...'")
        print()
        print("  Per utilizzare i modelli OpenAI:")
        print("    export OPENAI_API_KEY='sk-proj-...'")
        print()
        print("  L'applicazione si avviera' comunque per mostrare")
        print("  l'interfaccia grafica.")
    else:
        print()
        if has_claude:
            print("  Claude API: configurata")
        else:
            print("  Claude API: non configurata (modelli Claude non disponibili)")
        if has_openai:
            print("  OpenAI API: configurata")
        else:
            print("  OpenAI API: non configurata (modelli OpenAI non disponibili)")

    print("=" * 60 + "\n")

    try:
        import uvicorn
    except ImportError:
        print("Installazione dipendenze...")
        os.system(f"{sys.executable} -m pip install -r requirements.txt")
        import uvicorn

    print("  Studio Legale AI avviato su http://localhost:8000\n")

    uvicorn.run(
        "backend.app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )


if __name__ == "__main__":
    main()
