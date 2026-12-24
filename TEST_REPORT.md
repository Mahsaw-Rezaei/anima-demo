# V7 regression report

- 36 Python unit and loopback HTTP tests passed with synthetic data and offline or mocked model responses.
- Browser state/render helper checks in Node, JavaScript syntax check and Python compilation passed.
- Verified finish, refresh/state reload, re-login, new chat, repeated chats, original deadline, archived transcript and name, stale-version rejection, and safety/expiry restrictions.
- Login hero font changed from 23–34px to 17–24px. Actual browser screenshot/visual and interactive testing could not run because Chromium is unavailable in the execution environment.
- Live Puter/Gemini was not tested. Existing model and datasets are unchanged. This is a local demonstration, not clinically validated.

## v8
Nine agent tests and frontend helper tests passed. Full HTTP/backend tests blocked by missing Flask in build environment; live Gemini and visual browser testing not performed.
