"""What is running, and where it keeps its files."""

import os
import subprocess
from importlib.metadata import version
from pathlib import Path


def cache_folder() -> Path:
    return Path(os.environ.get("SKYWITNESS_CACHE", "~/.cache/skywitness")).expanduser()


def shown_path(path: str) -> str:
    """The path outside the dev container, if run.sh said where that is."""
    outside = os.environ.get("SKYWITNESS_HOST_CACHE")
    if outside and Path(path).is_relative_to(cache_folder()):
        return str(Path(outside) / Path(path).relative_to(cache_folder()))
    return path


def code_version() -> str:
    """The commit when run from a checkout, so that a measurement can be repeated."""
    try:
        commit = subprocess.run(
            ["git", "describe", "--always", "--dirty"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return version("skywitness")
    return f"{version('skywitness')}+{commit}"
