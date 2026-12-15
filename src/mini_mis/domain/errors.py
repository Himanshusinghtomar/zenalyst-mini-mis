"""Expected failures translated into stable CLI exit codes at the application boundary."""


class MisError(Exception):
    """Base class for an actionable, user-facing application failure."""

    exit_code = 5


class InputError(MisError):
    """An input file or argument cannot be interpreted safely."""

    exit_code = 2


class StorageError(MisError):
    """State, identity conflicts or publication prevent a safe run."""

    exit_code = 3


class RulesError(MisError):
    """A requested rules plan cannot be compiled or applied."""

    exit_code = 4


class InvariantError(MisError):
    """A financial or output invariant failed; publishing must stop."""
