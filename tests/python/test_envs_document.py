"""envs' readers on the document (T80, T66's A.3(a)): the file as Run._read parsed it,
read by section name and item, as the launch's parser reads it -- no text scanned again.
Each behaviour change against main eb291323 is pinned here, by reader:
  R1 _from_file: a header is the parser's (` [x]`, `[ x ]`, `\\v[x]`, a CR inside: one;
     `[x]junk`: none); a key and a value are the parser's (`pre fix`, a value with a blank
     inside); a model's sections are those its role patterns own, by name -- a
     hand-written one too, in any model's region or none -- and an unsuffixed [conda] is
     no model's, in its region or not;
  R3 _conda_instances: `[conda:x-1]junk` is no section; `[ conda : x-1 ]` is one;
  R4 record_base's `base` items: `\\vbase` and `ba se` are base lines, a CR inside a
     header is read as bash reads it.
R2 env_dirs and _default's "ran here before" change nothing: pinned as they are."""

import os
import pathlib

import pytest

from agent_sandbox.core import Refused
from agent_sandbox.core.document import Document
from agent_sandbox.init import envs
from agent_sandbox.init.template import Template
from conftest import ROOT

PROJ = pathlib.Path("/p/proj")
ENV = "/E/envs/dev"
# a numbered clone's own environment: the lines that tell the environment is the project's own
OWN = "[conda:implementer-1]\nprefix = .asb/impl/1/.env\n"
MARK = "# ---- written by asb --init roles ----\n"


class _Engine:
    """No conda: the engine knows no name (conda-names)."""

    def ask(self, *a, **k):
        return 1, []


def _tpl(model):
    return os.path.join(ROOT, "models", model, "agent-sandbox")


def _from_file(text, model="roles"):
    return envs._from_file(_Engine(), PROJ, model, str(PROJ), _tpl(model), Document.parse(text))


def _instances(text):
    tpl = Template("roles", _tpl("roles"), False)
    tpl.parse()
    tpl.counts([])
    return envs._conda_instances(tpl, Document.parse(text))


# ---- R1: the environment of a re-run, from the sections the model owns ------------------

@pytest.mark.parametrize("head", [
    "[conda:implementer-*]",
    " [conda:implementer-*]",          # a blank before: main's reader stripped tabs only
    "[ conda : implementer-* ]",       # blanks inside: main kept them in the name
    "\v[conda:implementer-*]\f",       # a vertical tab, a form feed
    "[conda\r:implementer-*]",         # a CR inside, gone as bash's ${x//[[:space:]]/}
])
def test_a_header_the_parser_reads_gives_the_environment(head):
    assert _from_file(MARK + OWN + head + "\nprefix = %s\n" % ENV) == [(ENV, ENV, False)]


@pytest.mark.parametrize("head", ["[conda:implementer-*]x", "[conda:implementer-*] junk"])
def test_a_header_with_text_after_it_is_no_header_and_gives_none(head):
    # main read it as [conda:implementer-*]; the launch reads an item of the section above
    assert _from_file(MARK + OWN + "[sandbox:implementer-*]\n" + head + "\nprefix = %s\n" % ENV) == []


def test_a_key_and_a_value_are_the_parsers():
    # `pre fix` is the key prefix to the launch (_as_dotfile_kv squashes its blanks); main
    # read no prefix there, so no environment; the lines naming it now tell its kind or not
    assert _from_file(MARK + OWN + "[conda:implementer-*]\npre fix = %s\n" % ENV) == [(ENV, ENV, False)]
    with pytest.raises(Refused) as e:
        _from_file(MARK + "[conda:implementer-*]\nprefix = /a b\n")
    assert e.value.status == 2 and "name the environment /a b," in e.value.messages[0]


def test_a_hand_written_section_the_model_owns_is_its_own_with_no_mark():
    assert _from_file(OWN + "[conda:implementer-*]\nprefix = %s\n" % ENV) == [(ENV, ENV, False)]


def test_a_section_is_the_models_by_its_name_not_by_the_region_it_is_in():
    text = MARK + OWN + "# ---- added by asb --init github ----\n[conda:implementer-*]\nprefix = %s\n" % ENV
    assert _from_file(text, "roles") == [(ENV, ENV, False)]
    assert _from_file(text, "github") == []  # main: github's, in its region (and shared)


def test_an_unsuffixed_conda_section_is_no_models_in_its_region_or_not():
    assert _from_file(MARK + OWN + "[conda]\nprefix = %s\n" % ENV) == []
    assert _from_file(MARK + OWN + "[conda:default]\nprefix = %s\n" % ENV) == []  # the unnamed role's


def test_no_env_record_is_no_prefix_and_no_file_is_none():
    assert _from_file(envs.NO_ENV_RECORD) == []
    assert envs._from_file(_Engine(), PROJ, "roles", str(PROJ), _tpl("roles"), Document.new()) == []


def test_the_refusals_and_their_lines_stand():
    with pytest.raises(Refused) as e:
        _from_file(MARK + "[conda:planner-*]\nprefix = ~/envs/x\n")
    assert e.value.status == 2 and "line 3: prefix = ~/envs/x" in e.value.body
    with pytest.raises(Refused) as e:
        _from_file(MARK + "[conda:planner-*]\nprefix = /a\n[conda:reviewer-*]\n  prefix  =  /b \n")
    assert e.value.status == 2 and "name 2 environments" in e.value.messages[0]
    assert e.value.body == "    line 3: prefix = /a\n    line 5: prefix = /b\n"


def test_the_name_is_read_from_a_line_the_parser_reads_its_blanks_around_gone():
    # the {env} the template's comment names, read from the item as written, an indented
    # one too: main kept its leading blanks and read no name; a path names itself here
    line = "  prefix = %s  # the development environment, ./dev: main's build, the user's to activate on the host" % "/p/proj/dev"
    assert _from_file(OWN + "[conda:implementer-*]\n" + line + "\n") == [("./dev", "/p/proj/dev", False)]


# ---- R3: the numbered instances the file has a [conda:ROLE-N] section of -----------------

def test_the_instances_are_the_conda_sections_by_name():
    text = "[conda:implementer-2]\n[conda:implementer-3]junk\n[ conda : implementer-4 ]\n# [conda:implementer-5]\n[conda:implementer-x]\n"
    got = _instances(text)
    assert [x for x in got if x.startswith("implementer-")] == ["implementer-1", "implementer-2", "implementer-4"]


# ---- R4: the base items, for record_base's refusal ---------------------------------------

def test_the_base_items_are_the_parsers():
    doc = Document.parse("[conda]\n\vbase = host\n[conda:x-*]\nba se = sandbox\n[conda\r:y]\nbase = host\n[connect:x-*]\nbase = host\n")
    assert envs._base_items(doc) == [
        ("*", "host", "line 2, in [conda]: base = host"),
        ("x-*", "sandbox", "line 4, in [conda:x-*]: ba se = sandbox"),
        ("y", "host", "line 6, in [conda:y]: base = host"),
    ]


# ---- R2 and _default: as on main ---------------------------------------------------------

def test_env_dirs_reads_the_items_and_the_commented_out_lines_whatever_their_section():
    from types import SimpleNamespace
    tpl = Template("roles", _tpl("roles"), False)
    run = SimpleNamespace(h=SimpleNamespace(envdir_set=False, envdir=""), tpl=tpl, model="roles", proj=PROJ)
    doc = Document.parse("[x]\n# prefix = .asb/impl/2/_b\nprefix = .asb/impl/1/_a\nprefix = .asb/impl/1/_c\n# lead\n\n# prefix = .asb/impl/3/_d\n[y]\n")
    d = envs.env_dirs(run, doc, False)
    assert d.of == {"implementer-1": "_a", "implementer-2": "_b", "implementer-3": "_d"}


def test_default_ran_here_before_by_a_section_it_owns_or_by_its_mark():
    from types import SimpleNamespace
    h = SimpleNamespace(no_env=False, cbase_set=False, model="roles")
    tp = _tpl("roles")
    assert envs._default(h, {}, Document.parse("[sandbox:other]\n"), tp, PROJ) == "proj-dev"
    assert envs._default(h, {}, Document.parse("[sandbox:implementer-*]\n"), tp, PROJ) == ""
    assert envs._default(h, {}, Document.parse("[x:default]\n[y]\n" + MARK.replace("roles", "/a/b/roles")), tp, PROJ) == ""


def test_envs_reads_the_file_as_the_document_only():
    # no reader of envs scans the file's text again: no run.dftext, no core.lines, no
    # Document.text() (the writer's), no syntax.section_lines
    import ast
    tree = ast.parse(open(envs.__file__).read())
    names = [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)]
    assert "dftext" not in names and "section_lines" not in names
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and (n.func.attr == "text" and not n.args or ast.unparse(n.func) == "core.lines")]
