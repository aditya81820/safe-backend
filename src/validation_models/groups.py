from pydantic import BaseModel
from typing import List, Optional

class GroupCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    invite_emails: Optional[List[str]] = None