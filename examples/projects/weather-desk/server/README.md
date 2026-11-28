# Computer-side recipe

Not used by the phone. If you run a small server for this desk, it would:

1. Call the weather service with your key every ten minutes.
2. Serve `/v1/now` with `{"temp": 12.5, "summary": "Light cloud"}`.
3. Accept `POST /v1/refresh` and fetch at once.

The key stays on that computer. It is never part of this project.
