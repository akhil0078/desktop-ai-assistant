"""Initialize the application and optionally host one local text session."""

import sys
from collections.abc import Mapping
from pathlib import Path

from app.core.builtins import build_registry
from app.core.config import ROOT, ConfigurationError, load_environment, load_settings
from app.core.terminal import interact
from app.security.permissions import PermissionManager
from app.utils.logging_setup import application_logger


def run(
    root: Path = ROOT, environ: Mapping[str, str] | None = None, *, interactive: bool = False
) -> int:
    try:
        settings = load_settings(root)
        environment = load_environment(root, environ)
        if settings["ai"]["cloud_ai_enabled"] and not environment.api_key.strip():
            raise ConfigurationError("Cloud AI requires an API key.")

        app = settings["application"]
        with application_logger(root / "logs", settings["logging"]["level"]) as logger:
            print(f"{app['name']} {app['version']} ({environment.name})")
            logger.info("Application initialized.")
            try:
                if interactive:
                    if (settings["commands"]["text_commands_enabled"]
                            and settings["ai"]["direct_command_routing_enabled"]):
                        manager = PermissionManager(settings, logger)
                        interact(build_registry(app["name"], app["version"], manager))
                    else:
                        print("Assistant: Text commands or direct routing disabled.")
            finally:
                logger.info("Application shut down.")
        return 0
    except ConfigurationError as error:
        print(f"Startup failed. {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nAssistant: Application interrupted.", file=sys.stderr)
        return 130
    except (OSError, UnicodeError):
        print("Application I/O failed. Check console and log directory access.", file=sys.stderr)
        return 1
