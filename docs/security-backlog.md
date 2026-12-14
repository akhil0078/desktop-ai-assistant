# Security backlog through Step 13.8

## SEC-13-01 — Pre-queued terminal input can satisfy explicit confirmation

**Medium · Originally blocking · Verified resolved and closed in Step 13.8**

Step 13.4 found that an interactive stream containing the Chrome request
and a queued affirmative caused one mocked launch without a response after
the preview. An interactive stream check cannot establish response freshness.

Step 13.5 reproduced one mocked launch before correction and zero afterward.
The shared terminal provider now requires an exact, unpredictable per-prompt
code after the mandatory request audit. Authorization, target checks and
audit ordering remain unchanged. Regression tests exercise simulated console
queues, Python read-ahead, repeated requests, stale codes, failed prompts,
revocation, audit failures and launch counts. Step 13.5 added 18 regression
tests to the previous 145. All 163 passed.

Step 13.6 independently passed 75/75 checks, including a historical control
that reproduced one mocked launch with the old provider. The corrected
provider allowed zero launches for the original queued input. No regression
was found in SEC-12-01 or SEC-12-06. Native acceptance remained outstanding.

For Step 13.7 the owner reported 15/15 native acceptance checks passed in
VS Code integrated PowerShell. Calculator opened after a valid challenge
and never opened on rejection. Queued and pasted affirmatives, stale codes,
empty input, Ctrl+C and redirected input could not authorize execution.
The owner confirmed the expected events in both logs and reported no codes
in the reviewed excerpts. Windows launching was restored to disabled.

**Closure rationale.** The original predictable response no longer grants
consent. Independent fault simulations and native acceptance cover both denial
and legitimate use. This closes the finding for synchronous, single-writer
operation with trusted in-process code, terminal, Windows and OS randomness.
The challenge cannot establish physical user presence or defeat software
that reads and controls the terminal. See [scope and limits](windows-automation.md).

### Other Step 13.4 findings (open, non-blocking)

- SEC-13-02 (Low) — Disabled application identifiers are distinguishable through routing responses.
- SEC-13-03 (Low) — Final authorization denial can leave an incomplete audit history.
- INFO-13-01 (Informational) — Executable trust depends on protected installation directories.
- INFO-13-02 (Informational) — Windows-specific dispatch coupling increases core router complexity.

## Continuing Windows launch hardening after independent review

- Verify executable identity, protected installation directory permissions,
  final target revalidation, one-time grants and the restricted child environment
  on each supported installation. Path checks cannot make process creation atomic.
- Keep Settings blocked until the activation recipient can be verified. Review
  packaged application activation separately before adding missing launchers.
- Review the terminal-only provider, fixed previews and argument validation
  against SEC-12-02 through SEC-12-05. No administrative closures in Step 13.2.
- Review outcome correlation, rotation and interrupted launches before expanding
  beyond synchronous, single-writer dispatch. See [launch limits](windows-automation.md).

## Step 12 closure record

Step 12.4 independently verified the two fixes below. The user approved
administrative closure in Step 12.5. Evidence covers simulated protected
handlers in a trusted process with synchronous dispatch and one audit writer.
Only local, non-privileged built-ins ship today.

## SEC-12-01 — Mandatory audit acknowledgment can produce false positives

**High · Verified resolved in Step 12.4 · Closed in Step 12.5**

The original permission manager treated a returning warning call as proof
of logging. A missing logger, suppressed warnings and a failed stream all
permitted a simulated high-risk handler to run. The old exception mock
missed errors absorbed inside standard handlers.

Step 12.2 reproduced altered messages, equal-length substitution and a partial
record masked by CRLF translation. Step 12.3 keeps the existing mirror
restriction and adds an independent immutable event and binary JSON Lines
journal. Both destinations require exact readback. Only ordinary LOW/BASIC
commands without confirmation are exempt. Outcome failures warn without
reversing the result or retrying. See `tests/test_audit.py` and
`tests/test_integrity.py` for failure, substitution, rotation and ordering tests.

Step 12.1 addressed the initial logging failures but still relied on file
growth. Before correction each of the three original failures and the three
Step 12.2 integrity failures allowed one handler call. Step 12.4 repeated
all six with zero calls. Synchronization and rotation failures also blocked
dispatch. Successful rotation allowed one call. A failed outcome write
preserved the completed result with a warning and no second call.

## SEC-12-06 — Permission revocation during final auditing can permit execution

**Medium · Verified resolved in Step 12.4 · Closed in Step 12.5**

Step 12.2 found that permissions could change during auditing after approval.
Step 12.3 checks the current command, bound operation, requirements and
effective policy after the final record and immediately before dispatch.
Regression tests cover revocation at acceptance, pre-execution and after
journal synchronization, changed targets and metadata, and replayed approval.
Recheck the single-thread assumption before adding concurrent policy updates.

The former policy check preceded the final writes. Revoking a required
permission during the pre-execution write still allowed one handler call.
Revocation during acceptance also reproduced the issue before the fix.
The router now binds approval to a fresh invocation and compares the original
metadata and handler with the current registration before the final policy
check. Step 12.4 observed zero calls after revocation during prompting,
acceptance, pre-execution recording or journal synchronization, including
loss of a required permission in a multi-permission policy. Replaying an
approval produced no additional calls after the first authorized execution.

Step 12.4 ran 100 automated tests and 261 independent checks, including
40 dispatch scenarios. Of those scenarios, 36 prevented handler entry and
four permitted exactly one call each. These counts include simulated faults.

## Remaining Step 12 recommendations

- SEC-12-02 (Medium) — Unify discovery and dispatch metadata checks.
- SEC-12-03 (Medium) — Establish trusted confirmation providers and privacy-safe
  target previews before sensitive integrations.
- SEC-12-04 (Low) — Avoid revealing unavailable commands through distinct
  argument errors.
- SEC-12-05 (Low) — Encapsulate executable lookup. Keep handler registration trusted.
- INFO-12-01 — Review retention and tamper protection before introducing external effects.
  The separate local journal and diagnostic mirror rotate independently.
- INFO-12-02 — Consider a shared operation ID across events and a best-effort
  denial record when final validation rejects a recorded intent. Keep the
  successful path free of callbacks between final validation and dispatch.

Reassess before privileged operations, concurrent execution, external AI
integration or desktop automation. Local readback cannot prevent later edits
or guarantee an atomic transaction with an external action.

## Step 11 findings addressed in Step 12

- Explicit permission and risk metadata now replace the implicit local grant.
- The router rejects malformed handler results with a generic response.
- Help filters denied entries and public discovery omits handlers.

## Step 10 follow-up

Security events now use a restricted format with registered identifiers and
fixed event and reason codes. Tests check both log destinations for synthetic
private input. General redaction, diagnostic reliability and broader
configuration fixtures remain separate work.

- **Medium — Sensitive data redaction.** Add structured event filtering before
  expanding logging to include dynamic data. Never log raw input or credentials.
  Test both console and rotated files with synthetic secrets.
- **Low — Diagnostic write failures.** Ordinary lifecycle diagnostics remain
  best effort. Review sanitized reporting of write and rollover failures
  separately from the mandatory security receipt.
- **Low — Foundation tests.** Add rollover and retention tests, invalid UTF-8,
  missing and unexpected fields, security setting changes, duplicate environment
  keys, nonempty credential precedence and handler cleanup on exceptions.
  Reduce dependence on textual replacements in the shared TOML fixture.
