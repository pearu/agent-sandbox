"""The claude profile's file formats: what profile.sh needs read or written in Claude
Code's own JSON, one subcommand each.

    profile.py config-view SOURCE VIEW --project DIR
    profile.py history-view SOURCE VIEW --project DIR
    profile.py trust-recorded FILE DIR...
    profile.py mark-trust FILE DIR...
    profile.py merge-settings --ours JSON --user VALUE --out FILE
    profile.py forget-profile FILE
    profile.py serve-result FILE

Beside profile.sh, which keeps the hooks. Each subcommand does one thing and exits
nonzero, saying why on stderr, when it cannot; what a launch then does -- refuse, or
keep the user's own settings -- is the hook's.
"""

import json
import os
import stat
import sys
import tempfile


def _load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def config_view(source, view, project):
    """The config file a seeding mode reads: every top-level key and, of the
    per-project entries, only PROJECT's. A missing or unreadable SOURCE is an empty
    config, so a seed from it still parses. VIEW is created, never overwritten, 0600."""
    try:
        native = _load_json(source)
    except (OSError, ValueError):
        native = {}
    if not isinstance(native, dict):
        native = {}
    out = {k: v for k, v in native.items() if k != "projects"}
    projects = native.get("projects")
    out["projects"] = (
        {project: projects[project]}
        if isinstance(projects, dict) and project in projects
        else {}
    )
    fd = os.open(view, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(out, fh)
    return 0


def history_view(source, view, project):
    """The prompt history a seeding mode reads: the records of PROJECT only.

    MATCH THE FIELD, NOT THE BYTES. This was a fixed-string grep, and `grep -F` matches
    the path ANYWHERE on a line, in any field, at any nesting depth: a record of
    another project reached this one as soon as it quoted or nested the target path
    (leak study row 4, #73). A line that does not parse is dropped, not passed: too few
    lines is the safe direction. A missing SOURCE is an empty history."""
    fd = os.open(view, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        try:
            fh = open(source, encoding="utf-8")
        except OSError:
            return 0
        with fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict) and rec.get("project") == project:
                    out.write(line if line.endswith("\n") else line + "\n")
    return 0


def trust_recorded(path, dirs):
    """Exit 0 when the config FILE records each of DIRS as trusted, else 1, printing
    `yes` or `no` for each, a line each, in order. An unreadable FILE records none."""
    try:
        data = _load_json(path)
    except (OSError, ValueError):
        data = None
    projects = data.get("projects") if isinstance(data, dict) else None
    entries = [projects.get(d) if isinstance(projects, dict) else None for d in dirs]
    recorded = [isinstance(e, dict) and bool(e.get("hasTrustDialogAccepted")) for e in entries]
    if all(recorded):
        return 0
    print("\n".join("yes" if r else "no" for r in recorded))
    return 1


def mark_trust(path, dirs):
    """Record each of DIRS as trusted in the config FILE, in one write, IN PLACE: the
    file is bind-mounted into a running launch, and a rename would leave the launch on
    the old one."""
    try:
        data = _load_json(path)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    projects = data.setdefault("projects", {})
    if not isinstance(projects, dict):
        projects = data["projects"] = {}
    for d in dirs:
        entry = projects.setdefault(d, {})
        if not isinstance(entry, dict):
            entry = projects[d] = {}
        entry["hasTrustDialogAccepted"] = True
    with open(path, "r+", encoding="utf-8") as fh:
        fh.seek(0)
        json.dump(data, fh)
        fh.truncate()
    return 0


def forget_profile(path):
    """Set oauthAccount.profileFetchedAt to 0 in the config FILE, so Claude Code
    refetches the account's profile -- the block /status reads the organisation from --
    at its next run (#355). A missing FILE, one with no oauthAccount block, or a block
    with no profileFetchedAt (or 0 already), is left as it is; a top-level
    profileFetchedAt is not Claude Code's and is not touched. Written to a temporary
    file beside it, with its mode, and renamed over it: this runs before the launch
    binds the file, so no running sandbox holds the old one."""
    try:
        data = _load_json(path)
    except FileNotFoundError:
        return 0
    except ValueError as exc:
        print(f"forget-profile: {path}: not JSON, left as it is: {exc}", file=sys.stderr)
        return 1
    account = data.get("oauthAccount") if isinstance(data, dict) else None
    if not isinstance(account, dict) or account.get("profileFetchedAt", 0) == 0:
        return 0
    account["profileFetchedAt"] = 0
    mode = stat.S_IMODE(os.stat(path).st_mode)
    fd, tmp = tempfile.mkstemp(prefix=".forget-profile.", dir=os.path.dirname(os.path.abspath(path)))
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
    return 0


# Claude Code's settings keys for automatic compaction (#438): all of it, or only idle.
_COMPACT_KEYS = ("autoCompactEnabled", "idleCompaction")


def merge_settings(ours, user, out):
    """The user's --settings (a path or inline JSON) with OUR hook entries appended,
    written to OUT.

    There is nothing to resolve: our contribution is hook entries, appended per event
    after theirs -- hook entries merge across settings levels, so a per-event union is
    what Claude Code itself does with two sources -- and the engine's own two
    permission rules (reading the briefing directory, writing the summary line) and
    the dot-file's [permissions] rules, permissions.allow entries, appended after
    theirs the same way (their deny and ask rules stand: Claude Code ranks them over
    allow) -- and our statusLine only when theirs has none: a status line of their own
    wins (#287) -- and our compaction key (a role's auto-compact, #438:
    autoCompactEnabled or idleCompaction) only when theirs sets neither of the two: a
    user who passes their own autoCompactEnabled or idleCompaction still decides how the
    session compacts, whichever of the two ours would have been -- and our skillOverrides
    entries (a role's `"auto-mode-setup": "off"`) into their skillOverrides object, per
    key: their other overrides are kept, an entry of theirs for the same key decides it
    (`auto-mode-setup-kept` is printed), and a skillOverrides that is not an object is
    left as it is with none of ours added (`skills-skipped`). Nothing else of theirs
    is read, rewritten or merged. A hooks shape we
    do not recognise is refused rather than coerced (list() of a dict would replace
    their data with its keys). A permissions that is not an object, or an allow that
    is not an array, is left exactly as it is and none of our rules is added: the
    hooks still go in, and `permissions-skipped` is printed so the shell can say the
    agent will ask. Prints `hooks-disabled` when their settings switch every hook
    off, so the hook can say the briefing will not arrive, and `compact-kept` when
    ours carried a compaction key that theirs displaced, so the shell can say the
    role's auto-compact is not added."""
    try:
        text = user.strip()
        if text.startswith("{"):
            theirs = json.loads(text)
        else:
            theirs = _load_json(os.path.expanduser(text))
        mine = json.loads(ours)
    except (OSError, ValueError) as exc:
        print(f"cannot read --settings: {exc}", file=sys.stderr)
        return 1
    if not isinstance(theirs, dict):
        print("refusing to merge --settings, leaving yours untouched: top level is not an object", file=sys.stderr)
        return 1
    hooks = theirs.get("hooks", {})
    if not isinstance(hooks, dict):
        print("refusing to merge --settings, leaving yours untouched: hooks is not an object", file=sys.stderr)
        return 1
    hooks = dict(hooks)
    for event, entries in mine["hooks"].items():
        existing = hooks.get(event, [])
        if not isinstance(existing, list):
            print(f"refusing to merge --settings, leaving yours untouched: hooks.{event} is not an array", file=sys.stderr)
            return 1
        # Order is cosmetic, not precedence: matching hooks run in parallel and these
        # events are context-only. Theirs reads first because it is theirs.
        hooks[event] = existing + entries
    merged = dict(theirs)
    merged["hooks"] = hooks
    if "statusLine" in mine and "statusLine" not in theirs:
        merged["statusLine"] = mine["statusLine"]
    compact_kept = any(k in theirs for k in _COMPACT_KEYS) and any(k in mine for k in _COMPACT_KEYS)
    if not any(k in theirs for k in _COMPACT_KEYS):
        merged.update((k, mine[k]) for k in _COMPACT_KEYS if k in mine)
    skills_kept = skills_skipped = False
    our_skills = mine.get("skillOverrides", {})
    if our_skills:
        their_skills = theirs.get("skillOverrides", {})
        if not isinstance(their_skills, dict):
            # Theirs stays as it was, as a permissions that is not an object does.
            skills_skipped = True
        else:
            # Per key, into their object: their other overrides are kept, and an entry
            # of theirs for one of our keys decides it.
            skills_kept = any(k in their_skills for k in our_skills)
            merged["skillOverrides"] = {**their_skills, **{k: v for k, v in our_skills.items() if k not in their_skills}}
    rules = mine.get("permissions", {}).get("allow", [])
    skipped = False
    if rules:
        perms = theirs.get("permissions", {})
        allow = perms.get("allow", []) if isinstance(perms, dict) else None
        if not isinstance(allow, list):
            # Not ours to coerce, and not worth the briefing: their value stays as it
            # was, no rule of ours is added, and the shell says the agent will ask.
            skipped = True
        else:
            perms = dict(perms)
            perms["allow"] = allow + [r for r in rules if r not in allow]
            merged["permissions"] = perms
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(merged, fh, indent=2)
    if merged.get("disableAllHooks"):
        print("hooks-disabled")
    if skipped:
        print("permissions-skipped")
    if compact_kept:
        print("compact-kept")
    if skills_kept:
        print("auto-mode-setup-kept")
    if skills_skipped:
        print("skills-skipped")
    return 0


def serve_result(path):
    """A turn of --serve, from its output FILE (`-p --output-format json`, #456): a
    first line of what the result says of the context -- `window=N` (the main model's
    contextWindow: of the models in modelUsage, the one with the most input), `maxout=N`
    (its maxOutputTokens) and `reason=WORD` (terminal_reason), each only when the result
    has it -- then the result's text, what a text-format turn would have printed. Exits
    1 when FILE is not such a result, which the hook then prints as it is."""
    with open(path, "rb") as fh:
        raw = fh.read(16 * 1024 * 1024)
    try:
        res = json.loads(raw.decode("utf-8"))
    except ValueError:
        print("serve-result: not a JSON result", file=sys.stderr)
        return 1
    if not isinstance(res, dict) or "result" not in res and "terminal_reason" not in res:
        print("serve-result: not a JSON result", file=sys.stderr)
        return 1

    def num(v):
        return v if isinstance(v, int) and not isinstance(v, bool) and 0 < v < 10**15 else None

    words, best, most = [], None, -1
    usage = res.get("modelUsage")
    if isinstance(usage, dict):
        for model in usage.values():
            if not isinstance(model, dict):
                continue
            n = sum(num(model.get(k)) or 0 for k in ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"))
            if num(model.get("contextWindow")) and n > most:
                best, most = model, n
    if best is not None:
        words.append(f"window={best['contextWindow']}")
        if num(best.get("maxOutputTokens")):
            words.append(f"maxout={best['maxOutputTokens']}")
    reason = res.get("terminal_reason")
    if isinstance(reason, str) and reason.replace("_", "").isalnum() and len(reason) <= 64:
        words.append(f"reason={reason}")
    text = res.get("result")
    print(" ".join(words))
    if isinstance(text, str) and text:
        print(text)
    return 0


def _opts(argv, names):
    """`--name VALUE` pairs among ARGV, and the positional rest."""
    opts, rest, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--") and a[2:] in names and i + 1 < len(argv):
            opts[a[2:]] = argv[i + 1]
            i += 2
        else:
            rest.append(a)
            i += 1
    return opts, rest


USAGE = __doc__.split("\n\n")[1]


def main(argv):
    if not argv:
        print(USAGE, file=sys.stderr)
        return 2
    cmd, args = argv[0], argv[1:]
    opts, rest = _opts(args, {"project", "ours", "user", "out"})
    try:
        if cmd in ("config-view", "history-view") and len(rest) == 2 and "project" in opts:
            fn = config_view if cmd == "config-view" else history_view
            return fn(rest[0], rest[1], opts["project"])
        if cmd in ("trust-recorded", "mark-trust") and len(rest) >= 2 and not opts:
            fn = trust_recorded if cmd == "trust-recorded" else mark_trust
            return fn(rest[0], rest[1:])
        if cmd == "serve-result" and len(rest) == 1 and not opts:
            return serve_result(rest[0])
        if cmd == "forget-profile" and len(rest) == 1 and not opts:
            return forget_profile(rest[0])
        if cmd == "merge-settings" and not rest and {"ours", "user", "out"} <= opts.keys():
            return merge_settings(opts["ours"], opts["user"], opts["out"])
    except OSError as exc:
        print(f"{cmd}: {exc}", file=sys.stderr)
        return 1
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
