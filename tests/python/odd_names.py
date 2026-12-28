"""Names that whoever may write in a directory can give: NAMES, made of each odd part at each place of a name; and PRINTS, does a text have only what prints? For the tests of what asb says of a name that
it read, and of what it writes with one. Said without core/terminal.py."""

PARTS = [" ; ", " -> ", " ", "  ", "=", " = read-write", " = own #", "#", " #", " # x", "'", '"', "\\", "$(x)", "`x`", "{", "{slug}", "{base}", "{profile}", "{editable}", "{envpath}", "~", "*", "[x]", ",", ";", ":", "@", "%", "é", "\u4e2d",
         "\n", "\n#", "\n[allow]\n", "\r", "\t", "\x1b[2K", "\x07", "\x7f", "\x01", "\u0085", "\u009b2J", "\u00a0", "\u2028", "\u3000", "\u200b", "\u202e", "\u00ad", "\ufeff", "\udc9b", "\udcff", " = read-write outside:%T #"]
NAMES = [x for p in PARTS for x in (p + "z", "a" + p + "z", "a" + p)]


def prints(text):
    return all(c.isprintable() for c in text)
