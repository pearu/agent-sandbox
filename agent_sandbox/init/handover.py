"""What the engine hands over to --init (_as_init_py): its flags, parsed and refused in the
engine (cli), as explicit arguments, and the engine's own path and the command as typed.

    init --engine PATH --invoked NAME --models-dir DIR --model MODEL --env ENV --shared 0|1 --gpu enable|disable|
         --env-dir DIR --env-dir-set 0|1 --conda-base BASE --conda-base-set 0|1 -- [ROLE=N...]
"""

from dataclasses import dataclass, field

_FLAGS = {"--engine": "engine", "--invoked": "invoked", "--models-dir": "models_dir", "--model": "model", "--env": "env",
          "--shared": "shared", "--gpu": "gpu", "--env-dir": "envdir", "--env-dir-set": "envdir_set",
          "--conda-base": "cbase", "--conda-base-set": "cbase_set"}


@dataclass
class Handover:
    engine: str = ""
    invoked: str = "agent-sandbox"
    models_dir: str = ""
    model: str = ""
    env: str = ""
    shared: bool = False
    gpu: str = ""
    envdir: str = ""
    envdir_set: bool = False
    cbase: str = ""
    cbase_set: bool = False
    counts: list = field(default_factory=list)

    @classmethod
    def parse(cls, argv):
        h, i = cls(), 0
        while i < len(argv):
            a = argv[i]
            if a == "--":
                h.counts = list(argv[i + 1:])
                break
            if a not in _FLAGS or i + 1 >= len(argv):
                raise ValueError("init: unknown hand-over argument %r" % a)
            name, v = _FLAGS[a], argv[i + 1]
            setattr(h, name, v == "1" if name in ("shared", "envdir_set", "cbase_set") else v)
            i += 2
        return h
