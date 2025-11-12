from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import List, Optional
from src.db import get_db
from src.database_models.rdbms_models.user import User
from src.auth.jwt_claims import standard_claims
from src.controllers.labs import LabService
from src.services.email import send_lab_invites
import logging
from src.validation_models.lab import LabContributeTokensRequest, LabCreateRequest, LabCreateResponse, LabInviteMembersRequest, LabResponse, LabUpdateRequest
from src.validation_models.jwt_claims import JWTClaims
from sqlalchemy.future import select
from src.database_models.rdbms_models.lab_group_manage import GroupMember, Lab, LabMember, LLMChat, LLMChatMessage
from src.database_models.rdbms_models.chat import ChatRole
from sqlalchemy.orm import selectinload




router = APIRouter()

@router.post("/", response_model=LabCreateResponse)
async def create_lab(
    request: LabCreateRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Create a new lab with optional invitations"""
    service = LabService(db)
    # Find User by ID
    user = await db.get(User, claims.user_id)
    
    # Create the lab
    result = await service.create_lab_with_tokens(
        name=request.name,
        creator_id=claims.user_id,
        account_id=claims.account_id,  # Pass account_id
        min_token_contribution=request.min_token_contribution,
        group_id=request.group_id,
        description=request.description
    )
    lab = result["lab"]

    # Process invitations if any
    invite_result = {"valid_emails": [], "invalid_emails": []}
    if request.invite_emails:
        invite_result = await service.invite_to_lab(
            lab_id=lab.id,
            inviter_id=claims.user_id,
            emails=request.invite_emails
        )

        # Send invitation emails in background
        if invite_result["valid_emails"]:
            background_tasks.add_task(
                send_lab_invites,
                emails=invite_result["valid_emails"],
                lab_name=lab.name,
                inviter_name=user.name,
                min_tokens=lab.min_token_contribution
            )

    return {
        "id": lab.id,
        "name": lab.name,
        "description": lab.description,
        "created_by": lab.created_by,
        "group_id": lab.group_id,
        "min_token_contribution": lab.min_token_contribution,
        "invited_count": len(invite_result["valid_emails"]),
        "invalid_emails": invite_result["invalid_emails"]
    }

@router.get("/my-labs", response_model=List[LabResponse])
async def get_user_labs(
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch all labs for the current user with:
    - Direct invitees who accepted
    - All group members if lab is group-associated
    - Token metrics
    Only labs where the user has accepted the invite are shown.
    """
    # Get all labs where user is a member and has accepted
    labs_query = (
        select(Lab)
        .join(LabMember, LabMember.lab_id == Lab.id)
        .where(LabMember.user_id == claims.user_id)
        .where(LabMember.is_accepted == True)
        .order_by(Lab.created_at.desc())
    )
    
    result = await db.execute(labs_query)
    labs = result.scalars().all()
    
    lab_responses = []
    for lab in labs:
        # Count direct invitees who accepted
        total_members = await db.execute(
            select(func.count())
            .select_from(LabMember)
            .where(LabMember.lab_id == lab.id)
            .where(LabMember.is_accepted == True)
        )
        total_members = total_members.scalar()
        
        
        lab_responses.append(LabResponse(
            id=lab.id,
            name=lab.name,
            description=lab.description,
            is_active=lab.is_active,
            created_at=lab.created_at,
            created_by=lab.created_by,
            total_members=total_members,
            total_tokens=lab.total_tokens,
            remaining_tokens=lab.token_left,
            min_contribution=lab.min_token_contribution
        ))
    
    return lab_responses

@router.get("/created-by-me-labs", response_model=List[LabResponse])
async def get_created_by_me_labs(
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch all labs created by the current user with:
    - Total members who accepted
    - Token metrics
    - Lab status and details
    """
    # Get all labs where user is the creator
    labs_query = (
        select(Lab)
        .where(Lab.created_by == claims.user_id)
        .order_by(Lab.created_at.desc())
    )
    
    result = await db.execute(labs_query)
    labs = result.scalars().all()
    
    lab_responses = []
    for lab in labs:
        # Count members who accepted
        total_members = await db.execute(
            select(func.count())
            .select_from(LabMember)
            .where(LabMember.lab_id == lab.id)
            .where(LabMember.is_accepted == True)
        )
        total_members = total_members.scalar()
        
        lab_responses.append(LabResponse(
            id=lab.id,
            name=lab.name,
            description=lab.description,
            is_active=lab.is_active,
            created_at=lab.created_at,
            created_by=lab.created_by,
            total_members=total_members,
            total_tokens=lab.total_tokens,
            remaining_tokens=lab.token_left,
            min_contribution=lab.min_token_contribution
        ))
    
    return lab_responses

@router.get("/{lab_id}/sessions")
async def get_lab_sessions(lab_id: int, db: AsyncSession = Depends(get_db), claims: JWTClaims = Depends(standard_claims)):
    """
    Fetch all LLMChat sessions for a given lab, ordered by creation time (desc)
    """
    sessions_query = (
        select(LLMChat)
        .where(LLMChat.lab_id == lab_id)
        .order_by(LLMChat.created_at.desc())
    )
    result = await db.execute(sessions_query)
    sessions = result.scalars().all()
    return [
        {
            "id": s.id,
            "session_id": s.session_id,
            "title": s.title,
            "created_by": s.created_by,
            "created_at": s.created_at,
            "is_active": s.is_active
        }
        for s in sessions
    ]

@router.get("/sessions/{session_id}/messages")
async def get_session_messages(session_id: int, db: AsyncSession = Depends(get_db), claims: JWTClaims = Depends(standard_claims)):
    """
    Fetch all messages for a given LLMChat session, ordered by creation time (asc)
    """
    messages_query = (
        select(LLMChatMessage)
        .options(selectinload(LLMChatMessage.user))
        .where(LLMChatMessage.chat_id == session_id)
        .order_by(LLMChatMessage.created_at.asc())
    )
    result = await db.execute(messages_query)
    messages = result.scalars().all()
    return [
        {
            "id": m.id,
            "chat_id": m.chat_id,
            "user_id": m.user_id,
            "user_name": m.user.name,
            "text": m.content,
            "role": m.role.value if hasattr(m.role, 'value') else m.role,
            "tokensUsed": m.tokens_used,
            "timestamp": m.created_at
        }
        for m in messages
    ]

@router.get("/{lab_id}/members")
async def get_lab_accepted_members(lab_id: int, db: AsyncSession = Depends(get_db), claims: JWTClaims = Depends(standard_claims)):
    """
    Return accepted members of a lab, the tokens contributed by them, and the name of the creator.
    """
    # Get lab and creator
    lab_query = (
        select(Lab)
        .options(selectinload(Lab.creator))
        .where(Lab.id == lab_id)
    )
    lab_result = await db.execute(lab_query)
    lab = lab_result.scalar_one_or_none()
    creator_name = lab.creator.name if lab and hasattr(lab, 'creator') and lab.creator else None

    # Get accepted members
    members_query = (
        select(LabMember)
        .options(selectinload(LabMember.user))
        .where(LabMember.lab_id == lab_id)
        .where(LabMember.is_accepted == True)
    )
    result = await db.execute(members_query)
    members = result.scalars().all()
    return {
        "creator_name": creator_name,
        "members": [
            {
                "user_id": m.user_id,
                "user_name": m.user.name if m.user else None,
                "tokens_contributed": m.tokens_contributed
            }
            for m in members
        ]
    }

@router.get("/my-pending-requests")
async def get_my_pending_requests(db: AsyncSession = Depends(get_db), claims: JWTClaims = Depends(standard_claims)):
    """
    Return all pending lab and group membership requests for the current user, including who invited them (name and id).
    """
    # Pending lab requests
    pending_labs_query = (
        select(LabMember)
        .options(selectinload(LabMember.lab), selectinload(LabMember.inviter))
        .where(LabMember.user_id == claims.user_id)
        .where(LabMember.is_accepted == False)
    )
    lab_result = await db.execute(pending_labs_query)
    pending_labs = lab_result.scalars().all()

    # Pending group requests
    pending_groups_query = (
        select(GroupMember)
        .options(selectinload(GroupMember.group), selectinload(GroupMember.inviter))
        .where(GroupMember.user_id == claims.user_id)
        .where(GroupMember.is_accepted == False)
    )
    group_result = await db.execute(pending_groups_query)
    pending_groups = group_result.scalars().all()

    return {
        "pending_labs": [
            {
                "invited_by": m.invited_by,
                "tokens_required": m.lab.min_token_contribution,
                "invited_by_name": m.inviter.name if hasattr(m, 'inviter') and m.inviter else None,
                "lab_id": m.lab_id,
                "lab_name": m.lab.name if m.lab else None
            }
            for m in pending_labs
        ],
        "pending_groups": [
            {
                "invited_by": m.invited_by,
                "invited_by_name": m.inviter.name if hasattr(m, 'inviter') and m.inviter else None,
                "group_id": m.group_id,
                "group_name": m.group.name if m.group else None
            }
            for m in pending_groups
        ]
    }

class LabInviteResponseRequest(BaseModel):
    lab_id: int
    action: str  # 'accept' or 'reject'

@router.post("/labs/respond-invite")
async def respond_lab_invite(
    request: LabInviteResponseRequest,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Accept or reject a lab invitation for the current user.
    On accept, verify token balance, deduct tokens, and create LabTokenTransaction.
    """
    from src.services.token_service import TokenService
    from src.database_models.rdbms_models.lab_group_manage import LabTokenTransaction, LabTokenTransactionType
    if request.action not in ["accept", "reject"]:
        return {"error": "Invalid action. Must be 'accept' or 'reject'."}

    stmt = select(LabMember).where(LabMember.lab_id == request.lab_id, LabMember.user_id == claims.user_id)
    result = await db.execute(stmt)
    lab_member = result.scalar_one_or_none()
    if not lab_member:
        return {"error": "No pending invite found for this lab and user."}

    if request.action == "accept":
        if lab_member.is_accepted:
            return {"message": "Lab invite already accepted."}
        # Get lab and verify token contribution
        lab = await db.get(Lab, request.lab_id)
        if not lab:
            return {"error": "Lab not found."}
        min_contribution = lab.min_token_contribution
        token_service = TokenService()
        # Verify and deduct tokens
        try:
            transaction = await token_service.verify_and_deduct_tokens(
                user_id=claims.user_id,
                account_id=claims.account_id,
                amount=min_contribution
            )
        except Exception as e:
            return {"error": str(e)}
        # Mark as accepted and update tokens_contributed
        lab_member.is_accepted = True
        lab_member.tokens_contributed = min_contribution
        # Update lab totals
        lab.total_tokens += min_contribution
        lab.token_left += min_contribution
        # Create LabTokenTransaction
        lab_token_tx = LabTokenTransaction(
            user_id=claims.user_id,
            lab_id=lab.id,
            amount=min_contribution,
            transaction_type=LabTokenTransactionType.CONTRIBUTION,
            balance_after=lab.token_left
        )
        db.add(lab_token_tx)
        await db.commit()
        return {"message": "Lab invite accepted and tokens contributed."}
    else:
        if lab_member.is_accepted:
            return {"message": "Lab invite already accepted, cannot reject."}
        await db.delete(lab_member)
        await db.commit()
        return {"message": "Lab invite rejected and removed."}



@router.post("/labs/invite-members")
async def invite_lab_members(
    request: LabInviteMembersRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Invite a list of users to a lab by email. Uses LabService for business logic and permission checks. Sends emails to valid invitees.
    """
    service = LabService(db)
    result = await service.invite_to_lab(
        lab_id=request.lab_id,
        inviter_id=claims.user_id,
        emails=request.emails
    )
    # Send invitation emails in background if any valid
    if result["valid_emails"]:
        lab = await db.get(Lab, request.lab_id)
        inviter = await db.get(User, claims.user_id)
        background_tasks.add_task(
            send_lab_invites,
            emails=result["valid_emails"],
            lab_name=lab.name if lab else None,
            inviter_name=inviter.name if inviter else None,
            min_tokens=lab.min_token_contribution if lab else None
        )
    return result


@router.post("/labs/contribute-tokens")
async def contribute_tokens(
    request: LabContributeTokensRequest,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Contribute more tokens to a lab. Handles token deduction, updates, and transaction logging.
    """
    from src.services.token_service import TokenService
    from src.database_models.rdbms_models.lab_group_manage import LabTokenTransaction, LabTokenTransactionType
    # Check membership
    member_result = await db.execute(
        select(LabMember).where(
            LabMember.lab_id == request.lab_id,
            LabMember.user_id == claims.user_id,
            LabMember.is_accepted == True
        )
    )
    lab_member = member_result.scalar_one_or_none()
    if not lab_member:
        return {"error": "You are not an accepted member of this lab."}
    # Get lab
    lab = await db.get(Lab, request.lab_id)
    if not lab:
        return {"error": "Lab not found."}
    # Deduct tokens
    token_service = TokenService()
    try:
        transaction = await token_service.verify_and_deduct_tokens(
            user_id=claims.user_id,
            account_id=claims.account_id,
            amount=request.amount
        )
    except Exception as e:
        return {"error": str(e)}
    # Update member and lab
    lab_member.tokens_contributed += request.amount
    lab.total_tokens += request.amount
    lab.token_left += request.amount
    # Log transaction
    lab_token_tx = LabTokenTransaction(
        user_id=claims.user_id,
        lab_id=lab.id,
        amount=request.amount,
        transaction_type=LabTokenTransactionType.CONTRIBUTION,
        balance_after=lab.token_left
    )
    db.add(lab_token_tx)
    await db.commit()
    return {"message": f"Contributed {request.amount} tokens to lab {lab.name}."}

@router.patch("/{lab_id}")
async def update_lab(
    lab_id: int,
    request: LabUpdateRequest,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Update lab name, description, or min_token_contribution. Only the creator can update.
    """
    service = LabService(db)
    lab = await service.update_lab(
        lab_id=lab_id,
        user_id=claims.user_id,
        name=request.name,
        description=request.description,
        min_token_contribution=request.min_token_contribution
    )
    return {
        "id": lab.id,
        "name": lab.name,
        "description": lab.description,
        "min_token_contribution": lab.min_token_contribution
    }

@router.post("/{lab_id}/archive")
async def archive_lab(
    lab_id: int,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Archive a lab (set is_active=False). Only the creator can archive.
    """
    service = LabService(db)
    lab = await service.archive_lab(lab_id=lab_id, user_id=claims.user_id)
    return {
        "id": lab.id,
        "is_active": lab.is_active
    }