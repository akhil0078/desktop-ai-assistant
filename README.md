# Desktop AI Assistant

A personal Windows 11 project for controlling desktop tasks through text and voice commands.

## Current status

Step 9 defines configuration defaults. The entry point and package files are
empty. Configuration loading, command routing, AI, voice, automation, security
checks, memory and logging are planned. No settings take effect yet.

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

The planned loader will parse TOML with Python's built-in `tomllib`, read
`APP_ENV` and `OPENAI_API_KEY` from the process environment with a local
`.env` fallback, and validate settings before use. Supplying a key alone
will never enable cloud access.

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
│   ├── core/              Command routing
│   ├── memory/            Personal preferences
│   ├── security/          Validation and permissions
│   ├── utils/             Shared helpers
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
- [ ] Implement and test configuration loading and validation.
- [ ] Build and test text command routing and action validation.
- [ ] Add approved Windows actions and voice input and output.
- [ ] Integrate hybrid AI providers and optional local memory.
- [ ] Evaluate privacy, reliability and memory use on the target hardware.
