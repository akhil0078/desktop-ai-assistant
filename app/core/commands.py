"""Terminal-independent parsing, registration and local dispatch."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from app.automation.windows import launcher, service
from app.automation.windows.registry import lookup
from app.security.permissions import (
    Confirm, Decision, Operation, PermissionManager, Requirements,
)

MAX_INPUT = 512


@dataclass(frozen=True)
class ParsedCommand:
    name: str
    arguments: str = field(default="", repr=False)


def parse_command(text: str) -> ParsedCommand | None:
    if len(text) > MAX_INPUT or not text.replace("\t", " ").isprintable():
        raise ValueError("Invalid command input.")
    parts = text.split(maxsplit=1)
    if not parts:
        return None
    return ParsedCommand(parts[0].lower(), parts[1].rstrip() if len(parts) > 1 else "")


@dataclass(frozen=True)
class Result:
    message: str
    exit_requested: bool = False
    success: bool = True


@dataclass(frozen=True)
class Command:
    name: str
    description: str
    handler: Callable[[str], Result]
    aliases: tuple[str, ...] = ()
    permission: Requirements | None = None
    accepts_arguments: bool = False


@dataclass(frozen=True)
class CommandInfo:
    """Public discovery data never exposes an executable handler."""

    name: str
    description: str
    aliases: tuple[str, ...]


class Registry:
    def __init__(self, manager: PermissionManager):
        self.manager = manager
        self._lookup: dict[str, Command] = {}

    def register(self, command: Command) -> None:
        keys = [key.lower() for key in (command.name, *command.aliases)]
        if not all(re.fullmatch("[a-z][a-z0-9_-]*", key) for key in keys):
            raise ValueError("Invalid command name or alias.")
        if len(set(keys)) != len(keys) or self._lookup.keys() & set(keys):
            raise ValueError("Duplicate command name or alias.")
        self._lookup.update(dict.fromkeys(keys, command))

    def resolve(self, name: str) -> CommandInfo | None:
        cmd = self._lookup.get(name.lower())
        if cmd is None or self.manager.evaluate(cmd.permission).decision not in (
            Decision.ALLOW, Decision.REQUIRE_CONFIRMATION
        ):
            return None
        return CommandInfo(cmd.name, cmd.description, cmd.aliases)

    def commands(self) -> tuple[CommandInfo, ...]:
        return tuple(
            info for key, cmd in self._lookup.items()
            if key == cmd.name.lower() and (info := self.resolve(key)) is not None
        )


def _route(parsed: ParsedCommand, registry: Registry, confirm: Confirm | None,
           dispatch: Callable) -> Result:
    from app.automation.windows.commands import OPEN, response as launch_response
    from app.core.terminal import confirm_action

    denied = Result("This command is not supported yet.", success=False)
    key = parsed.name.lower()
    command = registry._lookup.get(key)
    if command is None:
        registry.manager.authorize(None, None)
        return denied
    if parsed.arguments and command.accepts_arguments is not True:
        return Result("This command takes no arguments.", success=False)
    manager = registry.manager
    operation = Operation(command.name, command.description, parsed.arguments)
    result = Result("Unable to complete this command.", success=False)
    try:
        # Snapshot trusted metadata before any prompt or logging callback.
        policy = command.permission
        if type(policy) is Requirements:
            policy = replace(policy)
        snapshot = replace(command, permission=policy)
        if command is OPEN:
            app = lookup(parsed.arguments)
            if key != "open" or app is None:
                manager.authorize(None, None)
                return Result("That application is not supported.", success=False)
            definition = replace(app, policy=replace(app.policy))
            policy = definition.policy
            settings = manager.settings_snapshot()
            if manager.evaluate(policy).decision is not Decision.REQUIRE_CONFIRMATION:
                manager.authorize(Operation("open_" + app.key, app.preview, ""), policy)
                return Result("Windows launch disabled or denied.", success=False)
            if confirm is not confirm_action:
                return Result("Interactive confirmation required.", success=False)
            try:
                operation = service.prepare(app, parsed.arguments)
            except Exception:
                operation = None
            if operation is None:
                manager.record_unavailable("open_" + app.key)
                return Result("Application unavailable or target unverifiable.", success=False)
            original = replace(operation, plan=replace(operation.plan))
        authorization = manager.authorize(operation, policy, confirm)
        if authorization.decision is not Decision.ALLOW:
            return denied if authorization.reason == "invalid_metadata" else Result(
                "Command not authorized.", success=False
            )
        if manager.before_execution(operation, policy) is not True:
            return Result("Command not authorized. Security audit unavailable.", success=False)
        if command is OPEN:
            if (not service.unchanged(operation, original, definition, parsed.arguments)
                    or parsed.name.lower() != key or manager.settings_snapshot() != settings
                    or lookup(parsed.arguments) != definition or operation != original
                    or authorization.reason != "confirmed"):
                return Result("Launch target or policy changed. Request cancelled.", success=False)
        elif operation != Operation(snapshot.name, snapshot.description, parsed.arguments):
            return Result("Command not authorized.", success=False)
        if (registry.manager is not manager or registry._lookup.get(key) is not command
                or registry._lookup.get(snapshot.name.lower()) is not command
                or command != snapshot or command.handler is not snapshot.handler
                or manager.still_authorized(authorization, operation, policy) is not True):
            return Result("Command not authorized.", success=False)
    except Exception:
        return Result("Command not authorized.", success=False)

    try:
        if command is OPEN:
            response = launch_response(dispatch(original.plan), definition.display)
        else:
            response = snapshot.handler(operation.arguments)
        if (type(response) is Result and type(response.message) is str
                and type(response.success) is bool and type(response.exit_requested) is bool):
            result = response
    except Exception:
        # Never include exception details or command arguments in output.
        pass
    if not manager.after_execution(operation, policy, result.success):
        return Result(
            result.message + " Warning: outcome audit failed. Do not retry automatically.",
            result.exit_requested, result.success,
        )
    return result


def _bind_router():
    """Only the final router branch can issue a one-use OS launch grant."""
    pending = {}

    def consume(grant):
        return pending.pop(grant, None) if type(grant) is object else None

    def dispatch(plan):
        grant = object()
        pending[grant] = plan
        try:
            return launcher._launch(grant)
        finally:
            pending.pop(grant, None)

    def route(parsed: ParsedCommand, registry: Registry, confirm: Confirm | None = None) -> Result:
        return _route(parsed, registry, confirm, dispatch)

    return route, consume


route, _consume_launch = _bind_router()
