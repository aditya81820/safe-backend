from pydantic import BaseModel
from typing import List, Optional
class LabCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    group_id: Optional[int] = None
    min_token_contribution: int
    invite_emails: Optional[List[str]] = None

class LabCreateResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    created_by: int
    group_id: Optional[int]
    min_token_contribution: int
    invited_count: int
    invalid_emails: List[str] = []

#Token Deduction for Creating Safe Lab in Monitor
class TokenDeductRequest(BaseModel):
    user_id: int
    account_id: int  # Added account_id
    amount: int


from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class LabResponse(BaseModel):
    """Complete lab information response"""
    id: int
    name: str
    description: Optional[str]
    is_active: bool
    created_at: datetime
    created_by: int
    total_members: int
    total_tokens: int          # Total tokens ever added to lab
    remaining_tokens: int      # Current token balance
    min_contribution: int      # Minimum tokens required to join

class LabInviteMembersRequest(BaseModel):
    lab_id: int
    emails: list[str]

    
class LabContributeTokensRequest(BaseModel):
    lab_id: int
    amount: int

class LabUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    min_token_contribution: Optional[int] = None

class LabSessionSummaryRequest(BaseModel):
    lab_id: int
    session_id: int

class LabSessionSummaryResponse(BaseModel):
    lab_id: int
    session_id: int
    summary_json: dict
    summary_id: int
    total_messages: int
    total_tokens_used: int
    participants: List[str]
    session_duration: Optional[str] = None
    created_at: Optional[datetime] = None

class LabSummaryItem(BaseModel):
    id: int
    session_id: int
    created_at: datetime
    created_by: int
    created_by_name: str

class LabSummaryListResponse(BaseModel):
    lab_id: int
    summaries: List[LabSummaryItem]

class LabSummaryContentResponse(BaseModel):
    id: int
    lab_id: int
    session_id: int
    created_by: int
    created_by_name: str
    created_at: datetime
    summary_json: dict

class LabPromptRequest(BaseModel):
    lab_id: int
    user_id: int
    prompt: str
    session_id: Optional[str] = None
    model_id: Optional[str] = "anthropic.claude-3-sonnet-20240229-v1:0"

class LabPromptResponse(BaseModel):
    status: str
    message: str
    response: Optional[dict] = None
    session_id: Optional[str] = None
    user_id: Optional[int] = None
    history: Optional[List[dict]] = None