"""The two errors we raise, and how an error reads in the log."""

import traceback
from pathlib import Path


class RepCoachError(Exception):
    """Something is wrong: stop the run."""


class AiError(RepCoachError):
    """The AI failed: carry on without it."""


def describe(err):
    """'ErrorName | file.py:line | function() | message', pointing at our own code when it is involved."""
    frames = traceback.extract_tb(err.__traceback__)
    our_frames = [frame for frame in frames if "rep_coach" in frame.filename]
    frame = (our_frames or frames)[-1]
    message = "(hidden: contains a URL)" if "http" in str(err) else str(err)
    return f"{type(err).__name__} | {Path(frame.filename).name}:{frame.lineno} | {frame.name}() | {message}"
