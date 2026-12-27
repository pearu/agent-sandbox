"""profile_facts.py CHECKOUT NAME KIND -- what the profile NAME of the CHECKOUT says, for the tests' adapters (profile_facts, adapters.bash), as the package reads it: a line for
each value of KIND, and one, its words with tabs between, for `resume`, `install`, `account-paths` and `account-expiry`; none for what it does not say."""

import os
import sys

checkout, name, kind = sys.argv[1:]
sys.path.insert(0, checkout)

from agent_sandbox.core import profiles  # noqa: E402

c = profiles.contract_of(os.path.join(checkout, "profiles"), name, os.environ)
said = {"command": [c.command or c.name], "base": [c.base], "resume": ["\t".join(c.resume)], "install": ["\t".join(c.install)], "account-paths": ["\t".join(c.account_paths)],
        "account-expiry": ["\t".join(c.account_expiry or ())], "version": c.versions, "pin": [c.pin], "versions-said": c.versions_said}[kind]
for x in filter(None, said):
    print(x)
