# OHB2-FILE-SENDING-P0 — Termux Phase 0 Upload Spike

**Status:** `BLOCKED` — the Agent Server trust boundary is not established from
authoritative project or provider evidence. **Phase 0 has NOT been executed**, no upload has been
performed, and the spike now fails closed before any credential is sent.

This document describes the reviewed local version. It is not authorization to run a real upload.

## Reviewed version

The reviewed implementation is the local working tree based on GitHub `main`
`e6fe46d2e72a20894e3ad678ae39048875209396` with the security-review changes in these four files.
The previous 17-test implementation is that `main` version; this review adds the fail-closed trust
boundary and additional tests. The current local changes are intentionally **not committed** under
this task's rules.

## Authoritative trust-boundary evidence

The repository does **not** contain a provider-committed, stable Agent Server hostname allowlist:

- `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md:146-152` marks the Cloud
  `conversation_url` host pattern **UNVERIFIED**; it is infrastructure-dependent and no production
  call was made to learn it.
- `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md:280-286` makes **Gate G1** a
  blocker and says an operator-configured `.env` allowlist is not verifiable from the repo.
- `docs/proposals/OHB2-AGENT-SERVER-FILE-UPLOAD-ARCHITECTURE.md:653-656` records **B2 — no trusted
  origin for `conversation_url`**; the allowlist is not documented and cannot be derived from the
  repo or public docs.
- `openhandbot-file-sending-spec.md:63` calls `*.prod-runtime.all-hands.dev` an **example**, not a
  provider-committed allowlist. `openhandbot-file-sending-spec.md:74` only shows a config example.
- `docs/decisions/OHB2-P0-OWNER-DECISIONS-REGISTER.md:2592` records the earlier owner decision to
  use a config allowlist (`D-14-R1`), but that is not independent evidence of the actual provider
  hostname contract.

Therefore `APPROVED_AGENT_HOST_SUFFIXES` is intentionally **empty**. A value supplied through
`.env` cannot add an approved suffix, cannot authorize a hostname, and cannot bypass the boundary.
Do not invent or guess a suffix.

## Trust boundary behavior

### Cloud destination

- The Cloud allowlist is hard-coded to `app.all-hands.dev`.
- `OPENHANDS_BASE_URL` must be HTTPS, port 443 or no explicit port, with no userinfo, query,
  fragment, or path.
- The bearer token is sent only after this validation succeeds. `fetch_agent_access()` also
  revalidates the base itself before constructing the request.

### Agent Server destination

- `parse_suffixes()` validates syntax, then requires every suffix to be in the fixed
  `APPROVED_AGENT_HOST_SUFFIXES` allowlist.
- `validate_conversation_url()` independently requires the fixed allowlist and domain-boundary
  matching, then validates:
  - HTTPS only; no userinfo, query, fragment, or non-443 port.
  - Valid DNS hostname, not an IP literal, no malformed labels.
  - Exact path `/api/conversations/<SPIKE_CONVERSATION_ID>`.
  - No encoded separators, percent-encoded paths, backslashes, traversal, control characters, or
    extra segments.
- `upload_file()` rechecks the approved boundary before sending `X-Session-API-Key`; it never sends
  the Cloud `Authorization` header.
- Because the production allowlist is empty, all Agent Server destinations fail closed with:
  `SPIKE_FAIL: Agent Server trust boundary is not established (Gate G1/B2); Phase 0 is blocked`.

## Required `.env` values

| Variable | Required | Current status |
|---|---|---|
| `OPENHANDS_API_KEY` | Yes | Parsed as data; never printed. |
| `OPENHANDS_AGENT_HOST_SUFFIXES` | Yes | Syntax-checked but **cannot authorize**; rejected until a fixed allowlist is approved. |
| `SPIKE_CONVERSATION_ID` | Yes | Used for the Cloud request and exact URL path check. |
| `OPENHANDS_BASE_URL` | No | Default and only accepted host is `https://app.all-hands.dev`. |

Do not add a session key to `.env`; the script obtains it from Cloud at runtime and keeps it in
memory.

## Safe `.env` format

The parser reads the file as data. It **never executes** it and never invokes a shell.

```dotenv
# comments are allowed
OPENHANDS_API_KEY="test-key-123"
OPENHANDS_AGENT_HOST_SUFFIXES=.example.invalid
SPIKE_CONVERSATION_ID=conv-123
OPENHANDS_BASE_URL=https://app.all-hands.dev
```

Rules:

- One `KEY=VALUE` assignment per line; blank lines and lines starting with `#` are ignored.
- Optional matching single or double quotes are accepted; embedded quotes and escapes are rejected.
- No `export`, `source`, duplicate supported keys, or leading command names.
- Supported values reject `$`, backticks, `;`, `&`, `|`, `<`, `>`, parentheses, braces, brackets,
  wildcards, `#`, quotes, backslashes, whitespace, and control characters.
- Unknown syntactically valid keys are ignored, but executable syntax and control characters in any
  line are rejected.
- Missing or invalid required values produce fixed `SPIKE_FAIL` messages without values.

## What the script does

1. Parses `.env` without executing it.
2. Validates `OPENHANDS_BASE_URL` against the hard-coded Cloud allowlist.
3. Fails closed on the Agent Server trust boundary before sending any credential.
4. If a future fixed allowlist is approved, it would:
   - call `GET /api/v1/app-conversations?ids=<test-id>` with the Cloud bearer token;
   - require the response item `id` to match the requested conversation ID;
   - validate `conversation_url` and derive the Agent Server base with a URL parser;
   - upload one generated text file with multipart field `file` to
     `/workspace/uploads/spike/test.txt`, using only `X-Session-API-Key`;
   - disable redirects and environment proxies, validate a 2xx status and `file_size`, and print
     only sanitized results;
   - make exactly one upload attempt with no automatic retry.

## What it deliberately does not do

- It does not implement `agent_files.py`, attachment batches, outbox integration, database
  migrations, Telegram handlers, captions, albums, or remote delivery.
- It does not enable `ATTACHMENT_REMOTE_DELIVERY_ENABLED`.
- It does not treat an `.env` suffix as trusted.
- It does not contact a real Agent Server while the trust boundary is blocked.
- It does not prove real Agent Server upload compatibility.

## Install on Termux

```bash
pkg update
pkg install -y python
```

`bash` is already available in Termux. `curl` is not required.

## Run (expected to fail closed)

From the repository root:

```bash
chmod +x tools/termux_file_upload_spike.sh
bash tools/termux_file_upload_spike.sh
```

The expected result while the trust boundary is blocked:

```text
SPIKE_FAIL: Agent Server trust boundary is not established (Gate G1/B2); Phase 0 is blocked
```

Do not remove or weaken this check to make the spike run.

## Local tests

```bash
python3 -m unittest -v tests/test_termux_file_upload_spike.py
```

The tests are deterministic and do not contact production. They cover valid parsing, command
substitution, malformed values, control characters, untrusted Cloud URLs, HTTP, ports, userinfo,
IP literals, suffix/path confusion, encoded paths, secret redaction, redirects, invalid JSON,
`file_size`, Cloud response ID binding, unapproved endpoints, and keyboard interruption.

Tests that exercise the URL/upload mechanics use the reserved test-only suffix
`.test.invalid.test` behind an explicit mock. That suffix is **not** in the production allowlist and
is not evidence of provider support.

Observed result for this review: **24 tests passed** (`Ran 24 tests ... OK`). The only socket used
was a loopback redirect test.

**A successful local test does not prove real Agent Server upload compatibility.** Phase 0 remains
blocked until the authoritative allowlist is supplied.

## What to verify after a future authorization

Only after the owner supplies authoritative, provider-committed Agent Server origins and this code
is updated in a separately approved change:

1. **Hostname and suffix:** record the actual `agent_server_hostname` and confirm it matches the
   approved fixed allowlist.
2. **Write and agent read:** ask the test conversation's agent to read
   `/workspace/uploads/spike/test.txt` and report its content.
3. **Persistence:** pause and resume the conversation, then ask the agent to read the same path
   again. The content must still be present.

## Security notes

- Cloud `Authorization` is never forwarded to Agent Server.
- Agent Server receives only `X-Session-API-Key`.
- Redirects and environment proxies are disabled.
- No temporary files contain credentials.
- Response bodies are bounded; oversized, partial, invalid JSON, and unexpected status responses
  fail closed.
- No automatic retry after an ambiguous upload result; an interruption reports the outcome as
  unknown.
- A local test pass is not production acceptance or upload-compatibility proof.
