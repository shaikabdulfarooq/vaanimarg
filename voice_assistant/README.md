# VaaniMarg Voice Assistant
# A standalone, isolated multilingual voice navigation assistant.
#
# All code lives under voice_assistant/. No existing VaaniMarg file is modified.
#
# Quick start (PowerShell, from repo root):
#   cd voice_assistant
#   python -m venv .venv
#   .\.venv\Scripts\Activate.ps1
#   pip install -r requirements.txt
#   python -m main
#
# Then open voice_assistant/demo/index.html in a browser.
#
# Supported languages (prototype): Telugu (te), Hindi (hi), English (en).
# ASR/TTS default to browser Web Speech API (free, no credentials).
# Backend providers (BHASHINI/AI4Bharat) require separate registration and
# credentials, which must be placed in voice_assistant/.env (never committed).
