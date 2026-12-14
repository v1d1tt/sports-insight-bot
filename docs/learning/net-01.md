# net-01: bad network and search

## What this slice did

- Ran the 11 [bad-network cases](../testing/bad-network.md) and fixed the failures.
- Added search setup: title, description, Open Graph tags, real text in the HTML, `robots.txt`, `sitemap.xml`.

## How it flows

**The still page.** `frontend/index.html` has a plain HTML copy of the page inside `<div id="app">`. The browser draws it as soon as the CSS arrives, before the script. `main.ts` removes it with `replaceChildren()` and then calls `mount()`. The removal is needed: Svelte's `mount()` adds to the target and keeps what is there. Search engines and link previews that run no JavaScript read the same HTML.

**Time limits** (`chat-stream.ts`). One `AbortController` ends the fetch for Stop and for the limits.

1. FastAPI sends a `: ping` comment every 15 seconds when a stream is quiet.
2. A `TransformStream` restarts a 45-second timer on every chunk of bytes. No bytes means the connection is dead.
3. A second, 2-minute timer restarts on every event. Pings with no event mean the model is stuck.
4. Before the reply starts, the first timer also allows for the upload (20 KB per second), so a photo on a slow network is not cut off.

**Unanswered Message.** `ChatSession.unanswered` is derived from the saved Messages: the last one sent is the Visitor's. It needs no new stored state, so it is right after a reload too.

**Search Console tag.** The `google-site-verification` tag in `index.html` proves that the owner controls the site. It is public, not a secret. Keep it: Google checks it again from time to time.

**Search files.** Vite copies `frontend/public/` into the build as it is. The host serves `robots.txt`, `sitemap.xml` and `og.png` as files; there is no catch-all page rewrite that could hide them.

## Libraries and versions

No new packages.

| Library | Version | Used for |
|---|---|---|
| Svelte | 5.60.2 | `mount()`, `$derived` |
| Vite | 8.4.1 | the `public/` folder |
| Playwright | 1.65.2 | `route.abort`, `setOffline`, `page.clock` |
| Vitest | 5.1.1 | fake timers for the time limits |
| FastAPI | 0.165.0 | the SSE keep-alive ping |
| eventsource-parser | 4.1 | it drops ping comments, so pings are counted as bytes, not events |

## Things that went wrong

- The first timeout test moved the fake clock before the request had started, so the timer was set too late. The test now waits for the request.
- An old Wagon wheel test reloaded the page before the Undo was saved. It failed 13 of 30 runs on `main` too. It now waits for the save.
- A 50-second reply was checked once by hand against the real FastAPI app with a fake model: the pings kept the stream open.

## Interview questions

**Why is a fetch timeout not enough for a streamed reply?** A total limit would cut a long reply that is still arriving. An idle limit restarts on each piece, so it measures silence, not length.

**Why check the content type when the status is 200?** A Wi-Fi sign-in page answers 200 with HTML. The status says "a page was sent", not "the API answered".

**Why not retry by itself?** A chat request costs money and the server cannot see duplicates, because it stores nothing. A retry that the Visitor starts is safe; a silent one is not.
