# HTTPS preview API

The Remote Control workspace starts disabled. Start it with a loopback or private LAN address, a TLS certificate trusted by the client, and a private key. Generate a pairing code for the intended role.

| Endpoint | Request | Result |
| --- | --- | --- |
| `POST /api/pair` | JSON `{"code":"…"}` | Expiring token and allowed actions. Pairing codes are single-use and expire after two minutes. |
| `GET /api/status` | `Authorization: Bearer TOKEN` | Preview blackout, a bounded fixture list, total fixture count and allowed actions. |
| `POST /api/action` | Authorization header and JSON `{"action":"cue","args":{"bank":1,"slot":0}}` | HTTP 202 when queued; HTTP 401/403 for invalid sessions/permissions, 400 for invalid values, 503 when the queue is full. |

Actions are `cue` (bank 1–9999, zero-based slot 0–9), `master` (value 0–100), `intensity` (fixture name and value 0–255), and `blackout` (empty args). A Viewer reads status only. An Operator can invoke the first three actions; only Operator + blackout can invoke blackout. No role can restore blackout or arm hardware. Revoke sessions or stop the remote to invalidate credentials. Tokens expire after one hour.

## Optional WebSocket

For source installations, install `websockets>=15,<18`. Start HTTPS preview, then opt in to **Start WebSocket** on a separate port. Connect to `wss://127.0.0.1:8444/api/preview` with the same bearer token in the upgrade request. The TLS certificate must be trusted for loopback. The server accepts local programmatic clients and rejects browser Origin headers.

- Send `{"type":"status"}` for a status response, or `{"type":"action","action":"cue","args":{"bank":1,"slot":0}}` to queue a command. Replies contain a numeric `status` and a result or error.
- The existing roles and command validation apply to every message. Revocation takes effect on the next request for an open socket. The server closes idle connections after 30 seconds, accepts at most eight active sessions, and limits incoming messages to 2 KiB.
- Stopping HTTPS also stops the WebSocket. The adapter is opt-in and local. Default installers do not bundle the optional WebSocket dependency.

Use `python verify_preview_websocket.py` with `websockets` and `cryptography` installed for a trusted-certificate loopback test. The OBS WebSocket client is an existing, separate vendor adapter.
