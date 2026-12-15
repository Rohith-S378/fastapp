from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """
    Base class for all SQLAlchemy ORM models.

    Every database model in MAATRA should inherit from this class.
    SQLAlchemy uses this base to register and manage database tables.
    """

    pass