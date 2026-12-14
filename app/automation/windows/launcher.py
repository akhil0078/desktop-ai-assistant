"""Private OS boundary. Consume the router's grant before process creation."""
import subprocess

from .models import Outcome


def _launch(grant) -> Outcome:
    from app.core.commands import _consume_launch

    plan = _consume_launch(grant)
    if plan is None:
        return Outcome.FAILED
    try:
        target = str(plan.executable)
        root = str(plan.windows)
        env = {"SystemRoot": root, "WINDIR": root, "SystemDrive": plan.windows.drive,
               "PATH": str(plan.system)}
        child = subprocess.Popen(
            [target], executable=target, shell=False, cwd=str(plan.system), env=env,
            close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if type(child.pid) is int and child.pid > 0:
            return Outcome.ACCEPTED
    except OSError:
        return Outcome.FAILED
    except (Exception, KeyboardInterrupt):
        pass
    return Outcome.UNCERTAIN
