"""profile_facts.py CHECKOUT NAME KIND -- what the profile NAME of the CHECKOUT says, for the tests' adapters (profile_facts, adapters.bash), as the package reads it: a line for
each value of KIND, and one, its words with tabs between, for `resume`, `install`, `account-paths`, `hide` and `account-expiry`; none for what it does not say. `slug:PATH` is its name for the project at PATH. A KIND that is a variable of the engine's
contract, profile_*, is the values that a launch hands it there, for the project it is run in."""

import os
import sys

checkout, name, kind = sys.argv[1:]
sys.path.insert(0, checkout)

from agent_sandbox.core import profiles  # noqa: E402
from agent_sandbox.core.module import module  # noqa: E402
from agent_sandbox.launch import names  # noqa: E402

c = profiles.contract_of(os.path.join(checkout, "profiles"), name, os.environ)
if kind.startswith("slug:"):
    sys.exit(print(module(c).slug(kind[5:])))
if "profile_" in kind:
    slug = lambda path: module(c).slug(path or os.getcwd())  # noqa: E731
    for _, name, value in names.of_contract(c, slug):
        if name.removeprefix("=") == kind:
            print(value)
    sys.exit()
said = {"command": [c.command or c.name], "base": [c.base.path], "base-env": [c.base.variable], "resume": ["\t".join(c.resume)], "install": ["\t".join(filter(None, c.recipe))], "account-paths": ["\t".join(c.accounts.files)],
        "hide": ["\t".join(c.hide)], "allow": c.allow,
        "account-expiry": ["\t".join(c.accounts.expiry or ())], "version": c.versions.known, "pin": [c.versions.pin], "versions-said": c.versions.said, "said": (*c.said, c.refused)}[kind]
for x in filter(None, said):
    print(x)
