"""The name of a project's stores in the state directory, for the tests that make some. Bash makes it (_as_path_slug), and hands it to the
package, which makes none: so any name does here, and this is bash's of a short path in ASCII."""

import re


def path_slug(path):
    return re.sub("[^A-Za-z0-9-]", "-", path)
