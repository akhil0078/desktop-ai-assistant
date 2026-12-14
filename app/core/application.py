"""Initialize and shut down without starting any command services."""

import sys
from collections.abc import Mapping
from pathlib import Path

from app.core.config import ROOT, ConfigurationError, load_environment, load_settings
from app.utils.logging_setup import application_logger


def run(root: Path = ROOT, environ: Mapping[str, str] | None = None) -> int:
    try:
        settings = load_settings(root)
        environment = load_environment(root, environ)
        if settings["ai"]["cloud_ai_enabled"] and not environment.api_key.strip():
            raise ConfigurationError("Cloud AI requires an API key.")

        app = settings["application"]
        with application_logger(root / "logs", settings["logging"]["level"]) as logger:
            print(f"{app['name']} {app['version']} ({environment.name})")
            logger.info("Application initialized.")
            logger.info("Application shut down.")
        return 0
    except ConfigurationError as error:
        print(f"Startup failed. {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Application interrupted.", file=sys.stderr)
        return 130
    except OSError:
        print("Startup failed. Check console and log directory access.", file=sys.stderr)
        return 1
