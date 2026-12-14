# Desktop AI Assistant

A personal Windows 11 project for controlling desktop tasks through text and voice commands.

## Current status

Step 10 implements startup, configuration validation, logging and shutdown.
There is no command loop yet. The program exits after checking readiness.
No network connection, AI model, API key or third-party package is required.

## Run and test

From the project root in PowerShell with the existing Python 3.14 environment, run

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m unittest discover -v
```

Tests use temporary directories and synthetic environment values. They never
read the private project `.env`. The entry point delegates to
`app/core/application.py`, which loads settings, resolves the environment,
checks cloud key availability and opens logging. It displays the application
name, version and environment, then closes the handlers. Exit codes are 0 for
success, 1 for startup I/O failure, 2 for configuration errors and 130 for Ctrl+C.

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

## Logging

`app/utils/logging_setup.py` creates a dedicated logger per run with timestamped
console output on stderr and a rotating UTF-8 file at `logs/assistant.log`.
Rotation retains three backups of up to 1 MiB each. Git ignores these logs.
Supported thresholds are DEBUG, INFO, WARNING, ERROR and CRITICAL. At levels
above INFO, normal lifecycle messages are suppressed. Only fixed lifecycle
messages are logged. Keep credentials, configuration dumps and user input out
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
│   ├── core/              Configuration and application lifecycle
│   ├── memory/            Personal preferences
│   ├── security/          Validation and permissions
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
- [ ] Build and test text command routing and action validation.
- [ ] Add approved Windows actions and voice input and output.
- [ ] Integrate hybrid AI providers and optional local memory.
- [ ] Evaluate privacy, reliability and memory use on the target hardware.
