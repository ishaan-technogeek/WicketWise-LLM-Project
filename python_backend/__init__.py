"""WicketWise backend package.

A FastAPI service that answers natural-language questions about IPL cricket
data by generating SQL against a read-only SQLite snapshot.

Importing this package is free of side effects: it reads no files, opens no
database connection, constructs no LLM client and touches no network. Every
such resource is created explicitly by the application lifespan in
:mod:`python_backend.main`.
"""

__all__ = ["__version__"]

__version__ = "1.0.0"
