from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Boolean, Enum, Numeric, JSON
from sqlalchemy.orm import relationship
from src.database_models.rdbms_models import Base
from src.database_models.rdbms_models.timestampmixin import TimestampMixin
import enum
from src.database_models.rdbms_models.chat import ChatRole
class GroupRole(str, enum.Enum):
    ADMIN = "admin"
    MEMBER = "member"

class LabRole(str, enum.Enum):
    ADMIN = "admin"
    SCIENTIST = "scientist"

class LabTokenTransactionType(str, enum.Enum):
    CONTRIBUTION = "contribution"
    USAGE = "usage"
    CREATION = "creation"



class Group(Base, TimestampMixin):
    __tablename__ = "groups"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(String(1000), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    creator = relationship("User", foreign_keys=[created_by])
    members = relationship("GroupMember", back_populates="group")
    labs = relationship("Lab", back_populates="group")

class GroupMember(Base, TimestampMixin):
    __tablename__ = "group_members"
    
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    role = Column(Enum(GroupRole), nullable=False, default=GroupRole.MEMBER)
    invited_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    is_accepted = Column(Boolean, nullable=False, default=False)
    
    # Relationships
    group = relationship("Group", back_populates="members")
    user = relationship("User", foreign_keys=[user_id])
    inviter = relationship("User", foreign_keys=[invited_by])

class Lab(Base, TimestampMixin):
    __tablename__ = "labs"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(String(1000), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    group_id = Column(Integer, ForeignKey("groups.id"), nullable=True)
    min_token_contribution = Column(Integer, nullable=False, default=100)
    token_left = Column(Integer, nullable=False, default=100)
    total_tokens = Column(Integer, nullable=False, default=0)  # Total tokens contributed by all members
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    creator = relationship("User", foreign_keys=[created_by])
    group = relationship("Group", back_populates="labs")
    members = relationship("LabMember", back_populates="lab")
    llm_chats = relationship("LLMChat", back_populates="lab")
    general_chats = relationship("GeneralChat", back_populates="lab")
    token_transactions = relationship("LabTokenTransaction", back_populates="lab")
    summaries = relationship("LabSummary", back_populates="lab")

class LabMember(Base, TimestampMixin):
    __tablename__ = "lab_members"
    
    id = Column(Integer, primary_key=True, index=True)
    lab_id = Column(Integer, ForeignKey("labs.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    role = Column(Enum(LabRole), nullable=False, default=LabRole.SCIENTIST)
    invited_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    is_accepted = Column(Boolean, nullable=False, default=False)
    tokens_contributed = Column(Integer, nullable=False, default=0)
    
    # Relationships
    lab = relationship("Lab", back_populates="members")
    user = relationship("User", foreign_keys=[user_id])
    inviter = relationship("User", foreign_keys=[invited_by])

class LLMChat(Base, TimestampMixin):
    __tablename__ = "llm_chats"
    
    id = Column(Integer, primary_key=True, index=True)
    lab_id = Column(Integer, ForeignKey("labs.id"), nullable=False)
    session_id = Column(String, nullable=False, unique=True, index=True)
    title = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    lab = relationship("Lab", back_populates="llm_chats")
    creator = relationship("User", foreign_keys=[created_by])
    messages = relationship("LLMChatMessage", back_populates="chat")
    summaries = relationship("LabSummary", back_populates="session")

class LLMChatMessage(Base, TimestampMixin):
    __tablename__ = "llm_chat_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("llm_chats.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    content = Column(String, nullable=False)
    role = Column(Enum(ChatRole), nullable=False)  # You can use a string or define a new enum
    tokens_used = Column(Integer, nullable=True)
    model_id = Column(String, nullable=True)
    
    # Relationships
    chat = relationship("LLMChat", back_populates="messages")
    user = relationship("User", foreign_keys=[user_id])

class GeneralChat(Base, TimestampMixin):
    __tablename__ = "general_chats"
    
    id = Column(Integer, primary_key=True, index=True)
    lab_id = Column(Integer, ForeignKey("labs.id"), nullable=False)
    title = Column(String, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    
    # Relationships
    lab = relationship("Lab", back_populates="general_chats")
    creator = relationship("User", foreign_keys=[created_by])
    messages = relationship("GeneralChatMessage", back_populates="chat")

class GeneralChatMessage(Base, TimestampMixin):
    __tablename__ = "general_chat_messages"
    
    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(Integer, ForeignKey("general_chats.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    content = Column(String, nullable=False)
    role = Column(String, nullable=False)  # You can use a string or define a new enum
    tokens_used = Column(Integer, nullable=True)
    
    # Relationships
    chat = relationship("GeneralChat", back_populates="messages")
    user = relationship("User", foreign_keys=[user_id])


class LabSummary(Base, TimestampMixin):
    __tablename__ = "lab_summaries"

    id = Column(Integer, primary_key=True, index=True)
    lab_id = Column(Integer, ForeignKey("labs.id"), nullable=False)
    session_id = Column(Integer, ForeignKey("llm_chats.id"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    summary_json = Column(JSON, nullable=False)
    tokens_used = Column(Integer, nullable=True)

    # Relationships
    lab = relationship("Lab", back_populates="summaries")
    session = relationship("LLMChat", back_populates="summaries")
    creator = relationship("User", foreign_keys=[created_by], back_populates="lab_summaries")

class LabTokenTransaction(Base, TimestampMixin):
    __tablename__ = "lab_token_transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    lab_id = Column(Integer, ForeignKey("labs.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    transaction_type = Column(Enum(LabTokenTransactionType), nullable=False)
    amount = Column(Integer, nullable=False)
    balance_after = Column(Integer, nullable=False)
    
    # Relationships
    lab = relationship("Lab", back_populates="token_transactions")
    user = relationship("User", foreign_keys=[user_id])
