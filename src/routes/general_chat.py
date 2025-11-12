from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from src.db import get_db
from src.auth.jwt_claims import JWTClaims, standard_claims
from src.auth.jwt_claims import verify_api_key
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from src.database_models.rdbms_models.user import User 
from src.database_models.rdbms_models.lab_group_manage import GeneralChat, GeneralChatMessage, LabMember, Lab
from src.env import settings
from datetime import datetime
from pydantic import BaseModel

router = APIRouter()

# Pydantic models for request/response
class GeneralChatMessageRequest(BaseModel):
    message: str

class GeneralChatMessageResponse(BaseModel):
    id: int
    content: str
    user_id: int
    user_name: str
    role: str
    timestamp: str

class GeneralChatMessageCreateRequest(BaseModel):
    message: str
    user_id: int
    lab_id: int

# REST endpoints for general chat history
@router.get("/labs/{lab_id}/general-chat/messages")
async def get_general_chat_messages(
    lab_id: int, 
    limit: int = 50, 
    offset: int = 0,
    db: AsyncSession = Depends(get_db), 
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Get general chat messages for a lab with pagination.
    """
    # Verify lab membership
    is_member = await verify_lab_membership(lab_id, claims.user_id, db)
    if not is_member:
        raise HTTPException(status_code=403, detail="You are not a member of this lab")
    
    # Get general chat
    chat_query = select(GeneralChat).where(GeneralChat.lab_id == lab_id)
    result = await db.execute(chat_query)
    general_chat = result.scalar_one_or_none()
    
    if not general_chat:
        return {"messages": [], "total": 0}
    
    # Get messages with pagination
    messages_query = (
        select(GeneralChatMessage)
        .options(selectinload(GeneralChatMessage.user))
        .where(GeneralChatMessage.chat_id == general_chat.id)
        .order_by(GeneralChatMessage.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    
    result = await db.execute(messages_query)
    messages = result.scalars().all()
    
    # Get total count
    count_query = select(func.count()).select_from(GeneralChatMessage).where(GeneralChatMessage.chat_id == general_chat.id)
    count_result = await db.execute(count_query)
    total = count_result.scalar()
    
    return {
        "messages": [
            {
                "id": m.id,
                "content": m.content,
                "user_id": m.user_id,
                "user_name": m.user.name if m.user else f"User {m.user_id}",
                "role": m.role,
                "timestamp": m.created_at.isoformat() if m.created_at else None
            }
            for m in messages
        ],
        "total": total
    }

@router.post("/labs/{lab_id}/general-chat/send-message")
async def post_general_chat_message(
    req: GeneralChatMessageCreateRequest,
    db: AsyncSession = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    """
    Save a new general chat message to the database.
    If the general chat does not exist for the lab, create it.
    """
    # Verify lab membership
    is_member = await verify_lab_membership(req.lab_id, req.user_id, db)
    if not is_member:
        raise HTTPException(status_code=403, detail="You are not a member of this lab")

    # Get or create the general chat for this lab
    chat_query = select(GeneralChat).where(GeneralChat.lab_id == req.lab_id)
    result = await db.execute(chat_query)
    general_chat = result.scalar_one_or_none()
    if not general_chat:
        # Create the general chat for this lab
        # Get the lab to set created_by
        lab_query = select(Lab).where(Lab.id == req.lab_id)
        lab_result = await db.execute(lab_query)
        lab = lab_result.scalar_one_or_none()
        if not lab:
            raise HTTPException(status_code=404, detail="Lab not found")
        general_chat = GeneralChat(
            lab_id=req.lab_id,
            created_by=lab.created_by,
            title=f"General Chat for Lab {req.lab_id}"
        )
        db.add(general_chat)
        await db.commit()
        await db.refresh(general_chat)

    # Create the message
    new_message = GeneralChatMessage(
        chat_id=general_chat.id,
        content=req.message,
        user_id=req.user_id,
        role="user",
    )
    db.add(new_message)
    await db.commit()
    await db.refresh(new_message)

    return {
        "id": new_message.id,
        "content": new_message.content,
        "user_id": new_message.user_id,
        "role": new_message.role,
    }

async def verify_lab_membership(lab_id, user_id, db):
    """Verify that the user is an accepted member of the lab."""
    try:
        member_query = select(LabMember).where(
            LabMember.lab_id == lab_id,
            LabMember.user_id == user_id,
            LabMember.is_accepted == True
        )
        result = await db.execute(member_query)
        member = result.scalar_one_or_none()
        return member is not None
    except Exception as e:
        return False
