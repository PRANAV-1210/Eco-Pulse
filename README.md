# EcoPulse

EcoPulse is an explainable environmental incident screening and investigation-prioritization system. It groups scattered citizen reports into suspected incident clusters, ranks candidate source locations, and surfaces investigation leads so human investigators know where to verify first.

> Note: Demo reports and waterway nodes are **synthetic** placeholder data for screening and prioritization workflows only.

## Running on Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.app
```

Then open:
- Map & Citizen Report Form: http://127.0.0.1:5000/
- Investigator Desk: http://127.0.0.1:5000/desk
