from sqlalchemy import Column, Integer, String, ForeignKey,Boolean, UniqueConstraint
from sqlalchemy.orm import relationship
from src.database_models.rdbms_models.timestampmixin import TimestampMixin
from src.database_models.rdbms_models import Base
from sqlalchemy.types import Enum as SQLAlchemyEnum
import enum

class PromptVisibility(str, enum.Enum):
    PRIVATE = "private"
    PUBLIC = "public"
    ORG = "org"

class Prompt(Base, TimestampMixin):
    __tablename__ = "prompts"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(String(7000), nullable=False)
    visibility = Column(SQLAlchemyEnum(PromptVisibility), nullable=False, default=PromptVisibility.PRIVATE)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    is_deleted = Column(Boolean, default=False, nullable=False)
    like_count = Column(Integer, default=0, nullable=False)
    recommended_model = Column(String(255), nullable=True)  # Optional field for recommended model
    
    # Relationships
    user = relationship("User", back_populates="prompts")
    shares = relationship("PromptShare", back_populates="prompt")
    comments = relationship("PromptComment", back_populates="prompt")
    likes = relationship("PromptLike", back_populates="prompt")
    forks = relationship(
        "PromptFork",
        back_populates="original_prompt",
        foreign_keys="[PromptFork.original_prompt_id]"
    )

class PromptShare(Base, TimestampMixin):
    __tablename__ = "prompt_shares"
    
    id = Column(Integer, primary_key=True, index=True)
    prompt_id = Column(Integer, ForeignKey("prompts.id"), nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    recipient_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    recipient_email = Column(String(255), nullable=False)  # In case user doesn't exist yet
    is_accepted = Column(Boolean, nullable=True)  # None means not yet accepted, True means accepted, False means rejected
    
    # Relationships
    prompt = relationship("Prompt", back_populates="shares")
    sender = relationship("User", foreign_keys=[sender_id])
    recipient = relationship("User", foreign_keys=[recipient_id])

class PromptComment(Base, TimestampMixin):
    __tablename__ = "prompt_comments"
    
    id = Column(Integer, primary_key=True, index=True)
    prompt_id = Column(Integer, ForeignKey("prompts.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    comment = Column(String(1000), nullable=False)
    is_deleted = Column(Boolean, default=False, nullable=False)
    
    # Relationships
    prompt = relationship("Prompt", back_populates="comments")
    user = relationship("User", back_populates="prompt_comments")

class PromptLike(Base, TimestampMixin):
    __tablename__ = "prompt_likes"
    
    id = Column(Integer, primary_key=True, index=True)
    prompt_id = Column(Integer, ForeignKey("prompts.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Relationships
    prompt = relationship("Prompt", back_populates="likes")
    user = relationship("User", back_populates="prompt_likes")
    
    # Unique constraint to prevent duplicate likes
    __table_args__ = (
        UniqueConstraint('prompt_id', 'user_id', name='_prompt_user_like_uc'),
    )

class PromptFork(Base, TimestampMixin):
    __tablename__ = "prompt_forks"
    
    id = Column(Integer, primary_key=True, index=True)
    original_prompt_id = Column(Integer, ForeignKey("prompts.id"), nullable=False)
    forked_prompt_id = Column(Integer, ForeignKey("prompts.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Relationships
    original_prompt = relationship("Prompt", foreign_keys=[original_prompt_id], back_populates="forks")
    forked_prompt = relationship("Prompt", foreign_keys=[forked_prompt_id])
    user = relationship("User", back_populates="prompt_forks")

class UserFollow(Base, TimestampMixin):
    __tablename__ = "user_follows"
    
    id = Column(Integer, primary_key=True, index=True)
    follower_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    following_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Relationships
    follower = relationship("User", foreign_keys=[follower_id], back_populates="following")
    following = relationship("User", foreign_keys=[following_id], back_populates="followers")
    
    # Unique constraint to prevent duplicate follows
    __table_args__ = (
        UniqueConstraint('follower_id', 'following_id', name='_follower_following_uc'),
    )