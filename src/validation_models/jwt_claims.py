from pydantic import BaseModel
from typing import Literal


class JWTClaims(BaseModel):
    user_id: int
    account_id: int
    exp: int
    role: Literal["admin", "standard"]
    subscription: Literal["bronze", "silver", "gold"]