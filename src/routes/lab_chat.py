from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from src.db import get_db
from src.auth.jwt_claims import standard_claims
from src.controllers.lab_chat import LabChatController
from src.validation_models.lab import (
    LabSessionSummaryRequest,
    LabSessionSummaryResponse,
    LabPromptRequest,
    LabPromptResponse,
    LabSummaryListResponse,
    LabSummaryItem,
    LabSummaryContentResponse,
)
from src.validation_models.jwt_claims import JWTClaims
from src.database_models.rdbms_models.lab_group_manage import LabMember, LabSummary
from src.database_models.rdbms_models.user import User
from typing import List
import logging

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/send-prompt", response_model=LabPromptResponse)
async def send_lab_prompt(
    request: LabPromptRequest,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Send a prompt to lab chat - local API equivalent of AWS Lambda send_prompt
    This endpoint processes prompts locally instead of going through SQS/Lambda
    """
    try:
        # Verify user has access to this lab
        lab_member_result = await db.execute(
            select(LabMember).where(
                LabMember.lab_id == request.lab_id,
                LabMember.user_id == claims.user_id,
                LabMember.is_accepted == True
            )
        )
        lab_member = lab_member_result.scalar_one_or_none()
        
        if not lab_member:
            raise HTTPException(
                status_code=403, 
                detail="Access denied. You must be an accepted member of this lab."
            )
        
        # Create LabChatController instance
        lab_chat_controller = LabChatController(
            user_id=claims.user_id,
            lab_id=request.lab_id,
            db_session=db
        )
        
        # Process the prompt using the existing handle_prompt method
        result = await lab_chat_controller.handle_prompt(
            prompt=request.prompt,
            session_id=request.session_id or "local_session",
            model_id=request.model_id
        )
        
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        
        return LabPromptResponse(
            status="success",
            message="Prompt processed successfully",
            response=result.get("response", {}),
            session_id=result.get("session_id"),
            user_id=result.get("user_id"),
            history=result.get("history", [])
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing lab prompt: {e}")
        raise HTTPException(
            status_code=500, 
            detail="Internal server error while processing prompt"
        )

@router.post("/summary", response_model=LabSessionSummaryResponse)
async def generate_lab_session_summary(
    request: LabSessionSummaryRequest,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
) -> LabSessionSummaryResponse:
    """
    Generate an AI-powered summary of a specific lab session using LLM.
    This endpoint calls the AI model to analyze the conversation and generate
    a comprehensive, systematic summary.
    """
    try:
        # Verify user has access to this lab
        lab_member_result = await db.execute(
            select(LabMember).where(
                LabMember.lab_id == request.lab_id,
                LabMember.user_id == claims.user_id,
                LabMember.is_accepted == True
            )
        )
        lab_member = lab_member_result.scalar_one_or_none()
        
        if not lab_member:
            raise HTTPException(
                status_code=403, 
                detail="Access denied. You must be an accepted member of this lab."
            )
        
        # Create LabChatController instance
        lab_chat_controller = LabChatController(
            user_id=claims.user_id,
            lab_id=request.lab_id,
            db_session=db
        )
        
        # Generate AI-powered summary
        summary_result = await lab_chat_controller.generate_ai_session_summary(
            session_id=request.session_id
        )
        
        if "error" in summary_result:
            raise HTTPException(status_code=400, detail=summary_result["error"])
        
        # Convert to response model
        return LabSessionSummaryResponse(
            lab_id=summary_result["lab_id"],
            session_id=summary_result["session_id"],
            summary_json=summary_result["summary_json"],
            summary_id=summary_result["summary_id"],
            total_messages=summary_result["total_messages"],
            total_tokens_used=summary_result["total_tokens_used"],
            participants=summary_result["participants"],
            session_duration=summary_result["session_duration"],
            created_at=summary_result["created_at"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating lab session summary: {e}")
        raise HTTPException(status_code=500, detail="Internal server error while generating summary")


@router.get("/summary/last", response_model=LabSummaryContentResponse)
async def get_last_summary(
    lab_id: int,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    try:
        # Verify membership
        lab_member_result = await db.execute(
            select(LabMember).where(
                LabMember.lab_id == lab_id,
                LabMember.user_id == claims.user_id,
                LabMember.is_accepted == True
            )
        )
        if not lab_member_result.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Access denied.")

        result = await db.execute(
            select(LabSummary, User)
            .join(User, User.id == LabSummary.created_by)
            .where(LabSummary.lab_id == lab_id)
            .order_by(LabSummary.created_at.desc())
            .limit(1)
        )
        row = result.first()
        if not row:
            raise HTTPException(status_code=404, detail="No summaries found")
        summary, user = row
        return LabSummaryContentResponse(
            id=summary.id,
            lab_id=summary.lab_id,
            session_id=summary.session_id,
            created_by=summary.created_by,
            created_by_name=user.name if user else "Unknown",
            created_at=summary.created_at,
            summary_json=summary.summary_json,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching last summary: {e}")
        raise HTTPException(status_code=500, detail="Internal server error while fetching last summary")


@router.get("/summary/list", response_model=LabSummaryListResponse)
async def list_summaries(
    lab_id: int,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    try:
        # Verify membership
        lab_member_result = await db.execute(
            select(LabMember).where(
                LabMember.lab_id == lab_id,
                LabMember.user_id == claims.user_id,
                LabMember.is_accepted == True
            )
        )
        if not lab_member_result.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Access denied.")

        result = await db.execute(
            select(LabSummary, User)
            .join(User, User.id == LabSummary.created_by)
            .where(LabSummary.lab_id == lab_id)
            .order_by(LabSummary.created_at.desc())
        )
        rows = result.all()
        items = [
            LabSummaryItem(
                id=summary.id,
                session_id=summary.session_id,
                created_at=summary.created_at,
                created_by=summary.created_by,
                created_by_name=user.name if user else "Unknown",
            )
            for summary, user in rows
        ]
        return LabSummaryListResponse(lab_id=lab_id, summaries=items)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing summaries: {e}")
        raise HTTPException(status_code=500, detail="Internal server error while listing summaries")


@router.get("/summary/{summary_id}", response_model=LabSummaryContentResponse)
async def get_summary_by_id(
    summary_id: int,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    try:
        result = await db.execute(
            select(LabSummary, User)
            .join(User, User.id == LabSummary.created_by)
            .where(LabSummary.id == summary_id)
        )
        row = result.first()
        if not row:
            raise HTTPException(status_code=404, detail="Summary not found")
        summary, user = row

        # Verify membership to the lab of this summary
        lab_member_result = await db.execute(
            select(LabMember).where(
                LabMember.lab_id == summary.lab_id,
                LabMember.user_id == claims.user_id,
                LabMember.is_accepted == True
            )
        )
        if not lab_member_result.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="Access denied.")

        return LabSummaryContentResponse(
            id=summary.id,
            lab_id=summary.lab_id,
            session_id=summary.session_id,
            created_by=summary.created_by,
            created_by_name=user.name if user else "Unknown",
            created_at=summary.created_at,
            summary_json=summary.summary_json,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching summary by id: {e}")
        raise HTTPException(status_code=500, detail="Internal server error while fetching summary")

