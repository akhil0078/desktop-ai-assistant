# Desktop AI Assistant technology stack

This living reference separates software used today from candidates for later
development. **Implemented** means the repository contains the behavior.
**Disabled** means it needs an explicit opt-in. **Planned** means no integration
is available. Costs describe software or service access, excluding hardware,
electricity, connectivity and any third-party services used through an app.

## 1. Project overview

Build a personal, security-conscious, JARVIS-style assistant for Windows 11.
A user should be able to type or speak a request, run a simple command locally,
and use cloud reasoning or offline inference when needed. The longer-term goal
includes approved Windows, file, folder and browser actions, local memory and a
modern desktop interface. Permissions and audit checks apply regardless of the
source of a request.

**Today** the Python terminal supports direct text commands and optional
allowlisted application launching. The hybrid setting describes the intended
routing policy. Neither AI backend, speech, persistent memory nor a graphical
desktop client is integrated.

The development target is an Intel Core i5-10300H, 8 GB DDR4 RAM, a GTX 1650
with 4 GB dedicated VRAM and an NVMe SSD. Keep one task active at a time and
measure peak memory with Windows and the target application running. Avoid
loading speech and language models together until measurements support it.

## 2. Current technology stack

The application and tests use the Python standard library. [requirements.txt](../requirements.txt)
declares no external packages. Development tools and hosted services below are
separate from the installed application. Tool use reflects the project workflow.
Subscription entitlements and local tool versions were not audited.

| Technology | Current purpose and rationale | Cost | Connectivity, resources and limits |
| --- | --- | --- | --- |
| Windows 11 | Native desktop target and trusted executable locations | Existing OS licence | Local operation. Launching requires a supported 64-bit, non-elevated session. |
| Python 3.14.11 | Core application and tests in an isolated `.venv` | Free | Runs offline. Verify 3.14 compatibility before adopting packages. |
| VS Code | Editing, workspace settings and integrated terminal | Free | Local editing works offline. Extensions can add network and memory use. |
| OpenAI Codex | Development assistance and security review | Plan-dependent | Hosted use requires connectivity. Review output and limit shared context. |
| ChatGPT | Architecture planning and guidance | Plan-dependent | Hosted use requires connectivity. Keep private data out of prompts. |
| Git | Local history and change review | Free | Offline for local work. History consumes disk and can retain secrets. |
| GitHub | Remote repository management and collaboration | Free tier available | Network needed for remote sync. Account and plan limits apply. |
| PowerShell | Windows terminal, test runner invocation and manual checks | Free | Local. Interactive confirmation needs a terminal with interactive input and output. |
| TOML | Human-readable, schema-validated application defaults | Free | Local file, parsed at startup. Restart to apply changes. |
| unittest | Repeatable regression tests and mocked OS effects | Free | Offline. Temporary logs need disk space. Mocks cannot verify visible windows. |
| logging and JSON | Rotating diagnostics and structured security events | Free | Local disk writes. Protected dispatch depends on verified audit persistence. |

### Verified Python standard-library usage

| Modules | Actual use and source |
| --- | --- |
| `subprocess` | [Launcher](../app/automation/windows/launcher.py) calls `Popen` with a fixed executable, restricted environment and shell disabled. |
| `ctypes`, `ctypes.wintypes`, `stat`, `sys` | [Resolver](../app/automation/windows/resolver.py) checks Windows compatibility, process elevation, directories and file attributes. |
| `pathlib`, `os`, `tomllib`, `re` | [Configuration](../app/core/config.py) resolves paths, reads environment values and parses and validates TOML. |
| `secrets`, `sys` | [Terminal](../app/core/terminal.py) generates random confirmation codes and checks interactive streams. |
| `datetime` | [Built-ins](../app/core/builtins.py) display local date and time. Audit events use UTC. |
| `logging`, `logging.handlers`, `contextlib` | [Logging setup](../app/utils/logging_setup.py) manages console and rotating file handlers and the security mirror. |
| `json`, `uuid`, `os`, `stat` | [Audit writer](../app/security/audit.py) serializes JSON Lines, assigns event IDs, synchronizes writes and verifies file identity. |
| `dataclasses`, `enum`, `types`, `copy`, `collections.abc` | [Windows models](../app/automation/windows/models.py), [registry](../app/automation/windows/registry.py), [permissions](../app/security/permissions.py) and [router](../app/core/commands.py) define frozen records, a read-only mapping, snapshots and callable contracts. |
| `unittest`, `unittest.mock`, `tempfile`, `io` | [Windows security tests](../tests/test_windows_security.py) isolate logs, simulate terminals and intercept process creation. |

## 3. Planned technology stack

Every row is a proposal. No candidate is an application dependency today.
Exact model variants, library versions and packaging framework remain undecided.
Internet requirements below describe runtime after initial installation and
model or browser downloads. Check licences, distribution rights, maintenance
and Python compatibility before approval.

| Technology | Status and reason to consider | Cost or licence | Internet requirement | Resource considerations and limits |
| --- | --- | --- | --- | --- |
| OpenAI API | Planned cloud reasoning and language understanding for complex requests | Paid, usage-based | Required | Reduces local inference load. Network latency, privacy and spend limits matter. |
| Ollama | Planned local model runtime for private offline inference | Free local runtime | Offline with local models | Model weights consume disk, RAM and possibly VRAM. Restrict service access to the local machine. |
| Qwen 2.5 | Candidate compact model for local text and code tasks | Model-specific licence | Offline with downloaded weights | Benchmark small quantized variants. Context length increases memory use. |
| Llama 3.2 | Alternative candidate for local language tasks | Model-specific licence | Offline with downloaded weights | Evaluate small text variants for speed and accuracy. Review applicable licence terms. |
| PyAutoGUI | Candidate for keyboard and mouse input where structured controls are unavailable | Free | Local | Low baseline load. Display scaling, focus and changed layouts can misdirect input. |
| Pywinauto | Candidate for control-aware Windows interaction to reduce reliance on coordinates | Free | Local | Depends on exposed controls and privilege boundaries. Some custom apps have poor accessibility support. |
| Playwright | Planned browser automation with explicit page and navigation controls | Free | Local fixtures offline, websites need network | Browser binaries and processes use disk and RAM. Isolate profiles and restrict destinations. |
| Faster Whisper | Candidate local speech recognition to avoid streaming audio externally | Free software | Offline after model setup | Benchmark CPU first. GPU support depends on compatible drivers and runtime. Audio and model buffers compete for RAM. |
| Pyttsx3 | Candidate offline speech output using installed voices | Free software | Offline with local voices | Voice availability and quality vary. Avoid reading sensitive content aloud. |
| FastAPI | Candidate internal API separating a future UI from Python services | Free | Loopback can work offline | Adds a server and dependencies. Authenticate callers and avoid exposing a network listener unnecessarily. |
| React | Candidate component-based desktop UI for commands, previews and status | Free | Offline when bundled locally | Build tooling and web rendering add overhead. Keep authorization in Python. |
| SQLite | Planned local memory store with no separate database service | Free | Offline | Uses local disk and cache. Define retention, deletion and access controls before storing conversations. |
| Tauri | Preferred packaging candidate for a React interface using a system webview | Free framework | Offline with required runtime installed | Requires Rust build tooling and Windows WebView2 availability. Review Python packaging and IPC permissions. |
| Electron | Alternative packaging candidate for a consistent bundled browser runtime | Free framework | Offline when bundled | Chromium and Node.js increase distribution size and memory pressure. Maintain process isolation and runtime updates. |

Compare packaging candidates using measured startup time, idle RAM, installer
size and the security of the Python bridge. Prefer structured Windows controls
over simulated input where available. Neither automation approach grants
permission to act.

## 4. Hybrid AI architecture

Target design. The terminal currently supplies text input. Voice, the graphical
interface, AI routes and memory are planned. The permission layer appears at
multiple points because inference, external sharing and resulting actions have
different authorization requirements.

```mermaid
flowchart TD
    U["User (text or voice)"] --> UI["Desktop interface"]
    UI --> R["Python command router"]
    R --> D["Direct Python commands"]
    R --> C{"Cloud use and external sharing permitted?"}
    R --> L{"Local inference permitted?"}
    C -->|Yes| O["OpenAI API"]
    L -->|Yes| M["Ollama"]
    C -->|No| X["Deny request"]
    L -->|No| X
    D --> S["Security and permission layer"]
    O -->|Untrusted proposal| S
    M -->|Untrusted proposal| S
    S -->|Denied| X
    S -->|Protected intent and verified audit before dispatch| A["Application and mandatory security audit logs"]
    S -->|Authorized after required checks| E["Controlled automation and local memory"]
    E -->|Outcome| A
    X -->|Best effort| A
```

1. **Direct Python execution, implemented.** Exact names route to trusted
   handlers. Simple local commands need no model, cloud account or API key.
2. **Cloud AI assistance, planned.** Check cloud eligibility and sharing
   permission before transmitting any approved minimum context. Validate
   the returned proposal locally before considering an action.
3. **Local AI assistance, planned.** Send eligible work to a local Ollama
   model. Keep data on device and avoid automatic cloud fallback.

AI-generated instructions are untrusted data. A provider cannot authorize
a protected action. Reject unknown commands and invalid targets. A denied
request or failed mandatory audit cannot proceed to execution.

## 5. API and external platform requirements

No external AI API is integrated. The existing cloud-key check is a startup
guard. An environment key alone cannot enable a provider. GitHub, ChatGPT
and Codex are development services, independent of the assistant's runtime.

- Budget future requests using [OpenAI API pricing](https://developers.openai.com/api/docs/pricing).
  [API and ChatGPT billing are separate](https://help.openai.com/en/articles/9039756-billing-settings-in-chatgpt-vs-platform).
  Estimate input, output and tool charges before enabling a cloud route.
- [Ollama local execution](https://docs.ollama.com/faq) incurs no per-request
  cloud API charge when using local models. Allow for electricity, storage,
  CPU time and memory. Check the exact model licence before downloading.
- Keep credentials in protected local environment variables or an access-restricted,
  Git-ignored `.env`. Keep [.env.example](../.env.example) blank for credentials.
  Never commit credentials to GitHub or expose them in logs, prompts or errors.
- External sharing defaults to off. Require policy approval before transmission.
  Treat websites, documents and tool responses as untrusted input.

## 6. Example execution methods

| Request | Availability | Execution and limits |
| --- | --- | --- |
| `open calculator` | Implemented, off by default | Direct Python routing, approved executable, fresh confirmation and verified audits. |
| `date` and `time` | Implemented as two commands | Local clock via `datetime`. No AI or network. |
| Create a folder | Planned | Validate an allowed base directory and target, require file permission and applicable consent. |
| Explain source code | Planned | Prefer local inference for private code. Cloud use requires authorized sharing and secret removal. |
| Analyze a document | Planned | Validate read access and treat its contents as data. Check sharing permission separately. |
| Summarize text offline | Planned | Run a downloaded local model through Ollama without cloud fallback. |
| Navigate to a website | Planned | Use Playwright with browser permission, validated destination and appropriate consent. Opening Chrome today does not navigate it. |

## 7. Implementation roadmap

| Milestone | State | Deliverable |
| --- | --- | --- |
| Step 10 | Complete | Core application foundation, configuration, lifecycle and logging |
| Step 11 | Complete | Text command interface and direct routing |
| Step 12 | Complete | Security, permissions, confirmation and mandatory audit verification |
| Step 13 | Implemented | Controlled Windows application launching and native confirmation acceptance |
| Step 14 | Planned | File and folder automation with validated targets and permissions |

Future work without assigned step numbers includes advanced desktop automation,
browser automation, cloud AI integration, local AI integration, hybrid AI routing,
voice recognition, text-to-speech, local memory, a backend API, a desktop user
interface and desktop application packaging.

## 8. Security architecture

- Default-deny checks require valid metadata and every required permission.
  Windows, browser and file automation are off in [settings.toml](../config/settings.toml).
  Arbitrary shell commands and privileged operations are prohibited.
- The immutable Windows allowlist accepts exact IDs. Trusted system or machine-wide
  locations, executable identity and privilege context are checked. No user paths,
  extra arguments or fallback activation are allowed. Paint requires a verified
  launcher and Settings remains unavailable. See [Windows automation](windows-automation.md).
- Each launch binds approval to its prepared target. After the request audit,
  the terminal displays a fresh 12-character hexadecimal code. Static affirmatives
  fail. The router rechecks the target, configuration and permissions before dispatch.
- Only ordinary LOW-risk BASIC commands without confirmation are exempt from
  mandatory auditing. Protected execution requires successful diagnostic mirror
  and journal writes with synchronization and exact readback. Outcome failure
  preserves the result and warns against automatic retry.
- The design assumes trusted in-process code, an interactive terminal, protected
  installation directories, synchronous dispatch and a single audit writer.
  A challenge cannot prove human presence. File checks and process creation are
  separate operations. Readback cannot prevent later log edits. Privileged or
  concurrent capabilities require separate security assessments.

## 9. Step 13 verification record

The following results come from the Step 13 acceptance reviews.

| Evidence | Reported result |
| --- | --- |
| Step 13.8 automated suite | 163/163 passed |
| Step 13.6 independent security checks | 75/75 passed |
| Owner-confirmed native verification | 15/15 passed |
| SEC-13-01 | Closed — Verified resolved |
| Remaining Step 13 findings | 0 blocking, 4 non-blocking |
| New external dependencies introduced in Step 13 | 0 |
| Step 13.8 | Completed |
| Step 13.9 at the Step 13.8 handoff | Git commit and push pending |

The later local repository inspection found the 17 Step 13 files in commit
`04c4f35` on `main`. The locally recorded `origin/main` pointed to the same
commit. Live remote state was not checked. This documentation task checked
source imports, configuration, documentation structure and Git state without
rerunning acceptance tests. See the [security backlog](security-backlog.md).

## 10. Maintaining this reference

Update this document when a technology is selected, a dependency is installed,
an API is integrated, an architectural decision changes, a planned technology
is replaced or a development milestone is completed. Record the decision,
rationale, version or model variant where applicable, cost, licence, network
needs, resource measurements and security implications. Link supporting tests
or review evidence and preserve the distinction between historical results
and checks performed for the current change.
