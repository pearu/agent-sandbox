"""The file's [conda] base as the launches of a model's roles take it (init/envs.conda_base,
#432; the engine's own reading of it until T95): which line holds for each role, and when two
bases refuse a bare name. The engine is stood in for: its `conda` query's mode is the value,
and `host` for one that is no base, as a host with conda answers."""

import types

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.document import Document
from agent_sandbox.init import envs

ROLES = "[conda:implementer-*]\nprefix = {envpath}\n[conda:reviewer-*]\nprefix = {envpath}\n"


def base(text, name="dev", heads=("conda:implementer-*]", "conda:reviewer-*]"), shared=False, file_prefix=""):
    """(what envs.conda_base answers for the roles implementer-1 and reviewer-1, the values asked)."""
    asked = []

    def ask(q, v, quiet=False):
        assert q == "conda" and quiet
        asked.append(v)
        return 0, [v if v in ("host", "sandbox") else "host", "", "", "", "", ""]

    tpl = types.SimpleNamespace(heads=["[" + h for h in heads], roles=["implementer", "reviewer"], given=set(),
                                count={"implementer": 1, "reviewer": 1}, kind={"implementer": "multi", "reviewer": "multi"})
    run = types.SimpleNamespace(tpl=tpl, engine=types.SimpleNamespace(ask=ask), model="/m/roles")
    g = types.SimpleNamespace(name=name, shared=shared, file_prefix=file_prefix)
    return envs.conda_base(run, g, Document.parse(text), text), asked


CALL = ["implementer-1", "reviewer-1"]


@pytest.mark.parametrize("text, want", [
    ("", ""),
    ("[conda]\nbase = sandbox\n", "sandbox"),
    ("[conda]\nbase = sandbox\nbase = host\n", "host"),
    # a role's own section over the file's, wherever in the file it is
    ("[conda:*-1]\nbase = host\n[conda]\nbase = sandbox\n", "host"),
    ("[conda:other]\nbase = host\n", ""),
])
def test_one_base_for_every_role_is_the_line_that_holds_and_the_engine_is_not_asked(text, want):
    assert base(text) == ((want, CALL), [])


def test_two_bases_for_a_bare_name_refuse_it_naming_the_roles_and_the_lines():
    text = "[conda]\n\tbase = sandbox # c\n[conda:gh-*]\nbase = host\n[conda:reviewer-*]\n\tbase = host\n"
    for shared, flag in ((False, "--env"), (True, "--shared-env")):
        with pytest.raises(Refused) as e:
            base(text, shared=shared)
        assert e.value.status == 2
        assert e.value.messages == (
            "--init: %s dev: .agent-sandbox gives the roles of model 'roles' two conda bases -- sandbox for implementer-1, host for reviewer-1 -- "
            "and one name cannot name one environment under both; nothing was written -- give the environment by its path, %s PATH, or make the base "
            "lines agree. The [conda] base lines:" % (flag, flag),)
        assert e.value.body == "    line 2, in [conda]: base = sandbox\n    line 6, in [conda:reviewer-*]: base = host\n"


@pytest.mark.parametrize("over", [{"name": "/envs/dev"}, {"file_prefix": "/envs/dev"}])
def test_two_bases_for_a_path_or_the_files_own_environment_take_none(over):
    assert base("[conda]\nbase = sandbox\n[conda:reviewer-*]\nbase = host\n", **over)[0] == ("", CALL)


def test_two_values_that_come_to_one_base_are_one():
    # `hots` is no base: the engine ignores it, and its own answer is host here
    assert base("[conda]\nbase = hots\n[conda:reviewer-*]\nbase = host\n") == (("hots", CALL), ["hots", "host"])


def test_a_model_with_no_conda_section_takes_the_files_own_line():
    assert base("[conda]\nbase = host\n[conda:*-1]\nbase = sandbox\n", heads=()) == (("host", []), [])
