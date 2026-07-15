# Jarvis AI Voice Assistant

A Python voice assistant inspired by Jarvis. It supports speech-to-text, text-to-speech, live web search, follow-up conversation, and optional always-on wake-word mode.

## Features

- Voice input and spoken responses
- Groq Whisper STT + Llama-style LLM workflow
- Edge TTS playback with offline fallback options
- Optional FastAPI visual wheel interface
- Web search and simple browser-opening tools
- Wake phrase support for hands-free usage

## Setup

```bash
pip install -r requirements.txt
copy .env.example .env
python main.py
```

Add your API key to `.env`:

```env
GROQ_API_KEY=your_groq_api_key_here
```

## Notes

This repository intentionally excludes `.env`, logs, local zips, and any private API key files.
