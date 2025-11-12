from sqlalchemy import Column, DateTime
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
import pytz
from src.database_models.rdbms_models.utcdatetime import UTCDateTime

class TimestampMixin(object):
    """
    Mixin class that adds created_at and modified_at columns
    to any model that inherits from it.
    """
    created_at = Column(
        UTCDateTime,
        default=lambda: datetime.now(pytz.UTC),
        nullable=False,
        comment="UTC timestamp when record was created"
    )
    
    modified_at = Column(
        UTCDateTime,
        default=lambda: datetime.now(pytz.UTC),
        onupdate=lambda: datetime.now(pytz.UTC),
        nullable=False,
        comment="UTC timestamp when record was last modified"
    )

# Create the base class that all models will inherit from
Base = declarative_base()