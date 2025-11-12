from pydantic import BaseModel
from typing import List, Optional



class UserCreate(BaseModel):
    id: int 
    name: str
    account_id: int
    email: str


class User(UserCreate):
    id: int

    class Config:
        orm_mode = True


class UserPreferencesBase(BaseModel):
    preferred_name: Optional[str] = None
    profession: Optional[str] = None
    traits: Optional[List[str]] = None
    additional_info: Optional[str] = None
    
class UserPreferencesSubmit(UserPreferencesBase):
    pass  # Same fields as base, but we'll use this for the combined POST


class UserPreferencesResponse(UserPreferencesBase):
    user_id: int
    class Config:
        from_attributes = True
