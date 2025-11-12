from sqlalchemy import TypeDecorator, DateTime
import pytz
from datetime import datetime

class UTCDateTime(TypeDecorator):
    """
    Custom SQLAlchemy type that ensures all datetimes are stored as UTC
    and returned as timezone-aware UTC datetimes.
    """
    impl = DateTime(timezone=True)
    
    def process_bind_param(self, value, dialect):
        """Convert incoming datetime to UTC before storing"""
        if value is not None:
            if not value.tzinfo:
                raise ValueError("Timezone aware datetime required")
            return value.astimezone(pytz.UTC)
        return value
    
    def process_result_value(self, value, dialect):
        """Ensure returned datetimes are UTC timezone-aware"""
        if value is not None:
            return value.replace(tzinfo=pytz.UTC)
        return value