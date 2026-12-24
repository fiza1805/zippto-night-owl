# Zippto — Night Owl Intelligence (Full-stack)

A full-stack business intelligence web application built from the supplied Zippto data. React + TypeScript frontend, FastAPI/Pandas/SciPy backend, Recharts visualizations, and a dataset-grounded analytics assistant.

## Features
- Executive overview with KPIs, daily trends, status mix and city snapshot
- City performance and unit economics
- Night vs day analysis
- Free-delivery A/B experiment using intent-to-treat population (assignment list is the denominator; customers without orders receive zero margin), Welch's two-sample t-test and confidence interval
- Night operations what-if simulator
- Descriptive business insights
- Conversational analytics assistant. This version is a deterministic, grounded analytics assistant, not an external LLM integration; it does not invent answers or require an API key.
- CSV export of city performance

## Data
The original `orders.csv.gz` and `experiment_assignment.csv` files are preserved in `data/`. Operational dashboards exclude records explicitly marked as test. Experiment analysis includes every assigned customer, even if they have no non-test order margin.

## Local run — Windows
Prerequisites: Python 3.12+ and Node.js LTS (Node is only needed for the frontend).

1. Double-click `start_backend.bat`. Wait until it reports Uvicorn running at `http://127.0.0.1:8000`.
2. In a second terminal, double-click `start_frontend.bat` (or run it from PowerShell). It installs npm packages and starts Vite.
3. Open `http://localhost:5173`.

Backend API docs: `http://127.0.0.1:8000/docs`.

## Deploy
- Backend: deploy this repository to Render using the included `Procfile`; set runtime to Python 3.12 if asked. Add environment variable `CORS_ORIGINS` with your deployed frontend origin.
- Frontend: deploy the `frontend` folder to Vercel. Set build command `npm run build`, output directory `dist`, and environment variable `VITE_API_URL` to the deployed backend base URL (no trailing slash).
- Ensure the repository contains the `data` directory. The compressed orders dataset is ~14.7 MB.

## Important notes
- The A/B test is a customer-level intent-to-treat comparison and uses the assignment table as the population base.
- The simulator is directional, not a demand forecast; it assumes average existing night-order margin remains constant while the requested per-order fee/cost changes apply.
- AI assistant answers are computed from the included dataset using transparent rules. A hosted LLM provider can be connected later if required; this build deliberately avoids pretending an LLM is active.

## Validation performed on the supplied files
- API data load: 335,647 non-test orders; 42,000 experiment assignments; four cities.
- Intent-to-treat groups: control 20,902; free delivery 21,098.
- Recomputed free-delivery minus control customer margin: -₹17.51 per assigned customer; Welch p-value approximately 0.001375; 95% CI approximately -₹28.24 to -₹6.79. The result is statistically significant in this dataset and favors control on contribution margin.
