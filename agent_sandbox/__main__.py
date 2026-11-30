"""Run the package by its path, isolated:

    ENV/bin/python3 -I PATH/agent_sandbox/__main__.py self-check

Under -I the script's directory is not put on sys.path, and the package is not installed
in the environment, so it is loaded from the directory this file is in, and from nothing
beside it. `python -m agent_sandbox`, with the package on sys.path, works too.
"""

import sys


def _package():
    if __package__:
        return sys.modules[__package__]
    import importlib.util
    import os

    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "agent_sandbox", os.path.join(here, "__init__.py"), submodule_search_locations=[here]
    )
    pkg = importlib.util.module_from_spec(spec)
    sys.modules["agent_sandbox"] = pkg
    spec.loader.exec_module(pkg)
    return pkg


def main(argv):
    if argv != ["self-check"]:
        sys.stderr.write("usage: python3 -I agent_sandbox/__main__.py self-check\n")
        return 2
    return _package().self_check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
