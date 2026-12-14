# OHB2-FILE-SENDING-P0 — Provider Security Contract Request

**Task ID:** `OHB2-FILE-SENDING-P0-PROVIDER-SECURITY-CONTRACT-REQUEST`

**Status:** `PREPARED — NOT SENT — NOT AN APPROVAL`

**Owner decision:** `PAUSED — WAITING FOR OFFICIAL PROVIDER EVIDENCE`

**Prepared:** 2026-12-11

**Repository baseline:** `agent/manifest-test-env-isolation-verify` at `5c0b15f065b1233b21ad131a16462e7118854428`

---

## 1. Executive summary

OpenHandBot's file-upload design is blocked by two provider-contract gaps:

1. **No enforceable Agent Server origin contract.** OpenHands documents how to discover
   `conversation_url`, but not a stable hostname/origin guarantee that OpenHandBot can validate
   before sending a full-privilege `X-Session-API-Key`.
2. **No scoped upload credential.** The same session key that authorizes upload also authorizes
   command execution and workspace file access.

Official examples and one source-code comment mention `*.prod-runtime.all-hands.dev`, but examples
and implementation comments are not security guarantees. Self-hosted OpenHands Cloud also builds
sandbox hostnames from configurable runtime settings, so the suffix is not universal.

This document prepares a formal clarification request for the official OpenHands Cloud/Agent Server
maintainers. It does **not** approve a hostname allowlist, authorize implementation, or change the
paused owner decision.

---

## 2. Background and current blocker

### 2.1 What is already established by official sources

| Fact | Official source | Classification |
|---|---|---|
| OpenHands Cloud app server base is `https://app.all-hands.dev`. | <https://docs.openhands.dev/cookbook/start-sandbox> | Documented API behavior |
| The Cloud app server has no file-upload route; upload lives on the Agent Server. | <https://docs.openhands.dev/cookbook/upload-skills> | Documented product behavior |
| The Agent Server base URL is the sandbox `exposed_urls` entry named `AGENT_SERVER`. | <https://docs.openhands.dev/cookbook/start-sandbox> | Documented API behavior |
| The Agent Server is reverse-proxied to a public HTTPS URL on port 443. | <https://docs.openhands.dev/cookbook/start-sandbox> | Documented Cloud behavior |
| `conversation_url` is the full agent resource URL `https://<agent-host>/api/conversations/<id>`. | <https://docs.openhands.dev/cookbook/conversation-tags> | Documented API behavior |
| `conversation_url` and `session_api_key` are nullable. | <https://docs.openhands.dev/openapi/openhands-cloud.json> | Documented schema |
| The Agent Server can execute commands and read/write workspace files. | <https://docs.openhands.dev/sdk/arch/agent-server> | Documented security warning |
| Upload is `POST /api/file/upload/{path}`. | <https://docs.openhands.dev/sdk/guides/agent-server/api-reference/files/upload-file> | Documented API |
| Self-hosted OpenHands Cloud uses configurable `RUNTIME_BASE_URL` / `RUNTIME_URL_SEPARATOR` for sandbox hostnames. | `OpenHands/OpenHands-Cloud` `charts/openhands/values.yaml:1446-1455` | Self-hosted implementation detail |

### 2.2 What remains unresolved

- `*.prod-runtime.all-hands.dev` appears in official examples and in the comment at
  `OpenHands/OpenHands` `src/api/runtime-service/agent-server-runtime-service.ts:12-21`.
  It is **not** documented as an exclusive, stable, all-account hostname contract.
- The OpenHands Cloud OpenAPI schema defines `conversation_url` only as a nullable string. It does
  not define a hostname pattern, suffix, redirect policy, or origin-authentication mechanism.
- The Agent Server upload route is a direct POST, but edge proxies and regional ingress behavior
  are not documented.
- There is no documented Cloud-side upload proxy that would avoid sending the session key to a
  dynamically discovered origin.
- There is no documented scoped upload-only credential.

### 2.3 Why this blocks OpenHandBot

OpenHandBot's current spike deliberately keeps `APPROVED_AGENT_HOST_SUFFIXES` empty and fails closed
before sending any credential. The blocker is Gate G1/B2:

- Without a provider-committed origin contract, a malicious or erroneous `conversation_url` could
  send a command-execution-capable session key to an unintended HTTPS destination.
- An operator-configured `.env` suffix is not independent provider evidence and cannot authorize a
  hostname.
- A broad wildcard such as `*.prod-runtime.all-hands.dev` accepts arbitrary subdomains and is not
  acceptable without an explicit provider guarantee of exclusivity and stability.

---

## 3. Exact provider questions

The following questions must be answered in writing by an authorized OpenHands Cloud/Agent Server
maintainer. For every answer, the evidence requirements in section 4 apply.

1. Is `*.prod-runtime.all-hands.dev` the complete and exclusive public Agent Server hostname suffix
   for every OpenHands Cloud account, region, and plan?
2. Is this hostname suffix a stable provider security contract or merely an implementation detail?
3. Can `conversation_url` point to a hostname outside that suffix, including enterprise, dedicated,
   staging, custom-domain, or region-specific deployments?
4. Are all subdomains under the suffix exclusively Agent Server endpoints?
5. Can tenants or other users influence or register subdomains under that suffix?
6. Is HTTPS on port 443 guaranteed for every Cloud Agent Server URL?
7. Is `POST /api/file/upload/{path}` guaranteed not to redirect, including through edge proxies and
   regional ingress?
8. What is the documented redirect policy, if redirects can occur?
9. Is there an official Cloud-side upload endpoint or proxy that avoids sending the session key to a
   dynamically discovered origin?
10. Is a scoped upload-only credential available, instead of the full-privilege
    `X-Session-API-Key`?
11. Is there an official cryptographic or API-level mechanism to authenticate the Agent Server origin
    independently of the returned `conversation_url`?
12. What is the supported procedure when an Agent Server URL is unavailable, null, or changes during
    a conversation?

---

## 4. Required evidence format

Every answer must include all of the following. An answer that omits any item is not sufficient for a
security decision.

| Required item | What is accepted |
|---|---|
| Official documentation URL or provider-owned source reference | A stable `docs.openhands.dev` page, official OpenAPI schema, or a provider-owned repository file with a pinned commit |
| Applicable product/deployment scope | One or more of: OpenHands Cloud SaaS; self-hosted OpenHands Cloud; Enterprise/dedicated; local development |
| Statement classification | `CONTRACTUAL GUARANTEE`, `DOCUMENTED API BEHAVIOR`, or `IMPLEMENTATION DETAIL` |
| Exceptions | Any known exception, including custom domains, dedicated deployments, staging, regional routing, or legacy versions |
| Migration/deprecation policy | Whether the suffix, redirect behavior, endpoint, or credential can change, and how clients are notified |
| Account/region/plan coverage | Explicit confirmation that the answer applies to all Cloud accounts, regions, and plans, or a precise list of exclusions |

### 4.1 Required scope distinctions

Answers must be separated for:

1. **OpenHands Cloud SaaS** — the hosted service at `app.all-hands.dev`.
2. **Self-hosted OpenHands Cloud** — operator-deployed installations with configurable hostnames.
3. **Enterprise/dedicated deployments** — isolated or customer-specific deployments.
4. **Local development environments** — local or Docker-based Agent Servers.

A statement that is true only for one scope must not be generalized to another.

### 4.2 Evidence that is not sufficient

The following are not accepted as security guarantees:

- examples in documentation;
- observed production hostnames;
- informal source-code comments without a documented contract;
- community posts, tutorials, or third-party reports;
- undocumented behavior inferred from a single account;
- `.env` or operator-supplied suffixes;
- broad wildcard assumptions.

---

## 5. Security rationale

### 5.1 The credential is high impact

The Agent Server uses `X-Session-API-Key` for `/api/*` operations and can execute commands and
read/write workspace files. Sending this key to an unintended host is equivalent to exposing a
command-execution-capable credential.

### 5.2 Discovery is not authentication

`GET /api/v1/app-conversations?ids=...` and sandbox `exposed_urls` are discovery mechanisms. They do
not independently authenticate the returned origin. A client must still validate the destination
against a provider-approved trust boundary before transmitting credentials or file contents.

### 5.3 Wildcards are not a safe substitute

A suffix rule accepts every subdomain under that suffix. Without an explicit guarantee that all such
subdomains are exclusive Agent Server endpoints, controlled by the provider, and stable across
accounts, a wildcard broadens the credential-exposure surface rather than closing it.

### 5.4 Redirects must fail closed

If a redirect can occur while `X-Session-API-Key` is attached, the credential could be forwarded to a
different origin. Until the provider documents a safe redirect policy, clients must disable redirects
and reject every 3xx response.

### 5.5 The existing fail-closed behavior is correct

The current spike must continue to:

- require HTTPS and port 443 or no explicit port;
- reject userinfo, query, fragment, encoded/ambiguous paths, and non-exact conversation paths;
- bind `conversation_url` and `session_api_key` to the same response and conversation ID;
- reject missing or null access data;
- disable redirects and environment proxies;
- send only `X-Session-API-Key`, never the Cloud `Authorization` header;
- refuse to send anything when no approved hostname allowlist exists.

---

## 6. Copy-ready inquiry message

```text
Subject: Security contract clarification: OpenHands Cloud Agent Server origin and file-upload trust boundary

Hello OpenHands Cloud / Agent Server maintainers,

We maintain OpenHandBot, a Telegram bot that uses OpenHands Cloud conversations. We are evaluating a
file-upload feature that would send a file to the conversation's Agent Server using
X-Session-API-Key. We have paused implementation because we cannot establish an enforceable origin
trust boundary from public documentation.

We are not asking for an implementation review or credentials. We are asking for written,
provider-owned evidence that lets us validate the destination before sending a command-execution-
capable session key. Please answer the questions below for each applicable scope: OpenHands Cloud
SaaS, self-hosted OpenHands Cloud, Enterprise/dedicated deployments, and local development.

1. Is "*.prod-runtime.all-hands.dev" the complete and exclusive public Agent Server hostname suffix
   for every OpenHands Cloud account, region, and plan?
2. Is this hostname suffix a stable provider security contract or merely an implementation detail?
3. Can "conversation_url" point to a hostname outside that suffix, including enterprise, dedicated,
   staging, custom-domain, or region-specific deployments?
4. Are all subdomains under the suffix exclusively Agent Server endpoints?
5. Can tenants or other users influence or register subdomains under that suffix?
6. Is HTTPS on port 443 guaranteed for every Cloud Agent Server URL?
7. Is "POST /api/file/upload/{path}" guaranteed not to redirect, including through edge proxies and
   regional ingress?
8. What is the documented redirect policy, if redirects can occur?
9. Is there an official Cloud-side upload endpoint or proxy that avoids sending the session key to a
   dynamically discovered origin?
10. Is a scoped upload-only credential available, instead of the full-privilege
    "X-Session-API-Key"?
11. Is there an official cryptographic or API-level mechanism to authenticate the Agent Server origin
    independently of the returned "conversation_url"?
12. What is the supported procedure when an Agent Server URL is unavailable, null, or changes during
    a conversation?

For each answer, please provide:

- an official documentation URL or provider-owned source reference (with a pinned commit if source
  code is the evidence);
- the applicable product/deployment scope;
- whether the statement is a contractual guarantee, documented API behavior, or implementation
  detail;
- any exceptions;
- the migration/deprecation policy;
- explicit confirmation whether the answer applies to all Cloud accounts, regions, and plans.

Examples, observed hostnames, informal comments, and undocumented behavior are not sufficient for a
security decision. If a stable origin contract does not exist, please state that explicitly so we can
keep the feature disabled rather than ship a weak hostname check.

Thank you.
```

---

## 7. Response evaluation checklist

Do not approve a hostname allowlist until every applicable item is checked and independently
reviewed.

- [ ] The answer identifies an official, stable documentation URL or provider-owned source reference.
- [ ] The answer states whether it is a contractual guarantee, documented API behavior, or
      implementation detail.
- [ ] The answer explicitly covers OpenHands Cloud SaaS.
- [ ] The answer separately covers self-hosted OpenHands Cloud.
- [ ] The answer separately covers Enterprise/dedicated deployments.
- [ ] The answer separately covers local development.
- [ ] The answer states whether `*.prod-runtime.all-hands.dev` is complete and exclusive.
- [ ] The answer confirms whether the suffix is stable and whether it can change.
- [ ] The answer lists any hostnames outside the suffix, including custom domains and staging.
- [ ] The answer confirms whether every subdomain under the suffix is an Agent Server.
- [ ] The answer states whether tenants can influence or register subdomains.
- [ ] The answer confirms HTTPS/443 for every Cloud Agent Server URL.
- [ ] The answer defines redirect behavior for upload through edge proxies and regional ingress.
- [ ] The answer identifies any official Cloud-side upload proxy.
- [ ] The answer identifies whether a scoped upload-only credential exists.
- [ ] The answer identifies any independent origin-authentication mechanism.
- [ ] The answer defines behavior for null, unavailable, or changing Agent Server URLs.
- [ ] The answer includes exceptions and a migration/deprecation policy.
- [ ] The answer explicitly confirms coverage across all Cloud accounts, regions, and plans, or lists
      exclusions.
- [ ] A separate owner decision and independent security review approve any implementation.

Any unchecked item keeps the design blocked. A provider answer is evidence, not implementation
approval.

---

## 8. Current decision and implementation boundary

**No hostname allowlist is approved yet.**

In particular:

- `*.prod-runtime.all-hands.dev` is **not** approved or trusted.
- `APPROVED_AGENT_HOST_SUFFIXES` must remain empty.
- No `.env` value may authorize an Agent Server host.
- No upload may be activated.
- No production code, schema, outbox, worker, handler, Mini App, or test change is authorized by this
  document.
- The owner decision remains: `PAUSED — WAITING FOR OFFICIAL PROVIDER EVIDENCE`.

This document is preparation for a provider inquiry only. It is not provider approval and not
authorization to implement file upload.

---

## 9. Baseline and validation record

| Item | Value |
|---|---|
| Repository | `TM-AEM/OpenHandBot` |
| Workspace | `/workspace/project/OpenHandBot` |
| Branch | `agent/manifest-test-env-isolation-verify` |
| HEAD | `5c0b15f065b1233b21ad131a16462e7118854428` |
| `main` | `6f91fc1df1ae0ee111d297e843082adc07f5e287` |
| `origin/main` | `6f91fc1df1ae0ee111d297e843082adc07f5e287` |
| Working tree before report | Clean |
| Existing exact-purpose report | None found |
| Related but unrelated report | `docs/reviews/OHB2-R7-PROVIDER-COST-AND-DATA-EGRESS-REPORT-20261125.md` (cost/data egress, not this purpose) |

Validation for this documentation-only change:

```text
git diff --check
report contains all 12 questions
APPROVED_AGENT_HOST_SUFFIXES remains empty
owner decision remains paused
no prohibited implementation files changed
```
