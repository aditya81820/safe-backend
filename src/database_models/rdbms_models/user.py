from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship
from src.database_models.rdbms_models.timestampmixin import TimestampMixin
from src.database_models.rdbms_models import Base
from src.database_models.rdbms_models.prompt_library import UserFollow , PromptShare
from src.database_models.rdbms_models.lab_group_manage import Group, GroupMember, Lab, LabMember, LLMChat, LLMChatMessage, GeneralChat, GeneralChatMessage, LabTokenTransaction, LabSummary
class Account(Base, TimestampMixin):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, index=True, autoincrement=False)

    users = relationship("User", back_populates="account")


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=False)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True)

    # Relationships
    account = relationship("Account", back_populates="users")
    chats = relationship("Chat", back_populates="user")
    unique_chats = relationship("UniqueChat", back_populates="user")
    preferences = relationship("UserPreferences", back_populates="user", uselist=False)

    # Relationships for prompt library
    prompts = relationship("Prompt", back_populates="user")
    prompt_comments = relationship("PromptComment", back_populates="user")
    prompt_likes = relationship("PromptLike", back_populates="user")
    prompt_forks = relationship("PromptFork", back_populates="user")
    followers = relationship("UserFollow", foreign_keys=[UserFollow.following_id], back_populates="following")
    following = relationship("UserFollow", foreign_keys=[UserFollow.follower_id], back_populates="follower")
    shared_prompts = relationship("PromptShare", foreign_keys=[PromptShare.sender_id], back_populates="sender")
    received_prompts = relationship("PromptShare", foreign_keys=[PromptShare.recipient_id], back_populates="recipient")

    # Relationships for lab and group management
    groups_created = relationship("Group", foreign_keys=[Group.created_by], back_populates="creator")
    group_memberships = relationship("GroupMember", foreign_keys=[GroupMember.user_id], back_populates="user")
    labs_created = relationship("Lab", foreign_keys=[Lab.created_by], back_populates="creator")
    lab_memberships = relationship("LabMember", foreign_keys=[LabMember.user_id], back_populates="user")
    llm_chats_created = relationship("LLMChat", foreign_keys=[LLMChat.created_by], back_populates="creator")
    llm_chat_messages = relationship("LLMChatMessage", foreign_keys=[LLMChatMessage.user_id], back_populates="user")
    general_chats_created = relationship("GeneralChat", foreign_keys=[GeneralChat.created_by], back_populates="creator")
    general_chat_messages = relationship("GeneralChatMessage", foreign_keys=[GeneralChatMessage.user_id], back_populates="user")
    lab_token_transactions = relationship("LabTokenTransaction", foreign_keys=[LabTokenTransaction.user_id], back_populates="user")
    lab_summaries = relationship("LabSummary", foreign_keys=[LabSummary.created_by], back_populates="creator")
