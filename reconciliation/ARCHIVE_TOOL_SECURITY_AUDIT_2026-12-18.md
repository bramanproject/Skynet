# Archived autonomy candidate — security audit notes

Date: 2026-12-18
Audited source: `reconciliation/previous-0.3.0/autonomy/`
Scope: `tools.py`, `llm.py`, `worker.py`, `api.py`
Disposition: historical source is preserved; findings below are blockers before reuse. The current minimal runtime does not yet call these archived tools.

## Critical — model-authored Python execution
File: `autonomy/tools.py`, tool `run_tests`.

The tool runs `python -m unittest discover` with its current workspace as the discovery root. The same agent has `write_file` permission for `.py` files in that workspace. Therefore model-authored files can be discovered/imported/executed by the test runner. This is arbitrary Python execution, not a harmless test command. Removing shell access does not remove this execution path.

Required mitigation:
- Disable `run_tests` in any live tool runner until an isolated execution boundary exists.
- Never let the agent write to the trusted test directory.
- If tests are later enabled, run them in an ephemeral sandbox/container with no secrets, no network, non-root identity, read-only trusted tests, bounded CPU/memory/processes/time, and a disposable workspace.
- Test that attempted writes to trusted tests and secret paths are denied.

## High — SSRF through redirect and DNS rebinding
File: `autonomy/tools.py`, tool `fetch_url`.

The code checks HTTPS, an exact host allowlist, and DNS answers for public IPs, but then calls `urllib.request.urlopen`. The default opener follows redirects automatically, so an allowed host can redirect to a disallowed or private destination. DNS is also resolved once for validation and again by the HTTP client for connection, leaving a DNS-rebinding/TOCTOU gap.

Required mitigation:
- Resolve the hostname, reject the entire answer set if any address is non-public, and connect to a validated IP directly while preserving TLS SNI and certificate hostname verification.
- Disable implicit redirects; manually process a small redirect budget and repeat allowlist + DNS/IP validation on every hop.
- HTTPS only, standard port only, no URL credentials, bounded timeout, bounded streamed body, and bounded/validated Content-Length.

A reusable primitive was added in `skynet_runtime/safe_fetch.py`; it pins the connection to the validated IP, verifies TLS against the original hostname, and revalidates each redirect. It is not yet wired into the archived ToolRunner or current runtime.

## High — external provider URL fetch
File: `autonomy/tools.py`, tool `web_fetch`.

The URL is sent to a third-party DeepSeek fetch endpoint. The local runtime cannot enforce how that provider resolves or follows the URL. Do not treat this as equivalent to the local hardened fetch. Keep disabled or restrict to a provider's documented safe-fetch behavior and approved public domains; never send private/internal URLs.

## High — API request body is unbounded
File: `autonomy/api.py`, `do_POST`.

The handler converts Content-Length to int and reads that many bytes without an upper bound. This permits oversized-body memory exhaustion. Missing, malformed, negative, or excessive Content-Length is not handled safely.

Required mitigation:
- Require a valid Content-Length within a small configured maximum (e.g. 16 KiB).
- Reject transfer-encoding/chunked bodies unless explicitly supported with a bounded streaming parser.
- Read no more than the declared capped length; validate JSON object shape and field lengths before queue insertion.

## High — unbounded model and search responses
Files: `autonomy/llm.py` and `autonomy/tools.py`.

Model responses and DeepSeek search/fetch responses are read without an application-level byte cap. Add bounded reads and validate response shape before parsing. Use provider-side request limits and local timeouts.

## Medium — filesystem race hardening
File: `autonomy/tools.py`, `safe_path` / `write_file`.

Resolved-path containment rejects ordinary traversal and many symlink escapes. However, validation and later file operation are separate, leaving a potential symlink/TOCTOU race if an attacker can mutate workspace entries concurrently. Use directory file descriptors and no-follow/openat-style operations or isolate the workspace so no untrusted concurrent writer can race the tool.

## Medium — spend guard is not atomic
Files: `autonomy/llm.py` and `autonomy/tools.py`.

The archive checks accumulated spend plus a local estimate before requests, but does not reserve budget atomically. Concurrent calls can exceed the local cap. Provider-side billing can also differ from estimates. The current branch's guarded model client addresses atomic local reservations for the current runtime, but not the archived router.

## Decision
Do not merge or deploy the archived autonomy runtime as-is. Preserve it as a reference. Port only reviewed capabilities into the current runtime, using the safe fetch primitive and a disabled-by-default test execution tool until a real sandbox is available.
