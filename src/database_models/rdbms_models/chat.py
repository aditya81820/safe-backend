from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, func, Enum, Boolean
from sqlalchemy.orm import relationship
from src.database_models.rdbms_models import Base
from src.database_models.rdbms_models.timestampmixin import TimestampMixin
import enum


class ChatRole(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"


class UniqueChat(Base, TimestampMixin):
    __tablename__ = "unique_chats"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, nullable=False, unique=True, index=True)
    title = Column(String, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    is_deleted = Column(Boolean, default=False, nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="unique_chats")
    chats = relationship("Chat", back_populates="unique_chat", cascade="all, delete-orphan")


class Chat(Base, TimestampMixin):
    __tablename__ = "chats"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, nullable=False)
    chat_uuid = Column(String, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    unique_chat_id = Column(Integer, ForeignKey("unique_chats.id"), nullable=False)
    content = Column(String, nullable=False)
    role = Column(Enum(ChatRole, name="chatrole", create_type=True), nullable=False)
    is_selected = Column(Boolean, default=True)
    tokens_used = Column(Integer, nullable=True)
    is_bookmark = Column(Boolean, default=False, nullable=False)
    image_url = Column(String, nullable=True)
    
    
    # Relationships  
    user = relationship("User", back_populates="chats")
    unique_chat = relationship("UniqueChat", back_populates="chats")
