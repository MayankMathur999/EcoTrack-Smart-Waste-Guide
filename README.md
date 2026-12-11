# EcoTrack — Smart Local Waste & Recycling Guide + Pickup Tracker

A runnable full-stack MVP built from the supplied execution plan. It includes waste-item search, disposal guidance, sample collection schedules, a Leaflet/OpenStreetMap drop-off map, community reporting, image upload intake, and a basic stats dashboard.

## Run locally (Windows / macOS / Linux)

1. Install Python 3.10–3.12 (recommended for broad package compatibility).
2. Open a terminal in this folder.
3. Create and activate a virtual environment:

   **Windows PowerShell**
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   **macOS/Linux**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

4. Install dependencies and start the server:
   ```bash
   pip install -r requirements.txt
   uvicorn app:app --reload
   ```
5. Open http://127.0.0.1:8000. API documentation: http://127.0.0.1:8000/docs.

## Features

- 50 seeded waste items across disposal categories, searchable by item/category/instructions.
- Sample weekly collection schedule.
- Map with sample drop-off points using Leaflet and OpenStreetMap.
- Community reports stored in SQLite, with browser geolocation support.
- Image upload intake endpoint and explicit low-confidence fallback to text search.
- Basic dashboard metrics.

## Important prototype limitations

- The execution plan calls for 200+ locally validated items, official municipal collection schedules/drop-off points, login, notifications, a trained MobileNet/EfficientNet model at 80%+ accuracy, anti-spam controls, and a real pilot. Those are not honestly deliverable or verifiable in one evening.
- The map markers and schedules are illustrative demo data centred around Kishangarh; they are **not verified facilities or official collection schedules**. Replace them with authoritative local information before public use.
- Photo upload is implemented, but a trained visual model is not bundled. The endpoint deliberately reports low confidence and directs users to text search rather than pretending to recognise the image.
- Authentication, push notifications, moderation, rate limiting, and municipal feeds are not enabled in this MVP.
- Leaflet tiles and Google Fonts need an internet connection. Core API and local item search work offline after dependencies are installed.

## API endpoints

- `GET /api/health`
- `GET /api/items?q=&category=`
- `GET /api/categories`
- `GET /api/schedule`
- `GET /api/dropoffs`
- `GET /api/reports`
- `POST /api/reports`
- `POST /api/classify` (multipart image upload)
- `POST /api/feedback`
- `GET /api/stats`

## Suggested next steps toward the supplied 13-week plan

1. Verify city/ward rules and replace all sample schedule and map data with official sources.
2. Expand and quality-check the item catalogue to 200+ entries.
3. Add authentication, role-based moderation, rate limits, and notifications.
4. Train/evaluate a MobileNet or EfficientNet model on suitable datasets; use a confidence threshold and the existing text-search fallback.
5. Run a controlled pilot, gather corrections, and publish an impact report.
