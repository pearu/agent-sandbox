"""The test profile's module (tests/helpers/integration.bash)."""

from agent_sandbox.core.questions import Words


def session(asked):
    """The first turn ([briefing] start) is taken at every launch that has one, after the probe's own arguments, so that tests/integration/serve.bats can see which launches got it."""
    return Words(own=asked.arguments, behind=("--start", asked.start) if asked.start else ())
