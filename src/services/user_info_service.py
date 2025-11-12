import httpx
from fastapi import HTTPException
from src.constants import MONITOR_BACKEND_URL
from src.env import settings

async def get_user_info_from_monitor(user_id: int):
    url = f"{MONITOR_BACKEND_URL}/users/user-email/{user_id}"
    headers = {"api-key": settings.API_KEY}

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"User info fetch error: {e.response.text}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch user info: {str(e)}"
        )
