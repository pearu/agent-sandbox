"""The one place the package runs an external program (#504, the user's ruling for T65): a
better architecture than a direct translation of the engine's command lines, adopted at
each step of moving bash to Python.

Each module here is named for what the code needs of a tool, not for the tool's flags:
`git` (a project's top level, a path tracked, a shared clone, an identity setting) and
`conda` (an environment cloned), over `process.run`, the one runner. Swapping a tool --
git for pygit2 or dulwich, conda for micromamba -- changes the module that wraps it and
nothing else. A tool's own messages reach stderr as they come; a function returns what
its caller needs (a path, a truth, a status), never a process."""
