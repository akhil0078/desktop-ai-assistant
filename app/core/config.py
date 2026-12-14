"""Read project settings without changing the process environment."""

import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ConfigurationError(Exception):
    """Messages are safe for the startup console."""


def _positive_count(value):
    return type(value) is int and value > 0


def _boolean(value):
    return type(value) is bool


_SCHEMA = {
    "application": {
        "name": lambda v: isinstance(v, str) and v.isprintable() and v.strip(),
        "version": lambda v: isinstance(v, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v),
        "debug": _boolean,
    },
    "ai": {
        "mode": lambda v: v in ("hybrid", "local", "cloud"),
        "direct_command_routing_enabled": _boolean,
        "cloud_ai_enabled": _boolean,
        "local_model_enabled": _boolean,
    },
    "commands": {"text_commands_enabled": _boolean, "max_concurrent_tasks": _positive_count},
    "voice": {
        "recognition_enabled": _boolean,
        "text_to_speech_enabled": _boolean,
        "continuous_listening_enabled": _boolean,
    },
    "automation": {
        "windows_enabled": _boolean,
        "browser_enabled": _boolean,
        "file_enabled": _boolean,
    },
    "security": {
        "require_confirmation_for_sensitive_operations": lambda v: v is True,
        "require_confirmation_for_destructive_operations": lambda v: v is True,
        "allow_arbitrary_shell_commands": lambda v: v is False,
        "require_administrator_privileges": _boolean,
        "allow_external_data_sharing": _boolean,
    },
    "memory": {"conversation_persistence_enabled": _boolean},
    "logging": {
        "level": lambda v: v in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
        "log_sensitive_data": lambda v: v is False,
    },
}


def load_settings(root: Path = ROOT) -> dict:
    try:
        with (root / "config/settings.toml").open("rb") as stream:
            settings = tomllib.load(stream)
    except FileNotFoundError:
        raise ConfigurationError("Missing config/settings.toml.") from None
    except (ValueError, RecursionError):
        raise ConfigurationError("Invalid TOML in config/settings.toml.") from None
    except OSError:
        raise ConfigurationError("Cannot read config/settings.toml.") from None

    for section, rules in _SCHEMA.items():
        values = settings.get(section)
        if not isinstance(values, dict):
            raise ConfigurationError(f"Missing or invalid section [{section}].")
        for key, valid in rules.items():
            if key not in values or not valid(values[key]):
                raise ConfigurationError(f"Missing or invalid setting {section}.{key}.")
        if values.keys() - rules.keys():
            raise ConfigurationError(f"Unexpected setting in [{section}].")
    if settings.keys() - _SCHEMA.keys():
        raise ConfigurationError("Unexpected configuration section.")
    return settings


@dataclass(frozen=True)
class Environment:
    name: str
    api_key: str = field(repr=False)


def load_environment(root: Path = ROOT, environ: Mapping[str, str] | None = None) -> Environment:
    source = os.environ if environ is None else environ
    try:
        lines = (root / ".env").read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        lines = []
    except (OSError, UnicodeError):
        raise ConfigurationError("Cannot read .env as UTF-8.") from None

    local = {}
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise ConfigurationError(f"Invalid .env assignment on line {number}.")
        local.setdefault(key, value.strip())

    name = source.get("APP_ENV", local.get("APP_ENV", "development"))
    if name not in ("development", "test", "staging", "production"):
        raise ConfigurationError("Unsupported APP_ENV.")
    return Environment(name, source.get("OPENAI_API_KEY", local.get("OPENAI_API_KEY", "")))
