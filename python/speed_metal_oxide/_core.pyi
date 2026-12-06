"""Type stubs for the compiled Rust extension (see docs/decisions.md, D10)."""

__all__ = ["version"]

def version() -> str:
    """Return the version of the Rust core library."""
    ...
