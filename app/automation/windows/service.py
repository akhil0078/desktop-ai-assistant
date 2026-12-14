"""Side-effect-free preparation and final target checks."""
from dataclasses import dataclass, field

from app.security.permissions import Operation
from . import resolver
from .models import Application, LaunchPlan
from .registry import lookup


@dataclass(frozen=True)
class LaunchOperation(Operation):
    plan: LaunchPlan = field(repr=False)


def prepare(app: Application, argument: str) -> LaunchOperation | None:
    plan = resolver.resolve(app)
    if type(plan) is not LaunchPlan or plan.key != app.key:
        return None
    return LaunchOperation("open_" + app.key, app.preview, argument, plan)


def unchanged(operation: LaunchOperation, original: LaunchOperation,
              definition: Application, argument: str) -> bool:
    app = lookup(argument)
    return (app == definition and operation == original
            and prepare(app, argument) == original and operation == original)
