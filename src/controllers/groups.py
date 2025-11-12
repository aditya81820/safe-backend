# services/group_service.py
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from src.database_models.rdbms_models.user import  User
from src.database_models.rdbms_models.lab_group_manage import Group, GroupMember
from typing import List, Dict
import logging
from src.database_models.rdbms_models.lab_group_manage import GroupRole

logger = logging.getLogger(__name__)

class GroupService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def handle_group_creation(
        self,
        name: str,
        creator_id: int,
        description: str = None,
        invite_emails: List[str] = None
    ) -> Dict:
        """
        Single function that handles all group creation logic:
        1. Creates the group
        2. Adds creator as admin
        3. Processes invitations
        Returns dict with results
        """
        # Create group
        group = Group(
            name=name,
            description=description,
            created_by=creator_id
        )
        self.db.add(group)
        await self.db.commit()
        await self.db.refresh(group)

        # Add creator as admin
        self.db.add(GroupMember(
            group_id=group.id,
            user_id=creator_id,
            role=GroupRole.ADMIN,
            invited_by=creator_id,
            is_accepted=True
        ))

        # Process invitations
        valid_emails = []
        invalid_emails = []
        
        if invite_emails:
            for email in invite_emails:
                user = await self.db.execute(
                    select(User).filter(User.email == email)
                )
                user = user.scalars().first()
                
                if not user or user.id == creator_id:
                    invalid_emails.append(email)
                    continue
                
                # Check if already member
                existing = await self.db.execute(
                    select(GroupMember).filter(
                        GroupMember.group_id == group.id,
                        GroupMember.user_id == user.id
                    ))
                if not existing.scalars().first():
                    self.db.add(GroupMember(
                        group_id=group.id,
                        user_id=user.id,
                        role= GroupRole.MEMBER,
                        invited_by=creator_id,
                        is_accepted=False
                    ))
                    valid_emails.append(email)
                else:
                    invalid_emails.append(email)
            
            await self.db.commit()

        return {
            "group": group,
            "valid_emails": valid_emails,
            "invalid_emails": invalid_emails
        }
    
    async def get_user_groups_details(self, user_id: int):
        """
        Returns details for all groups the user is a member of:
        - group name, description
        - labs (lab name)
        - accepted/pending members count
        - member details: name, email, created_at, is_accepted
        """
        from src.database_models.rdbms_models.lab_group_manage import Lab, GroupMember
        from src.database_models.rdbms_models.user import User
        result = []
        # Get all group memberships for this user
        memberships = await self.db.execute(
            select(GroupMember).filter(GroupMember.user_id == user_id, GroupMember.is_accepted == True)
        )
        memberships = memberships.scalars().all()
        group_ids = [m.group_id for m in memberships]
        if not group_ids:
            return []
        # Get all groups
        groups = await self.db.execute(
            select(Group).filter(Group.id.in_(group_ids))
        )
        groups = groups.scalars().all()
        for group in groups:
            # Get labs for this group
            labs = await self.db.execute(
                select(Lab).filter(Lab.group_id == group.id)
            )
            labs = labs.scalars().all()
            lab_names = [lab.name for lab in labs]
            # Get all members for this group
            members = await self.db.execute(
                select(GroupMember, User).join(User, GroupMember.user_id == User.id).filter(GroupMember.group_id == group.id)
            )
            members = members.all()
            accepted = [m for m in members if m[0].is_accepted]
            pending = [m for m in members if not m[0].is_accepted]
            member_details = [
                {
                    "name": m[1].name,
                    "email": m[1].email,
                    "created_at": m[0].created_at,
                    "is_accepted": m[0].is_accepted
                } for m in members
            ]
            result.append({
                "group_id": group.id,
                "group_name": group.name,
                "description": group.description,
                "labs": lab_names,
                "accepted_members_count": len(accepted),
                "pending_members_count": len(pending),
                "members": member_details
            })
        return result

