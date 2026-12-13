# OHB2-FILE-SENDING-P0 — Termux Phase 0 Upload Spike

**Status:** `PHASE_0_PENDING` — the hardened script and local tests exist, but **Phase 0 has NOT
been executed against a real OpenHands conversation**. No upload has been performed.

This is the only authorized real call before implementation. It runs on the owner's Android Termux
device, against one test conversation, with a harmless text file. It does not touch production
data, does not enable remote delivery, and does not retry ambiguous uploads.

## Files

| File | Purpose |
|---|---|
| `tools/termux_file_upload_spike.sh` | Safe launcher; never sources `.env`. |
| `tools/termux_file_upload_spike.py` | Non-executing `.env` parser, URL validation, and the single HTTP upload. |
| `tests/test_termux_file_upload_spike.py` | Deterministic local tests; no production network. |

Both script files must stay next to each other.

## Required configuration

Put these in the existing `.env` at the repository root. Never commit `.env` or paste its values
into chat, logs, reports, or this document.

| Variable | Required | Meaning |
|---|---|---|
| `OPENHANDS_API_KEY` | Yes | Cloud API key; used only in the `Authorization` header to the allowlisted Cloud host. |
| `OPENHANDS_BASE_URL` | No | Cloud base URL; default and only accepted value is `https://app.all-hands.dev`. |
| `OPENHANDS_AGENT_HOST_SUFFIXES` | Yes | Comma-separated trusted Agent Server suffixes, each starting with a dot, for example `.prod-runtime.all-hands.dev`. |
| `SPIKE_CONVERSATION_ID` | Yes | The ID of a **test** conversation owned by the owner. |

Do not add a session key to `.env`; the script obtains it from the Cloud API in memory at runtime.

## Safe `.env` format

The parser reads the file as data. It **never executes** it and never invokes a shell.

Supported syntax:

```dotenv
# comments are allowed
OPENHANDS_API_KEY="test-key-123"
OPENHANDS_AGENT_HOST_SUFFIXES=.prod-runtime.all-hands.dev
SPIKE_CONVERSATION_ID=conv-123
OPENHANDS_BASE_URL=https://app.all-hands.dev
```

Rules:

- One `KEY=VALUE` assignment per line; blank lines and lines starting with `#` are ignored.
- Optional matching single or double quotes around a value are accepted; embedded quotes and
  escapes are rejected.
- No `export`, no `source`, no leading command names, no duplicate supported keys.
- Supported values cannot contain `$`, backticks, `;`, `&`, `|`, `<`, `>`, parentheses, braces,
  brackets, wildcards, `#`, quotes, backslashes, or whitespace.
- Unknown syntactically valid keys are ignored, but executable shell syntax in any line is rejected.
- Missing or invalid required values cause a fixed `SPIKE_FAIL` message; values are not printed.

## Trusted-host validation

### Cloud destination

- The Cloud allowlist is **hard-coded** to `app.all-hands.dev`; `.env` cannot add, widen, or replace
  it.
- `OPENHANDS_BASE_URL` must be HTTPS, port 443 or no explicit port, with no userinfo, query,
  fragment, or path. A value such as `https://app.all-hands.dev.evil` is rejected.
- The bearer token is sent only after this validation succeeds.

### Conversation URL

The returned `conversation_url` is validated independently:

- HTTPS only; no userinfo, query, fragment, or non-443 port.
- Hostname must be a valid DNS name, must not be an IP literal, and must match one of the
  configured Agent Server suffixes at a domain boundary.
- The path must be exactly `/api/conversations/<SPIKE_CONVERSATION_ID>` with exact segments.
- Encoded slashes, percent-encoded paths, backslashes, `.`/`..` confusion, extra segments, and
  mismatched conversation IDs are rejected.
- The Agent Server base is derived with a URL parser, not string slicing.

### Agent Server suffixes

- Comma-separated; each suffix must start with `.` and have at least three DNS labels.
- Wildcards, IP literals, malformed labels, empty entries, and overly broad suffixes such as
  `.com` or `.all-hands.dev` are rejected.
- Matching uses the full suffix at a dot boundary; `trusted.example.attacker.test` does not match
  `.trusted.example`.

## What the script does

1. Parses `.env` without executing it.
2. Validates `OPENHANDS_BASE_URL` against the hard-coded Cloud allowlist.
3. Calls `GET /api/v1/app-conversations?ids=<test-id>` with the Cloud bearer token.
4. Validates the JSON response and extracts `conversation_url` and `session_api_key` in memory.
5. Validates the conversation URL and derives the Agent Server base.
6. Uploads one generated text file with multipart field `file` to
   `/workspace/uploads/spike/test.txt`, using only `X-Session-API-Key` for Agent Server.
7. Disables redirects, validates a 2xx status and `file_size`, and prints only sanitized results.
8. Performs **one** upload attempt; it does not retry.

It does not write the session key to a temporary file, does not log headers or bodies, and does
not forward the Cloud `Authorization` header to Agent Server.

## What it deliberately does not do

- It does not implement `agent_files.py`, attachment batches, outbox integration, database
  migrations, Telegram handlers, captions, albums, or remote delivery.
- It does not enable `ATTACHMENT_REMOTE_DELIVERY_ENABLED`.
- It does not contact any host other than the validated Cloud and Agent Server destinations.
- It does not prove that a real upload is compatible with the deployed Agent Server.

## Install on Termux

```bash
pkg update
pkg install -y python
```

`bash` is already available in Termux. `curl` is not required.

## Run

From the repository root:

```bash
chmod +x tools/termux_file_upload_spike.sh
bash tools/termux_file_upload_spike.sh
```

To use a different env file:

```bash
ENV_FILE=/path/to/.env bash tools/termux_file_upload_spike.sh
```

## Local tests

```bash
python3 -m unittest -v tests/test_termux_file_upload_spike.py
```

These tests are deterministic and do not contact production. They cover valid configuration,
command substitution, malformed values, untrusted Cloud URLs, HTTP, ports, userinfo, IP literals,
suffix/path confusion, encoded paths, secret redaction, redirects, invalid JSON, and `file_size`.
Observed on 2026-12-13: **17 tests passed** (`Ran 17 tests ... OK`); the only socket used was a
loopback redirect test.

**A successful local test does not prove real Agent Server upload compatibility.** Only the owner's
Phase 0 run and agent read can establish that.

## Expected successful output

The exact byte count depends on the generated test file. A successful run looks like:

```text
upload_http_status=200
response_validation=file_size matches (NN bytes)
agent_server_hostname=<actual-agent-host>
SPIKE_OK: one upload accepted; now ask the agent to read /workspace/uploads/spike/test.txt
```

`<actual-agent-host>` must end with one of the suffixes configured in
`OPENHANDS_AGENT_HOST_SUFFIXES`. The script never prints the API key, session key, or full API
response.

## What to verify after the script

1. **Hostname and suffix:** record the actual `agent_server_hostname` and confirm it matches the
   configured trusted suffix.
2. **Write and agent read:** ask the test conversation's agent to read
   `/workspace/uploads/spike/test.txt` and report its content. The file contains a timestamp.
3. **Persistence:** pause and resume the conversation, then ask the agent to read the same path
   again. The content must still be present.

Do not proceed to implementation until all three checks are confirmed and reported with sanitized
evidence.

## Safe failure diagnostics

The script prints only fixed failure categories, for example:

```text
SPIKE_FAIL: missing or unreadable .env file (set ENV_FILE to its path)
SPIKE_FAIL: OPENHANDS_AGENT_HOST_SUFFIXES is not set in .env
SPIKE_FAIL: OPENHANDS_BASE_URL is not an allowlisted OpenHands Cloud host
SPIKE_FAIL: Cloud API returned HTTP 401
SPIKE_FAIL: Agent Server URL validation failed
SPIKE_FAIL: upload returned HTTP 403
SPIKE_FAIL: response validation failed (file_size mismatch)
```

It does not print the API key, the session key, authorization headers, or raw response bodies.

## Security notes

- Cloud `Authorization` is never forwarded to Agent Server.
- Agent Server receives only `X-Session-API-Key`.
- Redirects and environment proxies are disabled.
- No temporary files contain credentials.
- The upload target is exactly `/workspace/uploads/spike/test.txt`.
- No automatic retry after an ambiguous upload result.
- A local test pass is not a production acceptance or upload-compatibility proof.
