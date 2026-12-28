"""profile_facts.py CHECKOUT NAME KIND -- what the profile NAME of the CHECKOUT says, for the tests' adapters (profile_facts, adapters.bash), as the package reads it: a line for
each value of KIND, and one, its words with tabs between, for `resume`, `install`, `account-paths` and `account-expiry`; none for what it does not say."""

import os
import sys

checkout, name, kind = sys.argv[1:]
sys.path.insert(0, checkout)

from agent_sandbox.core import profiles  # noqa: E402

c = profiles.contract_of(os.path.join(checkout, "profiles"), name, os.environ)
said = {"command": [c.command or c.name], "base": [c.base.path], "resume": ["\t".join(c.resume)], "install": ["\t".join(filter(None, c.recipe))], "account-paths": ["\t".join(c.accounts.files)],
        "account-expiry": ["\t".join(c.accounts.expiry or ())], "version": c.versions.known, "pin": [c.versions.pin], "versions-said": c.versions.said}[kind]
for x in filter(None, said):
    print(x)
