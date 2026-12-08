"""Git integration adapter (allowlisted operations only)."""

from .repository import (
    GitError,
    GitRepository,
    NumstatEntry,
    origin_archive,
    origin_diff,
    origin_list_files,
    origin_read_file,
    origin_ref,
    origin_tags,
)

__all__ = ["GitError", "GitRepository", "NumstatEntry", "origin_archive", "origin_diff", "origin_list_files", "origin_read_file",
           "origin_ref", "origin_tags"]
