"""`asb --install AGENT[@VERSION] [--from FILE [--sha256 SUM]]` (#6; #504, Stage 3c): an agent, by asb,
on the host. The profile's resolver says which file its version is and what the file's SHA-256 must
be; the file is fetched, checked, unpacked as the profile's `[agent] install` says, and put in place:

    <state>/PROFILE/install/VERSION/   the version, whole or not there
    <state>/PROFILE/install/current    a link to the VERSION that launches run

A VERSION IS WHOLE OR NOT THERE, however this ends: it is made in a temporary directory beside its
place, and one rename puts it there. `current` moves last, to a version that is whole."""

from __future__ import annotations

import dataclasses
import os
import re
import shutil
import tempfile
from collections.abc import Callable, Mapping

from .. import core
from ..core import Refused, files, profiles, tilde
from ..core.contract import VERSION, Contract
from ..core.external import curl, host, profile
from ..core.terminal import confirmed, one_line, visible
from ..core.which import place, runs
from . import tarball

MOST = 4 << 30  # bytes of a download whose size the resolver does not state

_SHA256 = "[0-9a-f]{64}"
_ANSWER = re.compile(r"((?:https|file)://[^\t\n\0]*)\t(%s)(?:\t([0-9]{0,18}))?" % _SHA256)


@dataclasses.dataclass(frozen=True, slots=True)
class Given:
    """--from FILE, used in place of a download; and --sha256 SUM: checked against it, no resolver asked."""

    file: str
    sha256: str | None = None


@dataclasses.dataclass(frozen=True, slots=True)
class Source:
    """What the version is made from: the URL, or the FILE given in its place; its SHA256, which WHO gives;
    and its SIZE in bytes, None where nobody states it."""

    url: str
    sha256: str
    size: int | None = None
    file: str = ""
    who: str = "its resolver gives"


@dataclasses.dataclass(frozen=True, slots=True)
class Installer:
    """Who installs: asb called as INVOKED, with its profiles in PROFILES, and TOOLS, asb's own environment
    of tools ("": none); SAY says a message; CONSENT is asked before anything is fetched or made,
    None: --install is the user's word, and nothing is asked."""

    profiles: str
    invoked: str
    tools: str
    environ: Mapping[str, str]
    say: Callable[[str], None]
    consent: Callable[[str], bool] | None = None

    def install(self, word: str, given: Given | None = None) -> None:
        """WORD, `AGENT[@VERSION]`, installed and made current. Refused: 2, as nothing can be done, with
        nothing made, a no to the question among them; 1, for what failed."""
        if given and given.sha256 is not None and not re.fullmatch(_SHA256, given.sha256):
            raise Refused(2, "--sha256 '%s' is not a SHA-256: 64 lowercase hexadecimal digits" % given.sha256)
        if word.endswith("@"):
            raise Refused(2, "'%s' names no version after the @: %s --install AGENT[@VERSION]" % (word, self.invoked))
        name, _, asked = word.partition("@")
        c = self._recipe(name)
        version = self._version(c, asked)
        tested = "" if version in c.versions.known else " (untested with asb)"
        if given and not (os.path.isfile(given.file) and os.access(given.file, os.R_OK)):
            raise Refused(2, "--from %s is not a readable file" % given.file)
        if tested:
            self.say("%s %s is not in profile '%s''s versions table: it has not been tested with asb" % (c.name, version, c.name))
        root = self._root(c, version)
        there, binary = os.path.join(root, version), place(c)
        if os.path.isdir(there):
            if not runs(there, binary):
                raise Refused(2, "%s is there and has no executable %s; remove it, then run this again" % (there, binary))
            self._ask("make %s %s, installed already at %s (no download), %s's current version?" % (c.name, version, self._shown(there), c.name))
            done = "installed already at %s (%s)" % (self._shown(there, binary), given.file + " not used" if given else "no download")
        else:
            put(self._source(c, version, given), c, root, version, self.environ)
            done = "installed at " + self._shown(there, binary)
        try:
            make_current(root, version)
        except OSError as e:
            raise Refused(1, "%s %s is %s, but %s/current could not be pointed at it: %s" % (c.name, version, done, root, e.strerror)) from e
        self.say("%s %s is %s, and is now %s's current version%s" % (c.name, version, done, c.name, tested))

    def _recipe(self, word: str) -> Contract:
        """What the profile that WORD names says, which has a recipe and a resolver."""
        name = profiles.named(self.profiles, word)
        if name is None:
            raise Refused(2, "'%s' names no profile. Profiles available in %s: %s" % (word, self.profiles, " ".join(profiles.names(self.profiles)) or "(none)"))
        c = profiles.contract_of(self.profiles, name, self.environ)
        if c.refused:
            raise Refused(2, c.refused)
        if not c.recipe.kind:
            raise Refused(2, "profile '%s' has no install recipe ([agent] install in %s/agent-sandbox), so asb does not install its agent" % (name, c.directory))
        resolver = c.directory + "/resolve.sh"
        if not (os.path.isfile(resolver) and os.access(resolver, os.X_OK)):
            raise Refused(2, "profile '%s' has no resolver, an executable %s" % (name, resolver))
        return c

    def _version(self, c: Contract, asked: str) -> str:
        """The one ASKED for, or the profile's pin. What is wrong with its table is said here, and nowhere else."""
        for text in c.versions.said:
            core.msg(text)
        if not c.versions.known:
            raise Refused(2, "profile '%s' lists no versions in %s/versions" % (c.name, c.directory))
        if not asked and not c.versions.pin:
            raise Refused(2, "profile '%s' has no pinned version; name one of its versions: %s --install %s@VERSION (listed: %s)" % (
                c.name, self.invoked, c.name, " ".join(c.versions.known)))
        if asked and not VERSION.fullmatch(asked):
            raise Refused(2, "'%s' is not an exact version (1.2.3): %s --install %s@VERSION" % (asked, self.invoked, c.name))
        return asked or c.versions.pin

    def _root(self, c: Contract, version: str) -> str:
        """Where the profile's versions are; nothing is made through a link on the way to VERSION's place."""
        state = core.state_dir(self.environ)
        wrong = files.not_own(state, "%s/install/%s" % (c.name, version))
        if wrong:
            raise Refused(2, wrong + "; refusing to install through it")
        root = "%s/%s/install" % (state, c.name)
        if os.path.lexists(root + "/current") and not os.path.islink(root + "/current"):
            raise Refused(2, "%s/current is not a symlink; it names the version launches run. Remove it, then run this again" % root)
        return root

    def _source(self, c: Contract, version: str, given: Given | None) -> Source:
        """Where VERSION is to come from, said; and asked about."""
        what = "%s %s" % (c.name, version)
        if given and given.sha256 is not None:
            self.say("%s from %s, checked against the SHA-256 given (--sha256)" % (what, given.file))
            return Source("", given.sha256, file=given.file, who="given (--sha256)")
        platform = host.platform(self.environ)
        if self.consent:  # the resolver asks the vendor, over the network
            self.say("%s is not installed for agent-sandbox; looking up %s, its pinned version..." % (c.name, what))
        s = self._resolved(c, version, platform)
        size = "size not stated" if s.size is None else "%d MB" % ((s.size + 500000) // 1000000)
        site = re.match("https://([^/]+)", s.url)
        whence = site[1] if site else s.url
        self._ask("install %s (%s%s from %s)?" % (what, size, "," if s.size is None else "", whence))
        if given:
            self.say("%s for %s from %s, checked against the SHA-256 its resolver gives" % (what, platform, given.file))
            return dataclasses.replace(s, file=given.file)
        if not self.consent:
            self.say("downloading %s for %s%s from %s" % (what, platform, " (size not stated)" if s.size is None else ", %s," % size, whence))
        return s

    def _resolved(self, c: Contract, version: str, platform: str) -> Source:
        """The resolver's answer: one line, URL, SHA-256 and, where the vendor states it, the size, with tabs between."""
        env = dict(self.environ)
        own = self.tools + "/engine-bin"  # its gpg, which no sandbox's PATH has
        if self.tools and os.path.isdir(own):
            env["PATH"] = own + ":" + env.get("PATH", "")
        status, said = profile.resolved(env, c.directory, version, platform, env.get("AGENT_SANDBOX_INSTALL_BASE", ""))
        if status:
            raise Refused(1, "profile '%s''s resolver could not say which file is %s %s for %s (exit %d); nothing installed" % (c.name, c.name, version, platform, status))
        said = said.rstrip("\n")
        answer = _ANSWER.fullmatch(said)
        if not answer:
            raise Refused(1, "profile '%s''s resolver printed '%s', not URL<TAB>SHA256<TAB>SIZE; nothing installed" % (c.name, said))
        return Source(answer[1], answer[2], int(answer[3]) if answer[3] else None)

    def _ask(self, question: str) -> None:
        if self.consent and not self.consent(question):
            raise Refused(2)

    def _shown(self, *path: str) -> str:
        return tilde(os.path.join(*path), self.environ["HOME"])


def put(source: Source, c: Contract, root: str, version: str, environ: Mapping[str, str]) -> None:
    """VERSION of C's agent, from SOURCE, whole at ROOT/VERSION, which is not there yet. Refused (1): why it is
    not; nothing of it stays."""
    at = root  # what a failure is of that names no file itself: a write's
    try:
        os.makedirs(root, exist_ok=True)
        # a failure to remove it is no failure to install: no reader takes its name for a version
        with tempfile.TemporaryDirectory(prefix=".%s." % version, dir=root, ignore_cleanup_errors=True) as at:
            download, tree = at + "/download", at + "/tree"
            _fetch(source, download, environ)
            _check(source, download)
            if c.recipe.path:
                tarball.unpack(download, tree, c.recipe.path)
            else:
                os.mkdir(tree)
                os.rename(download, os.path.join(tree, place(c)))
                os.chmod(os.path.join(tree, place(c)), 0o755)
            if not runs(tree, place(c)):  # by the umask, or a file system that runs nothing
                raise Refused(1, "%s cannot be run where it is unpacked, in %s; nothing installed" % (place(c), root))
            try:
                os.rename(tree, os.path.join(root, version))
            except OSError as e:
                raise Refused(1, "could not rename the version into place at %s/%s: %s; nothing installed" % (root, version, e.strerror)) from e
    except tarball.Bad as e:
        raise Refused(1, "%s; nothing installed" % visible(one_line(str(e)))) from e  # it has the vendor's names
    except OSError as e:
        raise Refused(1, "%s: %s; nothing installed" % (e.filename2 or e.filename or at, e.strerror or e)) from e


def _fetch(source: Source, to: str, environ: Mapping[str, str]) -> None:
    if source.file:
        shutil.copyfile(source.file, to)
        return
    try:
        # (0 is no bound to curl)
        status = curl.fetch(source.url, to, MOST if source.size is None else max(source.size, 1), environ)
    except FileNotFoundError as e:
        raise Refused(1, "there is no curl on PATH to download %s with; nothing installed" % source.url) from e
    if status:
        raise Refused(1, "the download of %s failed (curl exit %d); nothing installed" % (source.url, status))


def _check(source: Source, download: str) -> None:
    """Refused (1), unless DOWNLOAD has the size and the SHA-256 that SOURCE says."""
    what = source.file or source.url
    size, sha256 = os.path.getsize(download), core.sha256_file(download)
    if source.size not in (None, size):
        raise Refused(1, "%s is %d bytes, not the %d its resolver states; nothing installed" % (what, size, source.size))
    if sha256 != source.sha256:
        raise Refused(1, "the SHA-256 of %s is %s, not the %s %s; nothing installed" % (what, sha256, source.sha256, source.who))


def make_current(root: str, version: str) -> None:
    """ROOT/current, a link to VERSION beside it, in place of the one there: by one rename, of a link that is
    made in a directory of its own, so that nothing left there stands in the way."""
    with tempfile.TemporaryDirectory(prefix=".current.", dir=root, ignore_cleanup_errors=True) as d:
        os.symlink(version, d + "/current")
        os.replace(d + "/current", root + "/current")


def main(argv: list[str], environ: Mapping[str, str]) -> int:
    """`install PROFILES INVOKED TOOLS AGENT[@VERSION] [FILE [SUM]]`, --install.
    PROFILES, the profiles' directory; INVOKED, the name asb was called by; TOOLS, asb's tools environment in use, or empty."""
    _, directory, invoked, tools, word, *given = argv
    return _done(Installer(directory, invoked, tools, environ, lambda text: core.msg("--install: " + text)), word, Given(*given) if given else None)


def offer(directory: str, invoked: str, tools: str, name: str, environ: Mapping[str, str]) -> int:
    """The agent of the profile NAME, not installed, for a launch at a terminal: asked first, and its messages the launch's own."""
    return _done(Installer(directory, invoked, tools, environ, core.msg, confirmed), name)


def _done(installer: Installer, word: str, given: Given | None = None) -> int:
    with core.tidied():
        try:
            installer.install(word, given)
        except Refused as e:
            for m in e.messages:
                installer.say(m)
            return e.status
    return 0
