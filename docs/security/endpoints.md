# Endpoint table

One row per route. The app has no sign-in, no users, no cookies and no database, so both routes are public by design. Each rule names the test that proves it. Source of the method: `security-checklist.md` of the project-upgrade skill. Last checked: 2026-12-09.

| Route | Who may call | Input | Output | Limits (rate, size, cost) | Tests |
|---|---|---|---|---|---|
| `GET /api/health` | Anyone (public on purpose, it says only that the API is alive) | None | `{"status": "ok"}` and nothing else. The model name and all settings stay private. | None needed: no input, no cost | `backend/tests/test_health.py` |
| `POST /api/chat` (server-sent events) | Anyone (public on purpose). No cookies, so no CSRF risk. | JSON body checked by Pydantic. Unknown fields are refused (422). At most 40 `messages`. Visitor text up to 2,000 characters, up to 4 images of 1 MB each, with the real type checked by its first bytes. `sport_focus` is a fixed list plus a team name of up to 60 characters. `board` is a field or a wheel with checked shapes and ranges. | Only these events: `text`, `field_placement` (checked by the server), `blocked`, `error`, `done`. Error text is short and fixed; provider detail goes to the log only. | Body up to 4.5 MB (HTTP 413). Only the last 20 Messages reach the model. Reply up to 1,500 tokens, at most 3 model calls and 2 screen calls per request. Per IP: the Vercel firewall rule (20 requests per 10 minutes, then a 1-hour block), set outside the code. Cost: a daily cap on all requests (`DAILY_CHAT_LIMIT`, default 500 per UTC day). On Vercel the cap is per warm instance, a best-effort brake and not a global guarantee. | `test_chat_api.py` (shape, unknown fields, 40-message limit), `test_input_guard.py` (limits, screen, forged history), `test_daily_cap.py` (daily cap), `test_chat_images_and_sport.py` (images, sport) |

## Not an endpoint of this app

`/docs`, `/redoc` and `/openapi.json` are the default FastAPI pages. Locally they work. On Vercel the rewrite sends only `/api/*` to the API, so they should not be reachable there (not checked on the live site).

## What a visitor can still do

- Send up to the daily cap in questions from many IP addresses. The firewall rule and the cap only slow this down. The owner decided not to set a credit limit at the model provider.
- Try new prompt-injection wording. The screen is a classifier, so it can miss a new attack. The structure layer (no secrets or powers in the prompt, server-checked tool calls) limits the damage.
