# OHB2-FILE-SENDING-P0 — Termux Phase 0 Upload Spike

**Status:** `PHASE_0_PENDING` — the script exists, but no real upload has been run or verified.

This spike is the only authorized real call before implementation. It runs on the owner's Android
Termux device, against one test conversation, with a harmless text file. It does **not** touch
production data, does not enable remote delivery, and does not retry ambiguous uploads.

## Required `.env` variables

Put these in the existing `.env` at the repository root. Never commit `.env` or paste its values
into chat, logs, reports, or this document.

| Variable | Required | Meaning |
|---|---|---|
| `OPENHANDS_API_KEY` | Yes | Cloud API key; used only in the `Authorization` header to Cloud V1. |
| `OPENHANDS_BASE_URL` | No | Cloud base URL; default `https://app.all-hands.dev`. |
| `OPENHANDS_AGENT_HOST_SUFFIXES` | Yes | Comma-separated trusted Agent Server suffixes, each starting with a dot, for example `.prod-runtime.all-hands.dev`. |
| `SPIKE_CONVERSATION_ID` | Yes | The ID of a **test** conversation owned by the owner. |

Do not add a session key to `.env`; the script obtains it from the Cloud API at runtime.

## Install on Termux

```bash
pkg update
pkg install -y curl python
```

`bash` is already available in Termux.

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

The script performs exactly **one** upload attempt. It does not retry.

## Expected successful output

The exact byte count depends on the generated test file. A successful run looks like:

```text
upload_http_status=200
response_validation=file_size matches (NN bytes)
agent_server_hostname=<actual-agent-host>
SPIKE_OK: one upload accepted; now ask the agent to read /workspace/uploads/spike/test.txt
```

`<actual-agent-host>` must end with one of the suffixes configured in
`OPENHANDS_AGENT_HOST_SUFFIXES`. The script never prints the session key or the full API response.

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
SPIKE_FAIL: missing .env file (set ENV_FILE to its path)
SPIKE_FAIL: OPENHANDS_AGENT_HOST_SUFFIXES is not set in .env
SPIKE_FAIL: Cloud API returned HTTP 401
SPIKE_FAIL: Agent Server URL validation failed
SPIKE_FAIL: upload returned HTTP 403
SPIKE_FAIL: response validation failed (file_size mismatch)
```

It does not print the API key, the session key, the full Cloud response, or the full upload response.
If the script fails, stop and report the sanitized line plus the actual hostname only when it was
already validated.

## Security notes

- Cloud `Authorization` is never forwarded to Agent Server.
- Agent Server receives only `X-Session-API-Key`.
- Redirects are disabled for both requests.
- The Cloud response is written to a private temporary file and removed on exit.
- The upload target is exactly `/workspace/uploads/spike/test.txt`.
- No automatic retry after an ambiguous upload result.
