# Zippto deployment checklist

## Before deployment
- [ ] Run backend and verify `/api/health` returns `status: ok`.
- [ ] Run frontend and test all seven navigation sections.
- [ ] Check A/B experiment values against the customer assignment base.
- [ ] Push the project to a private or public GitHub repository.

## Render backend
- Root directory: repository root
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
- Environment: `CORS_ORIGINS=https://YOUR-VERCEL-DOMAIN`

## Vercel frontend
- Root directory: `frontend`
- Framework: Vite
- Build command: `npm run build`
- Output directory: `dist`
- Environment: `VITE_API_URL=https://YOUR-RENDER-BACKEND`

After deploy, open the Vercel URL and test Overview, A/B experiment, Simulator and AI assistant.
