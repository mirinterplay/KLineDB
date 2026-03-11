"""SQLAlchemy declarative base definition.

All ORM models inherit from ``Base`` declared in this module.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models."""

    pass
