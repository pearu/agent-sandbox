"""An account of an agent's (#355): a directory of its own, <state>/PROFILE/accounts/NAME/, which stands
in the place of the agent's base for the roles on it, and is its login's one home. Nothing is made there, or bound, through a link."""

from __future__ import annotations

import os

from . import Refused, files
from .contract import Contract
from .policy import account_name_ok

OWN = "%s; an account is a directory of its own, its login's one home"


def place(profile: str, name: str) -> str:
    """Where the account NAME of PROFILE is, in the state directory."""
    return os.path.join(profile, "accounts", name)


def directory(c: Contract, name: str, state: str, whence: str, invoked: str) -> str:
    """That of the account NAME of the agent of C, for a launch to bind. Refused: why it cannot be, WHENCE it was named, and
    what to do."""
    what, d = "the account '%s' (%s): " % (name, whence), os.path.join(state, place(c.name, name))
    if not c.accounts.files:
        raise Refused(1, what + "profile '%s' says nothing of which of its agent's files are an account's ([agent] account-paths), so it has no accounts; "
                      "run it on its base: --account -" % c.name)
    if not account_name_ok(name):
        raise Refused(1, what + "that is not an account name")
    wrong = files.not_own(state, place(c.name, name))
    if wrong:
        raise Refused(1, what + OWN % wrong)
    if not os.path.isdir(d):
        raise Refused(1, what + "there is no %s for the agent %s: log it in with %s --agent %s --account %s --login" % (d, c.name, invoked, c.name, name))
    return os.path.realpath(d)
