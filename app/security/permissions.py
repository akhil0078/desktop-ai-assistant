"""Fail-closed policy for trusted command definitions and one dispatch at a time."""

import logging
from copy import deepcopy
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, auto

from app.security.audit import AuditEvent
from app.utils.logging_setup import record_audit


class Permission(Enum):
    BASIC = auto()
    WINDOWS = auto()
    BROWSER = auto()
    FILE = auto()
    CLOUD_AI = auto()
    LOCAL_AI = auto()
    EXTERNAL_SHARING = auto()
    SHELL = auto()
    PRIVILEGED = auto()


class Risk(Enum):
    LOW = auto()
    MEDIUM = auto()
    HIGH = auto()
    CRITICAL = auto()


class Confirmation(Enum):
    NONE = auto()
    SENSITIVE = auto()
    DESTRUCTIVE = auto()
    ALWAYS = auto()


class Decision(Enum):
    ALLOW = auto()
    REQUIRE_CONFIRMATION = auto()
    DENY = auto()


@dataclass(frozen=True)
class Requirements:
    permissions: frozenset[Permission]
    risk: Risk
    confirmation: Confirmation = Confirmation.NONE


BASIC = Requirements(frozenset({Permission.BASIC}), Risk.LOW)


@dataclass(frozen=True)
class Operation:
    name: str
    description: str
    arguments: str = field(repr=False)


Confirm = Callable[[Operation], str]


@dataclass(frozen=True)
class Authorization:
    decision: Decision
    reason: str
    operation: Operation | None = field(default=None, repr=False)
    requirements: Requirements | None = None


class PermissionManager:
    def __init__(self, settings: dict, logger: logging.Logger | None = None):
        self._logger = logger
        self._settings = settings

    def settings_snapshot(self) -> dict:
        """Compare effective settings around a protected Windows invocation."""
        return deepcopy(self._settings)

    def _enabled(self) -> set[Permission]:
        settings = self._settings
        ai = settings["ai"]
        security = settings["security"]
        automation = settings["automation"]
        if (settings["commands"]["text_commands_enabled"] is not True
                or ai["direct_command_routing_enabled"] is not True
                or security["allow_arbitrary_shell_commands"] is not False
                or security["require_confirmation_for_sensitive_operations"] is not True
                or security["require_confirmation_for_destructive_operations"] is not True):
            return set()

        enabled = {Permission.BASIC}
        for permission, key in (
            (Permission.WINDOWS, "windows_enabled"),
            (Permission.BROWSER, "browser_enabled"),
            (Permission.FILE, "file_enabled"),
        ):
            if automation[key] is True:
                enabled.add(permission)
        if ai["local_model_enabled"] is True and ai["mode"] in ("local", "hybrid"):
            enabled.add(Permission.LOCAL_AI)
        if security["allow_external_data_sharing"] is True:
            enabled.add(Permission.EXTERNAL_SHARING)
            if ai["cloud_ai_enabled"] is True and ai["mode"] in ("cloud", "hybrid"):
                enabled.add(Permission.CLOUD_AI)
        # Shell and elevation are never capabilities, regardless of configuration.
        return enabled

    def evaluate(self, policy: Requirements | None) -> Authorization:
        """Side-effect-free check shared by discovery and dispatch."""
        try:
            if (type(policy) is not Requirements
                    or type(policy.permissions) is not frozenset or not policy.permissions
                    or any(type(p) is not Permission for p in policy.permissions)
                    or type(policy.risk) is not Risk
                    or type(policy.confirmation) is not Confirmation):
                return Authorization(Decision.DENY, "invalid_metadata")
            if not policy.permissions <= self._enabled():
                return Authorization(Decision.DENY, "capability_denied")
            if policy.risk is Risk.CRITICAL:
                return Authorization(Decision.DENY, "critical")
            if policy.risk is Risk.HIGH or policy.confirmation is not Confirmation.NONE:
                return Authorization(Decision.REQUIRE_CONFIRMATION, "explicit_consent")
            return Authorization(Decision.ALLOW, "permitted")
        except Exception:
            return Authorization(Decision.DENY, "evaluation_failure")

    def _event(self, action: str, name: str, reason: str) -> bool:
        identifier = name if re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,63}", name) else "other"
        return record_audit(self._logger, AuditEvent(action, identifier, reason))

    def _record(self, action: str, name: str, reason: str) -> bool:
        try:
            return self._event(action, name, reason) is True
        except Exception:
            return False

    def record_unavailable(self, identifier: str) -> None:
        self._record("denied", identifier, "target_unavailable")

    def before_execution(self, operation: Operation, policy: Requirements | None) -> bool:
        """Only ordinary low-risk BASIC commands are exempt from mandatory audit."""
        return policy == BASIC or self._record("pre_execution", operation.name, "authorized")

    def still_authorized(self, authorization: Authorization, operation: Operation,
                         policy: Requirements | None) -> bool:
        """Last synchronous check. No callbacks, logging or renewed consent."""
        if (authorization.decision is not Decision.ALLOW
                or authorization.operation is not operation
                or authorization.requirements != policy):
            return False
        decision = self.evaluate(policy).decision
        return ((decision is Decision.ALLOW and authorization.reason == "permitted")
                or (decision is Decision.REQUIRE_CONFIRMATION
                    and authorization.reason == "confirmed"))

    def after_execution(self, operation: Operation, policy: Requirements | None, success: bool) -> bool:
        return policy == BASIC or self._record(
            "post_execution", operation.name, "success" if success else "unconfirmed_outcome"
        )

    def authorize(self, operation: Operation | None, policy: Requirements | None,
                  confirm: Confirm | None = None) -> Authorization:
        """Only the current synchronous invocation can consume a response."""
        name = "unknown"
        try:
            if operation is None:
                self._record("denied", name, "unknown_command")
                return Authorization(Decision.DENY, "unknown_command")
            name = operation.name
            if (type(name) is not str or not re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]*", name)
                    or type(operation.description) is not str or not operation.description.strip()
                    or not operation.description.isprintable() or type(operation.arguments) is not str):
                self._record("denied", "other", "invalid_metadata")
                return Authorization(Decision.DENY, "invalid_metadata")
            result = self.evaluate(policy)
            if result.decision is Decision.DENY:
                self._record("denied", name, result.reason)
                return result
            if result.decision is Decision.ALLOW:
                return Authorization(Decision.ALLOW, "permitted", operation, policy)
            if result.decision is not Decision.REQUIRE_CONFIRMATION:
                raise ValueError
            if not self._record("confirmation_required", name, result.reason):
                return Authorization(Decision.DENY, "audit_unavailable")
            try:
                answer = confirm(operation) if confirm else None
            except (KeyboardInterrupt, Exception):
                answer = None
            if (type(answer) is not str or len(answer) > 32
                    or answer.strip(" \t").lower() not in ("yes", "y")):
                self._record("confirmation_rejected", name, "no_consent")
                return Authorization(Decision.DENY, "no_consent")
            # Recheck in case capabilities changed while waiting for a response.
            check = self.evaluate(policy)
            if check != result:
                self._record("denied", name, "policy_changed")
                return Authorization(Decision.DENY, "policy_changed")
            if not self._record("confirmation_accepted", name, "explicit_consent"):
                return Authorization(Decision.DENY, "audit_unavailable")
            return Authorization(Decision.ALLOW, "confirmed", operation, policy)
        except Exception:
            self._record("denied", name, "evaluation_failure")
            return Authorization(Decision.DENY, "evaluation_failure")
