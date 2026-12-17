# EcoPulse Agent Guidelines

Every agent working on this repository must follow these rules:

1. **Project**: EcoPulse is an explainable environmental incident screening and investigation-prioritization system. It connects scattered citizen reports into suspected incident clusters, ranks candidate source locations, and recommends where human investigators should verify first.
2. **Wording rules**: Never claim EcoPulse detects pollution, confirms contamination, identifies a verified polluter, models real hydrology, or that the priority score is a validated probability. Use the words **"suspected"**, **"candidate"**, and **"investigation lead"**. Label all demo data as **synthetic**.
3. **Ownership**: Only edit files in your own owner folder (`analysis/` = Gourav, `backend/` = Yash, `frontend/` = Pranav). Ask before touching another person's folder or `docs/api_contract.md`.
4. **Stack**: Python 3.11+, Flask, SQLite, plain HTML/CSS/JS, Leaflet. The `analysis/` folder uses only the Python standard library. No build tools. No extra dependencies without adding them to `requirements.txt`.
5. **No external API dependency**: The engine must work with no external API. Any LLM feature is optional and must have a template fallback.
6. **Secrets**: Never commit `.env` or API keys.
7. **Git**: Work on your own branch, make small commits, and pull `main` before pushing.
8. **Contract**: `docs/api_contract.md` is the source of truth for data shapes.
9. **Environment**: Environment is Windows with PowerShell. Use `python` commands that work on Windows and avoid bash-only syntax.
