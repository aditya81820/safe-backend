from pydantic import BaseModel
from typing import List, Optional
from src.database_models.rdbms_models.prompt_library import PromptVisibility
from enum import Enum


class PromptSortOption(str, Enum):
    NEWEST = "newest"
    OLDEST = "oldest"
    MOST_LIKED = "most_liked"
    MOST_COMMENTED = "most_commented"
    MOST_FORKED = "most_forked"


# Request model for creating a prompt
class CreatePromptRequest(BaseModel):
    user_id: int 
    title: str
    description: str
    visibility: Optional[PromptVisibility] = PromptVisibility.PRIVATE,
    recommended_model: Optional[str] = None  # Optional field for recommended model

# Response model for the created prompt
class CreatePromptResponse(BaseModel):
    success: bool
    message: str
    prompt: Optional[dict] = None


# Response model for public prompts
class PublicPromptResponse(BaseModel):
    id: int
    title: str
    description: str
    visibility: str
    created_at: Optional[str]
    like_count: int
    comment_count: int
    fork_count: int
    creator: dict
    is_liked: bool 
    is_following: bool
    recommended_model: Optional[str] = None  # Optional field for recommended model

class MetaSchema(BaseModel):
    total: int
    limit: int
    offset: int
    has_next: bool

class PublicPromptsListResponse(BaseModel):
    prompts: List[PublicPromptResponse]
    meta: MetaSchema


class ToggleLikeRequest(BaseModel):
    user_id: int  # Will be removed when JWT is implemented

class ToggleLikeResponse(BaseModel):
    success: bool
    message: str
    like_count: int
    is_liked: bool

# Request/Response Models
class AddCommentRequest(BaseModel):
    user_id: int  # Will be replaced with JWT later
    comment: str

class CommentResponse(BaseModel):
    id: int
    comment: str
    created_at: str
    user: dict

class CommentListResponse(BaseModel):
    comments: List[CommentResponse]


class ForkPromptRequest(BaseModel):
    user_id: int  # Will be replaced with JWT later
    new_title: Optional[str] = None

class ForkPromptResponse(BaseModel):
    success: bool
    message: str
    forked_prompt: Optional[dict] = None


class PrivatePromptResponse(BaseModel):
    id: int
    title: str
    description: str
    visibility: str
    recommended_model: Optional[str] = None  # Optional field for recommended model
    created_at: str
    like_count: int
    is_fork: bool
    fork_origin: Optional[dict] = None

class PrivatePromptsListResponse(BaseModel):
    prompts: List[PrivatePromptResponse]


class PublicPromptResponseUser(BaseModel):
    id: int
    title: str
    description: str
    created_at: str
    like_count: int
    comment_count: int
    fork_count: int
    recommended_model: Optional[str] = None  # Optional field for recommended model
    author: dict

class UserPublicPromptsResponse(BaseModel):
    prompts: List[PublicPromptResponseUser]


class EditPrivatePromptRequest(BaseModel):
    user_id: int  # Will be replaced with JWT later
    new_title: Optional[str] = None
    new_description: Optional[str] = None
    recommended_model: Optional[str] = None  # Optional field for recommended model

class EditPrivatePromptResponse(BaseModel):
    success: bool
    message: str
    prompt: Optional[dict] = None


class SharePromptRequest(BaseModel):
    user_id: int  # Will be replaced with JWT later
    recipient_email: str

class SharePromptResponse(BaseModel):
    success: bool
    message: str
    share: Optional[dict] = None

class PromptShareResponse(BaseModel):
    share_id: int
    recipient_name: str
    recipient_email: str
    status: str  # "pending" or "accepted"
    shared_at: str

class PromptSharesListResponse(BaseModel):
    shares: List[PromptShareResponse]


class ShareRequestResponse(BaseModel):
    share_id: int
    prompt_id: int
    prompt_title: str
    prompt_description: str
    sender: dict
    shared_at: str
    status: str

class ShareRequestsListResponse(BaseModel):
    requests: List[ShareRequestResponse]

class ShareResponseRequest(BaseModel):
    user_id: int
    accept: bool

class ShareResponseResponse(BaseModel):
    success: bool
    message: str
    share: dict | None = None


class SharedPromptOwner(BaseModel):
    id: int
    name: str
    email: str

class SharedPromptShare(BaseModel):
    id: int
    shared_at: str

class SharedPrompt(BaseModel):
    id: int
    title: str
    description: str
    recommended_model: Optional[str] = None  # Optional field for recommended model
    created_at: str

class AcceptedShareResponse(BaseModel):
    prompt: SharedPrompt
    share: SharedPromptShare
    owner: SharedPromptOwner

class AcceptedSharesListResponse(BaseModel):
    prompts: List[AcceptedShareResponse]
