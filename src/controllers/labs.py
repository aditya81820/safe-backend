# services/group_service.py
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from src.database_models.rdbms_models.user import  User
from typing import List, Dict, Optional
import logging
from src.database_models.rdbms_models.lab_group_manage import LLMChat, Lab, LabTokenTransaction, LabTokenTransactionType
from fastapi import HTTPException, status
from datetime import datetime
from src.database_models.rdbms_models.lab_group_manage import LabRole, LabMember, GroupMember
from src.services.token_service import TokenService
from uuid import uuid4


logger = logging.getLogger(__name__)

class LabService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.token_service = TokenService()
    
    async def create_lab_with_tokens(
        self,
        name: str,
        creator_id: int,
        account_id: int,  # Added account_id
        min_token_contribution: int,
        group_id: Optional[int] = None,
        description: Optional[str] = None
    ) -> Dict:
        
        transaction = await self.token_service.verify_and_deduct_tokens(
            user_id=creator_id,
            account_id=account_id,
            amount=min_token_contribution
        )
        
        lab = Lab(
            name=name,
            description=description,
            created_by=creator_id,
            group_id=group_id,
            min_token_contribution=min_token_contribution,
            token_left=min_token_contribution, # Initialize with contribution amount
            total_tokens=min_token_contribution,  # Initialize total tokens contributed
        )
        self.db.add(lab)
        await self.db.flush()  # <-- Add this line
        await self.db.refresh(lab)

        

        labTransaction = LabTokenTransaction(
            user_id=creator_id,
            lab_id=lab.id,
            amount=min_token_contribution,
            transaction_type=LabTokenTransactionType.CREATION,
            balance_after=min_token_contribution
        )
        sessionid = str(uuid4())

        lab_chat = LLMChat(
            lab_id=lab.id,
            session_id=sessionid,
            title=f"Lab {lab.id} Session {datetime.utcnow().isoformat()}",
            created_by=creator_id,
            is_active=True
        )

        self.db.add(lab_chat)

        self.db.add(labTransaction)        
        
        
        await self.db.commit()
        await self.db.refresh(lab)

        # Add creator as admin member
        member = LabMember(
            lab_id=lab.id,
            user_id=creator_id,
            role=LabRole.ADMIN,
            invited_by=creator_id,
            is_accepted=True,
            tokens_contributed=min_token_contribution
        )
        self.db.add(member)

        # If group_id is provided, add all group members as lab members (except creator)
        if group_id:
            result = await self.db.execute(
                select(GroupMember).filter(GroupMember.group_id == group_id)
            )
            group_members = result.scalars().all()
            for gm in group_members:
                if gm.user_id == creator_id:
                    continue  # Skip creator, already added as admin
                lab_member = LabMember(
                    lab_id=lab.id,
                    user_id=gm.user_id,
                    role=LabRole.SCIENTIST,
                    invited_by=creator_id,
                    is_accepted=False,
                    tokens_contributed=0
                )
                self.db.add(lab_member)

        await self.db.commit()

        return {
            "lab": lab,
            "transaction": transaction
        }

    async def invite_to_lab(
        self,
        lab_id: int,
        inviter_id: int,
        emails: List[str]
    ) -> Dict[str, List[str]]:
        """Process lab invitations and return valid/invalid emails"""
        lab = await self.db.get(Lab, lab_id)
        if not lab:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Lab not found"
            )

        # Verify inviter has permission
        inviter_membership = await self.db.execute(
            select(LabMember).filter(
                LabMember.lab_id == lab_id,
                LabMember.user_id == inviter_id,
                LabMember.role == LabRole.ADMIN,
            )
        )
        if not inviter_membership.scalars().first():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only lab admins can invite members"
            )

        valid_emails = []
        invalid_emails = []

        for email in emails:
            result = await self.db.execute(
                select(User).filter(User.email == email)
            )
            user = result.scalars().first()
            if not user or user.id == inviter_id:
                invalid_emails.append(email)
                continue

            # Check existing membership
            existing_member = await self.db.execute(
                select(LabMember).filter(
                    LabMember.lab_id == lab_id,
                    LabMember.user_id == user.id
                )
            )
            if not existing_member.scalars().first():
                member = LabMember(
                    lab_id=lab_id,
                    user_id=user.id,
                    role=LabRole.SCIENTIST,
                    invited_by=inviter_id,
                    is_accepted=False,
                    tokens_contributed=0
                )
                self.db.add(member)
                valid_emails.append(email)
            else:
                invalid_emails.append(email)

        await self.db.commit()
        return {"valid_emails": valid_emails, "invalid_emails": invalid_emails}

    async def update_lab(self, lab_id: int, user_id: int, name: Optional[str] = None, description: Optional[str] = None, min_token_contribution: Optional[int] = None):
        lab = await self.db.get(Lab, lab_id)
        if not lab:
            raise HTTPException(status_code=404, detail="Lab not found")
        if lab.created_by != user_id:
            raise HTTPException(status_code=403, detail="Only the creator can update the lab")
        updated = False
        if name is not None:
            lab.name = name
            updated = True
        if description is not None:
            lab.description = description
            updated = True
        if min_token_contribution is not None:
            lab.min_token_contribution = min_token_contribution
            updated = True
        if updated:
            await self.db.commit()
            await self.db.refresh(lab)
        return lab

    async def archive_lab(self, lab_id: int, user_id: int):
        lab = await self.db.get(Lab, lab_id)
        if not lab:
            raise HTTPException(status_code=404, detail="Lab not found")
        if lab.created_by != user_id:
            raise HTTPException(status_code=403, detail="Only the creator can archive the lab")
        if not lab.is_active:
            return lab  # Already archived
        lab.is_active = False
        await self.db.commit()
        await self.db.refresh(lab)
        return lab