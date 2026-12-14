# Bad-network cases

Pass mark: the Visitor always sees a clear state, keeps what they typed, and can retry. No blank screen, no endless spinner, no double action.

Run in slice net-01. "Browser" tests are in `frontend/e2e/network.spec.ts`. No test calls the model provider.

| # | Case | Result before net-01 | Fix | Test |
|---|---|---|---|---|
| 1 | Wi-Fi changes to mobile data during a request | Partly failed. No connection and a cut reply both showed Retry. After a reload, a Message with no reply had no Retry. | A Chat whose last Message has no reply shows "This Message has no reply yet." with Retry. A connection that stalls with no error is covered by case 4. | Browser: "case 1" (3 tests) |
| 2 | 3G speed | Failed. The page was blank until the script arrived, and stayed blank if it never did. | `index.html` now holds a still copy of the page (title, text, Message box outline). After 10 seconds it offers Reload, with CSS only, so the Content-Security-Policy does not change. | Browser: "case 2" (2 tests) |
| 3 | Hotel Wi-Fi returns its sign-in page with 200 | Failed. Only the status was checked, so the page said the connection dropped. | The client checks for `text/event-stream` and says that the network may need a sign-in. | Browser: "case 3"; `chat-stream.test.ts` |
| 4 | API takes 30 seconds | Partly failed. "Thinking" and Stop worked, but there was no time limit. | The reply ends with Retry after 45 seconds with no bytes, or 2 minutes with no event. An upload with images gets extra time. | Browser: "case 4" (2 tests); `chat-stream.test.ts` (4 tests) |
| 5 | Model provider is down | Passed. | None. | Browser: "case 5"; `backend/tests/test_openrouter.py` (network failures) |
| 6 | Same request sent twice | Passed for clicks. Two Retry calls in the same instant would send two requests (a click cannot do that). | Retry marks the reply busy at once. | Browser: "case 6"; `chat-session.test.ts` |
| 7 | Login expires mid-session | Does not apply: there is no sign-in. | | |
| 8 | Image never loads | Does not apply: the page loads no image over the network. Attached images are `data:` URLs from the Visitor's own browser, with alt text, and replies cannot show images. | | `markdown.test.ts` covers the image ban |
| 9 | Server error | Passed: HTTP 500, 502 and 504 show a message with Retry. | None. No error boundary was added: an error response never reaches the drawing code. | Browser: "case 9" (3 tests) |
| 10 | Link opens a deleted item | Failed in one form. There are no links to a Chat, but a second tab can still list a deleted one. Opening it showed an empty Chat with no word. | The page says "That Chat was deleted.", refreshes the list and shows a new Chat. | Browser: "case 10"; `chat-session.test.ts` |
| 11 | No signal right after paying | Does not apply: there are no payments. | | |

Retry rule: the app never retries by itself. The Visitor presses Retry.

## Known limits

- The time limit for an upload assumes at least 20 KB per second.
- The server stores no Chats ([ADR 0001](../adr/0001-chats-live-only-in-the-browser.md)), so a reply that was lost and then retried costs a second model call.
- Not on this list: if a Chat is deleted in another tab while it is open here, a Message sent in it is still not kept.
