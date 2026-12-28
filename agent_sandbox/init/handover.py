"""What the engine hands over to --init (_as_init_py): its flags, parsed and refused in the
engine (cli), as explicit arguments, and the engine's own path and the command as typed.

    init --engine PATH --invoked NAME --slug SLUG --profiles DIR --models-dir DIR --model MODEL --env ENV --shared 0|1 --gpu enable|disable|
         --env-dir DIR --env-dir-set 0|1 --conda-base BASE --conda-base-set 0|1 --no-env 0|1 -- [ROLE=N...]
"""

from __future__ import annotations

from dataclasses import dataclass, field

_BOOLS = {"shared", "envdir_set", "cbase_set", "no_env"}
_FLAGS = {"--engine": "engine", "--invoked": "invoked", "--slug": "slug", "--profiles": "profiles", "--models-dir": "models_dir", "--model": "model", "--env": "env",
          "--shared": "shared", "--gpu": "gpu", "--env-dir": "envdir", "--env-dir-set": "envdir_set",
          "--conda-base": "cbase", "--conda-base-set": "cbase_set", "--no-env": "no_env"}


@dataclass
class Handover:
    engine: str = ""
    invoked: str = "agent-sandbox"
    slug: str = ""  # the project's name in the state directory, by the engine, which makes the stores
    profiles: str = ""  # the profiles' directory
    models_dir: str = ""
    model: str = ""
    env: str = ""
    shared: bool = False
    gpu: str = ""
    envdir: str = ""
    envdir_set: bool = False
    cbase: str = ""
    cbase_set: bool = False
    no_env: bool = False  # --no-env: no default environment for a first --init (T77)
    counts: list[str] = field(default_factory=list)

    @classmethod
    def parse(cls, argv: list[str]) -> Handover:
        h, it = cls(), iter(argv)
        for a in it:
            if a == "--":
                h.counts = list(it)
                break
            name, v = _FLAGS.get(a), next(it, None)
            if name is None or v is None:
                raise ValueError("init: unknown hand-over argument %r" % a)
            setattr(h, name, v == "1" if name in _BOOLS else v)
        return h
