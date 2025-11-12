# src/services/token_service.py
from datetime import datetime
from typing import Dict
import httpx
from fastapi import HTTPException
from src.validation_models.chat import TokenConsumptionRecord
from src.constants import MONITOR_BACKEND_URL
from src.env import settings
from src.validation_models.lab import TokenDeductRequest

class TokenService:
    def __init__(self):
        self.token_base_url = MONITOR_BACKEND_URL
        self.timeout = 30

    async def record_token_consumption(self, user_id: int, account_id: int, model_name: str, tokens_used: int):
        """Record token consumption in the Monitor backend"""
        try:
            async with httpx.AsyncClient() as client:
                # Use the factory method to create the record
                payload = TokenConsumptionRecord(
                    user_id=user_id,
                    account_id=account_id,
                    model_name=model_name,
                    tokens_used=tokens_used,
                )
                response = await client.post(
                    f"{self.token_base_url}/token/consumption",
                    json=payload.dict(),
                    headers={"api-key": settings.API_KEY},
                    timeout=self.timeout
                )
                response.raise_for_status()
                return True
        except httpx.HTTPStatusError as e:
            raise HTTPException(
                status_code=e.response.status_code,
                detail=f"Token service error: {e.response.text}"
            )
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to record token consumption: {str(e)}"
            )
        
    async def verify_and_deduct_tokens(
        self,
        user_id: int,
        account_id: int,  # Added account_id
        amount: int,
    ) -> Dict:
        """
        Single API call to verify and deduct tokens with account context
        """
        
        try:
            async with httpx.AsyncClient() as client:
                payload = TokenDeductRequest(
                    user_id=user_id,
                    account_id=account_id,
                    amount=amount
                )
                response = await client.post(
                    f"{self.token_base_url}/token/safe/verify-and-deduct",
                    json=payload.dict(),
                    headers={"api-key": settings.API_KEY},
                    timeout=self.timeout
                )
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as e:
            raise HTTPException(
                status_code=e.response.status_code,
                detail=f"Token service error: {e.response.text}"
            )
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to record token consumption: {str(e)}"
            )
        
            
        