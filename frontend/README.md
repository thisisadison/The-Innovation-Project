# Frontend

The Innovation Dashboard web UI: plain HTML, CSS and JavaScript, served by the FastAPI app at `/`. No build step.

## AI Detection tab (Editorial Integrity)

The "AI Detection" sidebar module is self-contained so it stays out of the way of the rest of the dashboard:

- `js/ai-detection.js` — the whole view (paste or multi-file upload; list of results, where ticked rows can be re-run
  or deleted from one bar; report with a score on every passage, the reasons behind each flagged one, and Re-run /
  Delete). It registers its EN/中文 strings with
  `I18N.extend()` and exposes `window.AIDetection.load()`, which `app.js` calls for the `ai-detection` view.
- `css/ai-detection.css` — uses only the design tokens from `styles.css`, so light/dark themes follow the dashboard.
- Hooks in shared files: the nav item and `#panel-ai-detection` in `index.html`, and the `ai-detection` entries in
  `app.js` (view lists, hero title, `renderActiveView`).
- Backend: `/api/ai-detection` (see `backend/api/routers/ai_detection.py`; `/docs` has the schemas).
- The "Detector ready" line comes from `/health/models`; its tooltip lists the running models, the profile and the device.
- The AI result is shown as soon as it is ready; while `refs_pending` is true the page keeps asking for the references.
- `ai-detection-dev.html` is a bare developer page for the same API.
