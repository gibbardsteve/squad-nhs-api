"""Provide replaceable byte storage with a repository-local default."""

import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol


class DatasetError(Exception):
    """Represent an explicitly handled dataset operation failure."""


class DatasetStorageError(DatasetError):
    """Represent unavailable storage or an unsafe storage key."""


class DatasetDataError(DatasetError):
    """Represent invalid metadata or published dataset contents."""


class DatasetNotFoundError(DatasetError):
    """Represent an unregistered requested reporting month."""


class DatasetStorage(Protocol):  # pylint: disable=too-few-public-methods
    """Read relative keys through one operation to keep future adapters minimal."""

    def read_bytes(self, key: str) -> bytes:
        """Read one complete object without substituting missing data.

        Args:
            key: POSIX relative key, such as metadata.json or monthly/2026-11.csv.

        Returns:
            The object's unchanged bytes.

        Raises:
            DatasetStorageError: The object cannot be read.
        """


def default_data_directory() -> Path:
    """Resolve repository data or an explicitly configured absolute directory.

    Returns:
        A data root independent of the process working directory.

    Raises:
        DatasetStorageError: An override is not an absolute directory path.
    """
    override = os.environ.get("SQUAD_NHS_DATA_DIR")
    if override is None:
        return Path(__file__).resolve().parents[2] / "data"
    root = Path(override)
    if not root.is_absolute():
        raise DatasetStorageError("SQUAD_NHS_DATA_DIR must be an absolute path")
    return root


@dataclass(frozen=True)
class LocalDatasetStorage:
    """Read dataset files below a fixed local root, including symlink checks."""

    root: Path

    def read_bytes(self, key: str) -> bytes:
        """Read a safe relative key from the configured local directory.

        Args:
            key: Relative metadata or resource path.

        Returns:
            The file's unchanged bytes.

        Raises:
            DatasetStorageError: The key escapes the root or cannot be read.
        """
        relative = PurePosixPath(key)
        if not key or relative.is_absolute() or ".." in relative.parts:
            raise DatasetStorageError("Unsafe dataset storage key")
        try:
            root = self.root.resolve()
            path = (root / relative).resolve()
            if not path.is_relative_to(root):
                raise DatasetStorageError("Dataset path escapes configured directory")
            return path.read_bytes()
        except (OSError, RuntimeError, ValueError) as error:
            raise DatasetStorageError(f"Cannot read dataset object {key}") from error
