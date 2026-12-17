"""The app package. Importing anything from `app` reads the `.env` file first.

Every command (`python -m app.services.catalog`, `python -m app.ingestion...`, uvicorn
`app.main:app`) imports a module of this package, so this is the one place where the
`.env` file is loaded. A variable that is already set in the environment wins over
the file: tests and Docker Compose set theirs on purpose.
"""
from dotenv import load_dotenv


def load_env(path=None) -> bool:
    """Read the `.env` file into the environment, without overriding what is already set.

    path=None looks for `.env` in this folder's parents, so a git worktree under the
    repository finds the repository's file. Returns whether a file was read; no file
    is not an error (Docker passes the variables itself).
    """
    return load_dotenv(path, override=False)


load_env()
