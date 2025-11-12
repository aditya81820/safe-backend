from pydantic import BaseModel
from datetime import datetime
from typing import List, Optional, Dict, Any

class ChatWebRequest(BaseModel):
    user_id: int
    account_id: int
    session_id: str
    model_names: List[str]
    user_input: str
    image_base64: Optional[str] = None  # Optional base64-encoded image
    high_security_mode: Optional[bool] = True

class ComprehendData(BaseModel):
    Score: float
    Type: Optional[str] = None
    Text: Optional[str] = None
    BeginOffset: Optional[int] = None
    EndOffset: Optional[int] = None

class ComprehendDataList(BaseModel):
    entities: Optional[List[ComprehendData]] = None 

class ChatWebResponse(BaseModel):
    blocked_list: ComprehendDataList
    responses: Dict[str, Dict[str, str]]
    is_bookmark: bool
    chat_uuid: str
    session_id: str
    user_id: int

class UniqueChatItem(BaseModel):
    id: int
    session_id: str
    title: str
    created_at: str
    modified_at: str

class UniqueChatListResponse(BaseModel):
    chats: List[UniqueChatItem]

class SessionChatItem(BaseModel):
    id: int
    content: str
    image_url: Optional[str] = None
    role: str
    created_at: str
    user_id: int
    chat_uuid: str
    tokens_used: Optional[int] = None
    is_bookmark: bool
    is_selected: bool = True

class SessionChatListResponse(BaseModel):
    chats: List[SessionChatItem]

class ModelNamesResponse(BaseModel):
    models: List[str]

class DeselectChatResponse(BaseModel):
    success: bool
    message: str

# Add this near your other response models (around line 50)
class BookmarkToggleResponse(BaseModel):
    success: bool
    message: str
    is_bookmark: bool
    chat_uuid: str
    session_id: Optional[str] = None  # Optional since DeselectChatResponse has it

    class Config:
        orm_mode = True

class TokenConsumptionRecord(BaseModel):
    user_id: int
    account_id: int
    model_name: str
    tokens_used: int

class UniqueChatItemAdmin(BaseModel):
    id: int
    session_id: str
    title: str
    is_deleted: bool
    created_at: str
    modified_at: str

class UniqueChatListAdminResponse(BaseModel):
    chats: List[UniqueChatItemAdmin]

class BookmarkedChatListResponse(BaseModel):
    chats: List[SessionChatItem]