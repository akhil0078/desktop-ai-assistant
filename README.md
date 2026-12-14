# Desktop AI Assistant

A personal Windows 11 project for controlling desktop tasks through text and voice commands.

## Current status

Step 12 implements the Security and Permission Manager. Step 12.4 independently
verified exact audit persistence and final authorization revalidation.
Step 12.5 closed SEC-12-01 and SEC-12-06 with user approval. The
[security backlog](docs/security-backlog.md) records the evidence and open work.
Windows application launching is optional and disabled by default. Step 13.8
closed SEC-13-01 after independent re-review and owner-confirmed native
terminal acceptance. Four non-blocking Step 13 findings remain open.
See [Windows launching and manual tests](docs/windows-automation.md).
No network connection, AI model, API key or third-party package is required.

## Run and test

From the project root in PowerShell with the existing Python 3.14 environment, run

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m unittest discover -v
```

At the prompt, type `help` to list commands. Use `exit`, `quit` or EOF
(Ctrl+Z then Enter on Windows) to close normally. Ctrl+C interrupts the session.
Run the test command after exiting.

Tests use temporary directories and synthetic environment values. They never
read the private project `.env`. The entry point delegates to
`app/core/application.py`, which loads settings, resolves the environment,
checks cloud key availability and opens logging. It displays the application
name, version and environment and closes handlers after the session. Exit codes
are 0 for success, 1 for I/O failure, 2 for configuration errors and 130 for Ctrl+C.

## Local commands

| Command | Alias | Response |
| --- | --- | --- |
| `hello` | `hi` | Greeting |
| `help` | | Current registry entries and descriptions |
| `time` | | Local time in 24-hour format |
| `date` | | Local date in YYYY-MM-DD format |
| `version` | | Configured application name and version |
| `status` | | Active capabilities without private settings |
| `exit` | `quit` | Goodbye and normal shutdown |
| `open <app>` | | Request an approved Windows application with confirmation |

`main.py` requests an interactive session. Calling `run()` directly retains
the startup-only check. Both `commands.text_commands_enabled` and
`ai.direct_command_routing_enabled` must be true to enter the loop.

- `app/core/terminal.py` reads one line at a time, discards oversized lines
  and prints results. No command history is saved by the application.
- `app/core/commands.py` allows up to 512 printable characters including
  spaces, with tabs also accepted. It ignores blank lines, trims outer
  whitespace and normalizes only the command name. Argument case and internal
  spacing are preserved. Only `open` accepts an argument, a single approved ID.
- The registry rejects conflicting names and aliases. The router matches
  exact names, calls only authorized handlers and returns a message,
  success flag and exit flag. Handler errors produce a generic response.
- `app/core/builtins.py` builds the registry from public application metadata.
  Status reports Windows launch eligibility. AI, voice, browser control and
  file automation remain inactive.

Commands never go to a shell, Python interpreter or network service. Unknown
commands have no fallback. The application never logs input, but a
terminal can display typed text in scrollback. Do not enter credentials.
See the [security backlog](docs/security-backlog.md) for open recommendations.

## Optional Windows launching

On 64-bit Windows 11, start from a non-elevated interactive terminal. For
manual testing, change only `[automation].windows_enabled` to `true` in
`config/settings.toml`, restart and try `open calculator`. Review the target
and type the exact 12-character code shown for that request, then press Enter.
Press Enter alone to cancel. Restore `false` and restart after testing.
Keep the committed default disabled.

Other requests are `open notepad`, `open paint`, `open explorer` and
`open chrome`. A missing trusted launcher makes a target unavailable.
`open settings` is recognized but blocked pending verified activation.
There are no application aliases, filenames, URLs or extra options.
An accepted request does not guarantee a visible window. Applications may
restore private content or initiate their own network activity.

## Security and confirmation

`app/security/permissions.py` evaluates typed, immutable command requirements
against the validated settings. The router looks up the command, checks its
argument contract and asks the permission manager for authorization. Dispatch
requires `ALLOW` and a successful pre-execution audit when applicable.
`DENY` stops execution. `REQUIRE_CONFIRMATION` starts the one-time approval
flow. Neither an earlier approval nor a previous invocation's decision can
authorize a new request, even with identical arguments.
Missing metadata, unknown permissions, disabled
capabilities and evaluation errors deny execution. Help uses the same policy
to hide denied entries. Discovery returns descriptions without handlers.

All listed permissions must be enabled. The text interface also requires both
text commands and direct routing. No configuration changes are needed.

| Permission | Policy |
| --- | --- |
| BASIC | Available for the existing local commands |
| WINDOWS, BROWSER, FILE | Require their individual automation flags, all off |
| LOCAL_AI | Requires the model flag and local or hybrid mode, off |
| CLOUD_AI | Requires cloud flag, cloud or hybrid mode and external sharing, off |
| EXTERNAL_SHARING | Requires explicit sharing opt-in, off |
| SHELL, PRIVILEGED | Always denied |

After capability checks, LOW and MEDIUM allow ordinary operations. Any
SENSITIVE, DESTRUCTIVE or ALWAYS classification requires confirmation, even at
LOW risk. HIGH always requires confirmation. CRITICAL always denies.

The terminal displays the trusted action description and asks for one response.
Step 13.5 requires a fresh random code for every protected terminal prompt.
Only the exact lowercase hexadecimal code followed by Enter approves once.
Generic `yes` or `y`, blank input, stale codes, EOF, Ctrl+C, redirected
streams and provider errors deny the action. The code is scoped to one
prompt. It assumes a trusted terminal and does not prove human presence.
The current immutable operation binds the canonical name and exact parsed
arguments. The manager rechecks policy after approval. No approval is cached.
Each dispatch creates a fresh operation. After all pre-execution writes,
the router checks both registry entries (requested and canonical), the handler,
metadata and exact arguments against the original invocation. The manager
then evaluates current capabilities and verifies that the decision still
matches the approval for this operation. A mismatch or error denies dispatch
without a second prompt. No logging or user callbacks run on the successful
path between this check and handler invocation.
The terminal avoids echoing arguments. Each available Windows launch requires
a trusted interactive preview, one-time approval and mandatory auditing.
Exercise this path with `.\.venv\Scripts\python.exe -m unittest tests.test_security -v`.

Future commands must declare a nonempty set of permissions, risk and applicable
confirmation flags in trusted code. Give each a safe, specific description and
validate its arguments. Register it through the registry and dispatch through
`route()`. Never derive metadata or consent from command text, model output
or external content. Only trusted application code may supply the confirmation
callback. This is an in-process policy boundary, not a sandbox for plugins.
Before introducing real side effects, add target-specific validation and a
privacy-safe target preview. AI, voice, broader automation and persistence remain
unimplemented. A configuration flag alone cannot create an action.

## Configuration

- `config/settings.toml` holds shared, non-secret defaults. The planned hybrid
  architecture starts with direct text commands and one task at a time.
  Both AI backends, voice, automation, external sharing and conversation
  persistence default to off. No model is selected.
- `.env.example` documents the development environment and an empty optional
  API key. On a fresh checkout, copy it to `.env` only if that file is absent.
- `.env` holds private, machine-specific values. Keep the key blank for now.
  Never commit this file or put credentials in templates, TOML, source code,
  workspace settings or logs. Never force-add ignored secrets.

`app/core/config.py` resolves paths from the project root, independent of the
launch directory. `load_settings()` parses TOML using `tomllib` and validates
all eight sections. Missing or unknown fields, wrong types and unsupported
values stop startup. Versions use three numeric components. AI mode accepts
`hybrid`, `local` or `cloud`. Task counts must be positive integers.
Both confirmation requirements must stay enabled. Arbitrary shell execution
and sensitive logging must stay disabled.

`load_environment()` reads only `APP_ENV` and `OPENAI_API_KEY` into an
application-local object. Process variables take priority even when empty,
then the first matching assignment in the optional root `.env` applies.
The process environment is never modified. The environment defaults to
`development` and also accepts `test`, `staging` or `production`. A blank
key is valid while cloud AI is disabled. A key alone cannot enable cloud access.

Use UTF-8 with one `KEY=VALUE` per line. Blank lines and full-line comments
starting with `#` are ignored. Surrounding whitespace is trimmed. Only the
first equals sign separates the key and value. Quotes, inline comments,
escapes and variable references are literal. Multiline values and shell
`export` syntax are unsupported. Malformed assignments stop startup.

## Mandatory security auditing

Ordinary Python logging may suppress a write failure or change a message.
File growth alone cannot prove which bytes were stored. Step 12.3 uses a
dedicated journal writer in `app/security/audit.py`. The journal is
`logs/security-audit.log` with three rotating backups and a 1 MiB threshold.
An immutable event contains a unique event ID, UTC time, event type,
registered command identifier and reason code. It excludes arguments,
responses and credentials. The writer serializes deterministic UTF-8 JSON
Lines with a single LF in binary mode to avoid Windows newline translation.

- Only LOW risk with exactly BASIC permission and no confirmation requirement
  is exempt. This covers the seven basic commands. Every other permitted
  invocation needs a fresh `pre_execution` record, including aliases and
  operations that need no confirmation.
- When confirmation applies, the request must be recorded before prompting.
  Acceptance must be recorded after the policy recheck. Neither a valid code
  nor an authorization result replaces the final pre-execution check.
- Both the Step 12.1 security mirror in `assistant.log` and the dedicated
  journal must succeed. The mirror receives a separate message. Altered or
  suppressed events, including ERROR and CRITICAL thresholds, block protected
  commands. A console message or a successful mirror alone cannot grant access.
- After checking the write count, flushing and calling `os.fsync`, the writer
  opens a separate binary reader, checks file identity and exact size, and
  compares the appended bytes at the original offset to the expected bytes.
  Uncertain writes are never retried automatically. A missing final newline in
  the active journal blocks further appends until resolved or rotated.
  Basic commands remain available if the journal fails. The application
  still requires its ordinary startup log to open.
- A pre-execution record reports intent only. After a handler returns or raises
  an ordinary exception, the router attempts a separate outcome record. If that
  fails, it preserves the result and warns against automatic retry. It cannot
  roll back an action. Denied actions remain denied even when logging fails.

### Scope of the security review

Step 12 approval covers only the original local, non-privileged functionality with trusted
in-process code, a single audit writer and synchronous command execution.
Step 12 used simulated protected handlers. Step 13 separately reviewed
allowlisted, non-elevated Windows launches and tested the corrected confirmation
flow with Calculator in the owner's VS Code integrated PowerShell terminal.
Privileged operations, concurrency, external AI integration and broader
desktop automation each require a new security
assessment before activation. Review target validation, consent, data flows,
execution isolation and audit retention for each new capability.

The last check observes current policy, without tracking intervening
changes that were reversed. Concurrent policy updates require synchronization
before deployment. Readback does not protect history against later edits,
prove hardware durability or make an external action atomic. A crash can
leave an outcome unknown. Run the focused tests with simulated handlers using
`.\.venv\Scripts\python.exe -m unittest tests.test_audit tests.test_integrity -v`.

## Logging

`app/utils/logging_setup.py` creates a dedicated logger per run with timestamped
console output on stderr and a rotating UTF-8 file at `logs/assistant.log`.
Rotation retains three backups of up to 1 MiB each. Git ignores these logs.
Supported thresholds are DEBUG, INFO, WARNING, ERROR and CRITICAL. At levels
above INFO, normal lifecycle messages are suppressed. Security warnings report
denials, invalid metadata, evaluation failures and confirmation outcomes with
fixed reason codes and bounded registered identifiers. Unknown input uses a
constant identifier. ERROR and CRITICAL thresholds suppress warnings.
Keep credentials, configuration dumps, confirmations and user input out
of log messages. The logger does not automatically redact arbitrary text.

## Development environment

| Component | Target |
| --- | --- |
| Platform | Windows 11 |
| CPU | Intel Core i5-10300H |
| RAM | 8 GB DDR4 |
| GPU | NVIDIA GeForce GTX 1650 with 4 GB dedicated VRAM |
| Storage | NVMe SSD |
| Python | 3.14.11 in `.venv` |
| Editor | Visual Studio Code |

## Planned features and architecture

Text and speech input will share a command router. Simple commands will use
direct local handlers to minimize latency and memory use. More complex requests
may use local AI when resources permit or cloud AI when the user allows data
to leave the device. A security layer will validate desktop actions and request
confirmation for sensitive or destructive operations. Optional local memory
will store personal preferences.

## Current layout

```text
Desktop-AI-Assistant/
├── .venv/                 Local Python environment
├── .vscode/settings.json  Workspace settings
├── app/                   Python package
│   ├── __init__.py
│   ├── ai/                Local and cloud providers
│   ├── automation/        Windows actions
│   ├── core/              Configuration, lifecycle, routing and terminal
│   ├── memory/            Personal preferences
│   ├── security/          Permission policies and confirmation decisions
│   ├── utils/             Logging setup
│   └── voice/             Speech input and output
├── config/settings.toml   Shared defaults
├── data/                  Private runtime state
├── docs/                  Documentation
├── logs/                  Local logs
├── tests/                 Automated tests
├── .env                   Private local configuration (ignored)
├── .env.example           Shareable template
├── .gitattributes
├── .gitignore
├── AGENTS.md
├── main.py
├── README.md
└── requirements.txt
```

Each subpackage contains an empty `__init__.py`. The config, data, docs,
logs and tests directories retain `.gitkeep` placeholders. Git ignores runtime contents of
`data/` and `logs/` except for these placeholders. Keep real secrets out
of templates and shared editor settings.

## Development roadmap

- [x] Prepare the workspace and Python package structure.
- [x] Initialize local Git and document development guidelines.
- [x] Define environment and application defaults.
- [x] Implement and test configuration, environment loading, logging and startup.
- [x] Build and test the text interface and local command routing.
- [x] Authorize commands and test single-use confirmation with simulated actions.
- [x] Validate launch targets and require target-specific previews.
- [x] Add optional Windows application launching with mocked tests.
- [x] Independently review launching and verify native confirmation on the tested Windows setup.
- [ ] Assess packaged activation and future voice input and output.
- [ ] Integrate hybrid AI providers and optional local memory.
- [ ] Evaluate privacy, reliability and memory use on the target hardware.
