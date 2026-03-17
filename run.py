#!/usr/bin/env python3
"""Launcher for Studio Legale AI - Legal Experts Workflow."""

import os
import sys


def main():
    # Check for API key
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("\n" + "=" * 60)
        print("  STUDIO LEGALE AI - Workflow Esperti Legali")
        print("=" * 60)
        print()
        print("  ATTENZIONE: ANTHROPIC_API_KEY non configurata.")
        print()
        print("  Per utilizzare il workflow completo, imposta la")
        print("  variabile d'ambiente ANTHROPIC_API_KEY:")
        print()
        print("    export ANTHROPIC_API_KEY='sk-ant-...'")
        print()
        print("  L'applicazione si avvierà comunque per mostrare")
        print("  l'interfaccia grafica.")
        print("=" * 60 + "\n")

    try:
        import uvicorn
    except ImportError:
        print("Installazione dipendenze...")
        os.system(f"{sys.executable} -m pip install -r requirements.txt")
        import uvicorn

    print("\n  Studio Legale AI avviato su http://localhost:8000\n")

    uvicorn.run(
        "backend.app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )


if __name__ == "__main__":
    main()
