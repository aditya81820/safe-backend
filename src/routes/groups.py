# api/endpoints/groups.py
from fastapi import APIRouter, Depends
from src.controllers.groups import GroupService
from src.db import get_db
from src.auth.jwt_claims import JWTClaims, standard_claims

from sqlalchemy.ext.asyncio import AsyncSession
from src.validation_models.groups import GroupCreateRequest
from pydantic import BaseModel
from sqlalchemy.future import select


router = APIRouter()

class GroupInviteResponseRequest(BaseModel):
    group_id: int
    action: str  # 'accept' or 'reject'


@router.post("/groups")
async def create_group(
    request: GroupCreateRequest,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    service = GroupService(db)
    
    # Handle all logic in one call
    result = await service.handle_group_creation(
        name=request.name,
        creator_id=claims.user_id,
        description=request.description,
        invite_emails=request.invite_emails
    )

    return {
        "group_id": result["group"].id,
        "invited_count": len(result["valid_emails"]),
        "invalid_emails": result["invalid_emails"]
    }

@router.get("/my-groups")
async def get_my_groups(
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    service = GroupService(db)
    groups = await service.get_user_groups_details(user_id=claims.user_id)
    return {"groups": groups}

@router.post("/groups/respond-invite")
async def respond_group_invite(
    request: GroupInviteResponseRequest,
    db: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Accept or reject a group invitation for the current user.
    """
    from src.database_models.rdbms_models.lab_group_manage import GroupMember
    if request.action not in ["accept", "reject"]:
        return {"error": "Invalid action. Must be 'accept' or 'reject'."}

    stmt = select(GroupMember).where(GroupMember.group_id == request.group_id, GroupMember.user_id == claims.user_id)
    result = await db.execute(stmt)
    group_member = result.scalar_one_or_none()
    if not group_member:
        return {"error": "No pending invite found for this group and user."}

    if request.action == "accept":
        if group_member.is_accepted:
            return {"message": "Group invite already accepted."}
        group_member.is_accepted = True
        await db.commit()
        return {"message": "Group invite accepted."}
    else:
        if group_member.is_accepted:
            return {"message": "Group invite already accepted, cannot reject."}
        await db.delete(group_member)
        await db.commit()
        return {"message": "Group invite rejected and removed."}