from sqlalchemy import Column, Integer, String, Text, ForeignKey
from sqlalchemy.dialects.postgresql import ARRAY  # Use JSON if not using PostgreSQL
from src.database_models.rdbms_models.timestampmixin import TimestampMixin
from src.database_models.rdbms_models import Base
from sqlalchemy.orm import relationship



class UserPreferences(Base, TimestampMixin):
    __tablename__ = "user_preferences"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    preferred_name = Column(String(50))
    profession = Column(String(100))
    traits = Column(ARRAY(String))  # For PostgreSQL array type
    # Or for other databases: traits = Column(JSON)
    additional_info = Column(Text)
    
    # Relationship
    user = relationship("User", back_populates="preferences")