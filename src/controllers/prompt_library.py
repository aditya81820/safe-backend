import logging
from typing import Dict, List, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import and_, case, desc, distinct, func, literal
from sqlalchemy.orm import aliased
from src.database_models.rdbms_models.prompt_library import Prompt, PromptComment, PromptFork, PromptLike, PromptShare, PromptVisibility, UserFollow
from datetime import datetime, timedelta ,timezone
from src.database_models.rdbms_models.user import User
from src.validation_models.prompt_library import PromptSortOption


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class PromptLibraryController:
    def __init__(self, db_session: AsyncSession) -> None:
        """
        Initialize the PromptLibraryController.
        
        Args:
            db_session: The database session for database operations
        """
        self.db_session = db_session

    async def create_prompt(
        self,
        title: str,
        description: str,
        user_id: int,
        visibility: PromptVisibility = PromptVisibility.PRIVATE,
        recommended_model: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create a new prompt in the library.
        
        Args:
            title: Title of the prompt
            description: Description/content of the prompt
            user_id: ID of the user creating the prompt
            visibility: Visibility of the prompt (public/private)
            
        Returns:
            Dictionary with success status and created prompt data
        """
        try:
            new_prompt = Prompt(
                title=title,
                description=description,
                visibility=visibility,
                user_id=user_id,
                is_deleted=False,
                like_count=0,
                recommended_model=recommended_model
            )
            
            self.db_session.add(new_prompt)
            await self.db_session.commit()
            await self.db_session.refresh(new_prompt)
            
            return {
                "success": True,
                "message": "Prompt created successfully",
                "prompt": {
                    "id": new_prompt.id,
                    "title": new_prompt.title,
                    "description": new_prompt.description,
                    "visibility": new_prompt.visibility.value,
                    "user_id": new_prompt.user_id,
                    "created_at": new_prompt.created_at.isoformat() if new_prompt.created_at else None,
                    "like_count": new_prompt.like_count,
                    "recommended_model": new_prompt.recommended_model
                }
            }
            
        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error creating prompt: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": f"Error creating prompt: {str(e)}"
            }
        


    async def get_public_prompts(
        self,
        sort_option: PromptSortOption = PromptSortOption.NEWEST,
        current_user_id: Optional[int] = None,
        limit: int = 10,
        offset: int = 0
    ) -> dict:
        try:
            sort_column = {
                PromptSortOption.NEWEST: Prompt.created_at.desc(),
                PromptSortOption.OLDEST: Prompt.created_at.asc(),
                PromptSortOption.MOST_LIKED: Prompt.like_count.desc(),
                PromptSortOption.MOST_COMMENTED: func.count(distinct(PromptComment.id)).desc(),
                PromptSortOption.MOST_FORKED: func.count(distinct(PromptFork.id)).desc()
            }[sort_option]

            # Subquery to check if current user follows each prompt's creator
            is_following_subq = (
                select(
                    UserFollow.following_id.label("creator_id"),
                    literal(True).label("is_following")
                )
                .where(UserFollow.follower_id == current_user_id)
                .subquery()
            )

            stmt = (
                select(
                    Prompt.id,
                    Prompt.title,
                    Prompt.description,
                    Prompt.visibility,
                    Prompt.created_at,
                    Prompt.like_count,
                    Prompt.user_id,
                    Prompt.recommended_model,
                    func.count(distinct(PromptComment.id)).label("comment_count"),
                    func.count(distinct(PromptFork.id)).label("fork_count"),
                    User.name.label("creator_name"),
                    func.count(
                        distinct(case((PromptLike.user_id == current_user_id, PromptLike.id),))
                    ).label("is_liked"),
                    # Modified to return true if current user is the creator
                    case(
                        (Prompt.user_id == current_user_id, True),
                        else_=func.coalesce(is_following_subq.c.is_following, False)
                    ).label("is_following")
                )
                .join(User, Prompt.user_id == User.id)
                .outerjoin(PromptComment, and_(
                    PromptComment.prompt_id == Prompt.id,
                    PromptComment.is_deleted == False
                ))
                .outerjoin(PromptFork, PromptFork.original_prompt_id == Prompt.id)
                .outerjoin(PromptLike, PromptLike.prompt_id == Prompt.id)
                .outerjoin(
                    is_following_subq,
                    is_following_subq.c.creator_id == Prompt.user_id
                )
                .where(Prompt.visibility == PromptVisibility.PUBLIC)
                .where(Prompt.is_deleted == False)
                .group_by(
                    Prompt.id, 
                    User.name, 
                    Prompt.title, 
                    Prompt.description, 
                    Prompt.visibility, 
                    Prompt.created_at, 
                    Prompt.like_count, 
                    Prompt.user_id,
                    Prompt.recommended_model,
                    is_following_subq.c.is_following  # Include in group by
                )
                .order_by(sort_column)
                .limit(limit)
                .offset(offset)
            )

            result = await self.db_session.execute(stmt)
            prompts = result.all()

            count_stmt = (
                select(func.count(Prompt.id))
                .where(Prompt.visibility == PromptVisibility.PUBLIC)
                .where(Prompt.is_deleted == False)
            )
            total = (await self.db_session.execute(count_stmt)).scalar()

            return {
                "prompts": [
                    {
                        "id": prompt.id,
                        "title": prompt.title,
                        "description": prompt.description,
                        "visibility": prompt.visibility.value,
                        "created_at": prompt.created_at.isoformat() if prompt.created_at else None,
                        "like_count": prompt.like_count,
                        "comment_count": prompt.comment_count,
                        "fork_count": prompt.fork_count,
                        "creator": {
                            "user_id": prompt.user_id,
                            "name": prompt.creator_name
                        },
                        "is_liked": bool(prompt.is_liked),
                        "is_following": bool(prompt.is_following) if current_user_id else False,
                        "recommended_model": prompt.recommended_model
                    }
                    for prompt in prompts
                ],
                "meta": {
                    "total": total,
                    "limit": limit,
                    "offset": offset,
                    "has_next": (offset + limit) < total
                }
            }

        except Exception as e:
            logger.error(f"Error fetching public prompts: {str(e)}", exc_info=True)
            return {"items": [], "meta": {"total": 0, "limit": limit, "offset": offset, "has_next": False}}
        
    async def get_org_prompts(
        self,
        sort_option: PromptSortOption = PromptSortOption.NEWEST,
        current_user_id: Optional[int] = None,
        account_id: Optional[int] = None,
        limit: int = 10,
        offset: int = 0
    ) -> dict:
        try:
            sort_column = {
                PromptSortOption.NEWEST: Prompt.created_at.desc(),
                PromptSortOption.OLDEST: Prompt.created_at.asc(),
                PromptSortOption.MOST_LIKED: Prompt.like_count.desc(),
                PromptSortOption.MOST_COMMENTED: func.count(distinct(PromptComment.id)).desc(),
                PromptSortOption.MOST_FORKED: func.count(distinct(PromptFork.id)).desc()
            }[sort_option]

            # Subquery to check if current user follows each prompt's creator
            is_following_subq = (
                select(
                    UserFollow.following_id.label("creator_id"),
                    literal(True).label("is_following")
                )
                .where(UserFollow.follower_id == current_user_id)
                .subquery()
            )

            stmt = (
                select(
                    Prompt.id,
                    Prompt.title,
                    Prompt.description,
                    Prompt.visibility,
                    Prompt.created_at,
                    Prompt.like_count,
                    Prompt.user_id,
                    Prompt.recommended_model,
                    func.count(distinct(PromptComment.id)).label("comment_count"),
                    func.count(distinct(PromptFork.id)).label("fork_count"),
                    User.name.label("creator_name"),
                    func.count(
                        distinct(case((PromptLike.user_id == current_user_id, PromptLike.id),))
                    ).label("is_liked"),
                    # Modified to return true if current user is the creator
                    case(
                        (Prompt.user_id == current_user_id, True),
                        else_=func.coalesce(is_following_subq.c.is_following, False)
                    ).label("is_following")
                )
                .join(User, Prompt.user_id == User.id)
                .outerjoin(PromptComment, and_(
                    PromptComment.prompt_id == Prompt.id,
                    PromptComment.is_deleted == False
                ))
                .outerjoin(PromptFork, PromptFork.original_prompt_id == Prompt.id)
                .outerjoin(PromptLike, PromptLike.prompt_id == Prompt.id)
                .outerjoin(
                    is_following_subq,
                    is_following_subq.c.creator_id == Prompt.user_id
                )
                .where(Prompt.visibility == PromptVisibility.ORG)
                .where(Prompt.is_deleted == False)
                .where(User.account_id == account_id)  # Filter by account ID
                .group_by(
                    Prompt.id, 
                    User.name, 
                    Prompt.title, 
                    Prompt.description, 
                    Prompt.visibility, 
                    Prompt.created_at, 
                    Prompt.like_count, 
                    Prompt.user_id,
                    Prompt.recommended_model,
                    is_following_subq.c.is_following  # Include in group by
                )
                .order_by(sort_column)
                .limit(limit)
                .offset(offset)
            )

            result = await self.db_session.execute(stmt)
            prompts = result.all()

            count_stmt = (
                select(func.count(Prompt.id))
                .where(Prompt.visibility == PromptVisibility.PUBLIC)
                .where(Prompt.is_deleted == False)
            )
            total = (await self.db_session.execute(count_stmt)).scalar()

            return {
                "prompts": [
                    {
                        "id": prompt.id,
                        "title": prompt.title,
                        "description": prompt.description,
                        "visibility": prompt.visibility.value,
                        "created_at": prompt.created_at.isoformat() if prompt.created_at else None,
                        "like_count": prompt.like_count,
                        "comment_count": prompt.comment_count,
                        "fork_count": prompt.fork_count,
                        "creator": {
                            "user_id": prompt.user_id,
                            "name": prompt.creator_name
                        },
                        "is_liked": bool(prompt.is_liked),
                        "is_following": bool(prompt.is_following) if current_user_id else False,
                        "recommended_model": prompt.recommended_model
                    }
                    for prompt in prompts
                ],
                "meta": {
                    "total": total,
                    "limit": limit,
                    "offset": offset,
                    "has_next": (offset + limit) < total
                }
            }

        except Exception as e:
            logger.error(f"Error fetching public prompts: {str(e)}", exc_info=True)
            return {"items": [], "meta": {"total": 0, "limit": limit, "offset": offset, "has_next": False}}


    async def get_trending_prompts(
        self,
        current_user_id: Optional[int] = None,
        limit: int = 10,
        offset: int = 0
    ) -> dict:
        try:
            # Define recent time range (last 24 hours)
            recent_time = datetime.now(timezone.utc) - timedelta(hours=24)

            # Subquery to count likes in the last 24 hours
            recent_likes_subq = (
                select(
                    PromptLike.prompt_id.label("prompt_id"),
                    func.count(PromptLike.id).label("recent_like_count")
                )
                .where(PromptLike.created_at >= recent_time)
                .group_by(PromptLike.prompt_id)
                .subquery()
            )

            # Subquery to check if current user follows a prompt's creator
            is_following_subq = (
                select(
                    UserFollow.following_id.label("creator_id"),
                    literal(True).label("is_following")
                )
                .where(UserFollow.follower_id == current_user_id)
                .subquery()
            )

            stmt = (
                select(
                    Prompt.id,
                    Prompt.title,
                    Prompt.description,
                    Prompt.visibility,
                    Prompt.created_at,
                    Prompt.like_count,
                    Prompt.user_id,
                    Prompt.recommended_model,
                    func.count(distinct(PromptComment.id)).label("comment_count"),
                    func.count(distinct(PromptFork.id)).label("fork_count"),
                    User.name.label("creator_name"),
                    func.count(
                        distinct(
                            case((PromptLike.user_id == current_user_id, PromptLike.id))
                        )
                    ).label("is_liked"),
                    case(
                        (Prompt.user_id == current_user_id, True),
                        else_=func.coalesce(is_following_subq.c.is_following, False)
                    ).label("is_following"),
                    func.coalesce(recent_likes_subq.c.recent_like_count, 0).label("recent_like_count")
                )
                .join(User, Prompt.user_id == User.id)
                .outerjoin(PromptComment, and_(
                    PromptComment.prompt_id == Prompt.id,
                    PromptComment.is_deleted == False
                ))
                .outerjoin(PromptFork, PromptFork.original_prompt_id == Prompt.id)
                .outerjoin(PromptLike, PromptLike.prompt_id == Prompt.id)
                .outerjoin(recent_likes_subq, recent_likes_subq.c.prompt_id == Prompt.id)
                .outerjoin(is_following_subq, is_following_subq.c.creator_id == Prompt.user_id)
                .where(Prompt.visibility == PromptVisibility.PUBLIC)
                .where(Prompt.is_deleted == False)
                .group_by(
                    Prompt.id,
                    User.name,
                    Prompt.title,
                    Prompt.description,
                    Prompt.visibility,
                    Prompt.created_at,
                    Prompt.like_count,
                    Prompt.user_id,
                    Prompt.recommended_model,
                    is_following_subq.c.is_following,
                    recent_likes_subq.c.recent_like_count
                )
                .order_by(func.coalesce(recent_likes_subq.c.recent_like_count, 0).desc())
                .limit(limit)
                .offset(offset)
            )

            result = await self.db_session.execute(stmt)
            prompts = result.all()

            count_stmt = (
                select(func.count(Prompt.id))
                .where(Prompt.visibility == PromptVisibility.PUBLIC)
                .where(Prompt.is_deleted == False)
            )
            total = (await self.db_session.execute(count_stmt)).scalar()

            return {
                "prompts": [
                    {
                        "id": prompt.id,
                        "title": prompt.title,
                        "description": prompt.description,
                        "visibility": prompt.visibility.value,
                        "created_at": prompt.created_at.isoformat() if prompt.created_at else None,
                        "like_count": prompt.like_count,
                        "comment_count": prompt.comment_count,
                        "fork_count": prompt.fork_count,
                        "creator": {
                            "user_id": prompt.user_id,
                            "name": prompt.creator_name
                        },
                        "is_liked": bool(prompt.is_liked),
                        "is_following": bool(prompt.is_following) if current_user_id else False,
                        "recommended_model": prompt.recommended_model,
                    }
                    for prompt in prompts
                ],
                "meta": {
                    "total": total,
                    "limit": limit,
                    "offset": offset,
                    "has_next": (offset + limit) < total
                }
            }

        except Exception as e:
            logger.error(f"Error fetching trending prompts: {str(e)}", exc_info=True)
            return {
                "prompts": [],
                "meta": {"total": 0, "limit": limit, "offset": offset, "has_next": False}
            }
        
    async def get_org_trending_prompts(
        self,
        current_user_id: Optional[int] = None,
        account_id: Optional[int] = None,
        limit: int = 10,
        offset: int = 0
    ) -> dict:
        try:
            # Define recent time range (last 24 hours)
            recent_time = datetime.now(timezone.utc) - timedelta(hours=24)

            # Subquery to count likes in the last 24 hours
            recent_likes_subq = (
                select(
                    PromptLike.prompt_id.label("prompt_id"),
                    func.count(PromptLike.id).label("recent_like_count")
                )
                .where(PromptLike.created_at >= recent_time)
                .group_by(PromptLike.prompt_id)
                .subquery()
            )

            # Subquery to check if current user follows a prompt's creator
            is_following_subq = (
                select(
                    UserFollow.following_id.label("creator_id"),
                    literal(True).label("is_following")
                )
                .where(UserFollow.follower_id == current_user_id)
                .subquery()
            )

            stmt = (
                select(
                    Prompt.id,
                    Prompt.title,
                    Prompt.description,
                    Prompt.visibility,
                    Prompt.created_at,
                    Prompt.like_count,
                    Prompt.user_id,
                    Prompt.recommended_model,
                    func.count(distinct(PromptComment.id)).label("comment_count"),
                    func.count(distinct(PromptFork.id)).label("fork_count"),
                    User.name.label("creator_name"),
                    func.count(
                        distinct(
                            case((PromptLike.user_id == current_user_id, PromptLike.id))
                        )
                    ).label("is_liked"),
                    case(
                        (Prompt.user_id == current_user_id, True),
                        else_=func.coalesce(is_following_subq.c.is_following, False)
                    ).label("is_following"),
                    func.coalesce(recent_likes_subq.c.recent_like_count, 0).label("recent_like_count")
                )
                .join(User, Prompt.user_id == User.id)
                .outerjoin(PromptComment, and_(
                    PromptComment.prompt_id == Prompt.id,
                    PromptComment.is_deleted == False
                ))
                .outerjoin(PromptFork, PromptFork.original_prompt_id == Prompt.id)
                .outerjoin(PromptLike, PromptLike.prompt_id == Prompt.id)
                .outerjoin(recent_likes_subq, recent_likes_subq.c.prompt_id == Prompt.id)
                .outerjoin(is_following_subq, is_following_subq.c.creator_id == Prompt.user_id)
                .where(Prompt.visibility == PromptVisibility.ORG)
                .where(User.account_id == account_id)  # Filter by account ID
                .where(Prompt.is_deleted == False)
                .group_by(
                    Prompt.id,
                    User.name,
                    Prompt.title,
                    Prompt.description,
                    Prompt.visibility,
                    Prompt.created_at,
                    Prompt.like_count,
                    Prompt.user_id,
                    Prompt.recommended_model,
                    is_following_subq.c.is_following,
                    recent_likes_subq.c.recent_like_count
                )
                .order_by(func.coalesce(recent_likes_subq.c.recent_like_count, 0).desc())
                .limit(limit)
                .offset(offset)
            )

            result = await self.db_session.execute(stmt)
            prompts = result.all()

            count_stmt = (
                select(func.count(Prompt.id))
                .where(Prompt.visibility == PromptVisibility.PUBLIC)
                .where(Prompt.is_deleted == False)
            )
            total = (await self.db_session.execute(count_stmt)).scalar()

            return {
                "prompts": [
                    {
                        "id": prompt.id,
                        "title": prompt.title,
                        "description": prompt.description,
                        "visibility": prompt.visibility.value,
                        "created_at": prompt.created_at.isoformat() if prompt.created_at else None,
                        "like_count": prompt.like_count,
                        "comment_count": prompt.comment_count,
                        "fork_count": prompt.fork_count,
                        "creator": {
                            "user_id": prompt.user_id,
                            "name": prompt.creator_name
                        },
                        "is_liked": bool(prompt.is_liked),
                        "is_following": bool(prompt.is_following) if current_user_id else False,
                        "recommended_model": prompt.recommended_model,
                    }
                    for prompt in prompts
                ],
                "meta": {
                    "total": total,
                    "limit": limit,
                    "offset": offset,
                    "has_next": (offset + limit) < total
                }
            }

        except Exception as e:
            logger.error(f"Error fetching trending prompts: {str(e)}", exc_info=True)
            return {
                "prompts": [],
                "meta": {"total": 0, "limit": limit, "offset": offset, "has_next": False}
            }





        
    
    async def toggle_like(self, prompt_id: int, user_id: int) -> Dict[str, Any]:
        """
        Toggle a like on a prompt.
        If the user hasn't liked the prompt, adds a like.
        If the user has already liked the prompt, removes the like.
        
        Args:
            prompt_id: ID of the prompt to like/unlike
            user_id: ID of the user performing the action
            
        Returns:
            Dictionary with success status and updated like count
        """
        try:
            # Check if the prompt exists and is not deleted
            prompt_result = await self.db_session.execute(
                select(Prompt)
                .where(Prompt.id == prompt_id)
                .where(Prompt.is_deleted == False)
            )
            prompt = prompt_result.scalar_one_or_none()
            
            if not prompt:
                return {"success": False, "message": "Prompt not found or deleted"}
            
            if prompt.visibility == PromptVisibility.PRIVATE:
                return {"success": False, "message": "Cannot like/dislike on a private prompt"}

            # Check if the user already liked this prompt
            like_result = await self.db_session.execute(
                select(PromptLike)
                .where(PromptLike.prompt_id == prompt_id)
                .where(PromptLike.user_id == user_id)
            )
            existing_like = like_result.scalar_one_or_none()

            if existing_like:
                # Unlike - remove the like record and decrement count
                await self.db_session.delete(existing_like)
                prompt.like_count -= 1
                action = "unliked"
            else:
                # Like - create new like record and increment count
                new_like = PromptLike(prompt_id=prompt_id, user_id=user_id)
                self.db_session.add(new_like)
                prompt.like_count += 1
                action = "liked"

            # Update the prompt's like count
            self.db_session.add(prompt)
            await self.db_session.commit()

            return {
                "success": True,
                "message": f"Prompt {action} successfully",
                "like_count": prompt.like_count,
                "is_liked": not bool(existing_like)  # True if now liked, False if now unliked
            }

        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error toggling like: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": f"Error toggling like: {str(e)}"
            }
        
    async def add_comment(
        self, 
        prompt_id: int, 
        user_id: int, 
        comment_text: str
    ) -> Dict[str, Any]:
        """
        Add a comment to a prompt.
        
        Args:
            prompt_id: ID of the prompt to comment on
            user_id: ID of the user making the comment
            comment_text: The comment content
            
        Returns:
            Dictionary with success status and comment data
        """
        try:
            # Validate the prompt exists and isn't deleted
            prompt = await self.db_session.get(Prompt, prompt_id)
            if not prompt or prompt.is_deleted:
                return {"success": False, "message": "Prompt not found or deleted"}
            
            if prompt.visibility == PromptVisibility.PRIVATE:
                return {"success": False, "message": "Cannot comment on a private prompt"}

            # Validate comment text
            if not comment_text.strip():
                return {"success": False, "message": "Comment cannot be empty"}

            new_comment = PromptComment(
                prompt_id=prompt_id,
                user_id=user_id,
                comment=comment_text,
                is_deleted=False
            )
            
            self.db_session.add(new_comment)
            await self.db_session.commit()
            await self.db_session.refresh(new_comment)
            
            return {
                "success": True,
                "message": "Comment added successfully",
                "comment": {
                    "id": new_comment.id,
                    "comment": new_comment.comment,
                    "created_at": new_comment.created_at.isoformat(),
                    "user_id": new_comment.user_id,
                    "prompt_id": new_comment.prompt_id
                }
            }
            
        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error adding comment: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": f"Error adding comment: {str(e)}"
            }

    async def get_comments(self, prompt_id: int) -> List[Dict[str, Any]]:
        """
        Get all active comments for a prompt.
        
        Args:
            prompt_id: ID of the prompt to get comments for
            
        Returns:
            List of comment dictionaries with user info
        """
        try:
            stmt = (
                select(
                    PromptComment.id,
                    PromptComment.comment,
                    PromptComment.created_at,
                    PromptComment.user_id,
                    User.name.label("name")  # Assuming User has name
                )
                .join(User, PromptComment.user_id == User.id)
                .where(PromptComment.prompt_id == prompt_id)
                .where(PromptComment.is_deleted == False)
                .order_by(PromptComment.created_at.desc())
            )
            
            result = await self.db_session.execute(stmt)
            comments = result.all()
            
            return [
                {
                    "id": comment.id,
                    "comment": comment.comment,
                    "created_at": comment.created_at.isoformat(),
                    "user": {
                        "user_id": comment.user_id,
                        "name": comment.name
                    }
                }
                for comment in comments
            ]
            
        except Exception as e:
            logger.error(f"Error fetching comments: {str(e)}", exc_info=True)
            return []

    async def delete_comment(self, comment_id: int, user_id: int) -> Dict[str, Any]:
        """
        Soft delete a comment (mark as deleted).
        
        Args:
            comment_id: ID of the comment to delete
            user_id: ID of the user requesting deletion
            
        Returns:
            Dictionary with success status
        """
        try:
            result = await self.db_session.execute(
                select(PromptComment)
                .where(PromptComment.id == comment_id)
            )
            comment = result.scalar_one_or_none()
            
            if not comment:
                return {"success": False, "message": "Comment not found"}
                
            if comment.user_id != user_id:
                return {"success": False, "message": "You can only delete your own comments"}
                
            comment.is_deleted = True
            await self.db_session.commit()
            
            return {
                "success": True,
                "message": "Comment deleted successfully"
            }
            
        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error deleting comment: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": f"Error deleting comment: {str(e)}"
            }

    async def fork_prompt(
        self,
        original_prompt_id: int,
        user_id: int,
        new_title: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Fork a public prompt into the user's private prompts.
        
        Args:
            original_prompt_id: ID of the public prompt to fork
            user_id: ID of the user creating the fork
            new_title: Optional new title for the forked prompt
            
        Returns:
            Dictionary with success status and forked prompt data
        """
        try:
            # Check if this user has already forked this prompt
            existing_fork = await self.db_session.execute(
                select(PromptFork)
                .where(PromptFork.original_prompt_id == original_prompt_id)
                .where(PromptFork.user_id == user_id)
            )
            if existing_fork.scalar_one_or_none():
                return {
                    "success": False,
                    "message": "You have already forked this prompt"
                }
            # Get the original prompt
            original_prompt_result = await self.db_session.execute(
                select(Prompt)
                .where(Prompt.id == original_prompt_id)
                .where(Prompt.is_deleted == False)
            )
            original_prompt = original_prompt_result.scalar_one_or_none()

            if not original_prompt:
                return {
                    "success": False,
                    "message": "Public prompt not found or not forkable"
                }
            if original_prompt.visibility == PromptVisibility.PRIVATE:
                return {
                    "success": False,
                    "message": "Cannot fork a private prompt"
                }

            # Create the new prompt (fork)
            forked_prompt = Prompt(
                title=new_title if new_title else f"Fork of: {original_prompt.title}",
                description=original_prompt.description,
                visibility=PromptVisibility.PRIVATE,
                user_id=user_id,
                is_deleted=False,
                like_count=0,
                recommended_model=original_prompt.recommended_model  # Copy recommended model if exists
            )
            
            self.db_session.add(forked_prompt)
            await self.db_session.commit()
            await self.db_session.refresh(forked_prompt)
            
            # Create the fork relationship record
            fork_relation = PromptFork(
                original_prompt_id=original_prompt.id,
                forked_prompt_id=forked_prompt.id,
                user_id=user_id
            )
            
            self.db_session.add(fork_relation)
            await self.db_session.commit()
            
            return {
                "success": True,
                "message": "Prompt forked successfully",
                "forked_prompt": {
                    "id": forked_prompt.id,
                    "title": forked_prompt.title,
                    "description": forked_prompt.description,
                    "visibility": forked_prompt.visibility.value,
                    "user_id": forked_prompt.user_id,
                    "original_prompt_id": original_prompt.id,
                    "original_title": original_prompt.title,
                    "original_user_id": original_prompt.user_id
                }
            }
            
        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error forking prompt: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": f"Error forking prompt: {str(e)}"
            }
        
    async def get_private_prompts(self, user_id: int) -> List[Dict[str, Any]]:
        """
        Fetch all private prompts for a user with fork origin details if available.
        
        Args:
            user_id: ID of the user whose private prompts to fetch
            
        Returns:
            List of private prompts with additional fork information
        """
        try:            # Set up aliases for the self-referential join
            PromptOriginal = aliased(Prompt)

            # Query to get private prompts with fork origin details
            stmt = (
                select(
                    Prompt.id,
                    Prompt.title,
                    Prompt.description,
                    Prompt.visibility,
                    Prompt.created_at,
                    Prompt.like_count,
                    Prompt.user_id,
                    Prompt.recommended_model,
                    # Original prompt details if this is a fork
                    PromptFork.original_prompt_id,
                    User.name.label("original_author_username"),  # Original author's name
                    PromptOriginal.title.label("original_prompt_title")  # Original prompt title
                )
                .outerjoin(
                    PromptFork, 
                    and_(
                        PromptFork.forked_prompt_id == Prompt.id,
                        PromptFork.user_id == user_id
                    )
                )
                .outerjoin(
                    PromptOriginal,  # Need to alias the original prompt table
                    PromptFork.original_prompt_id == PromptOriginal.id
                )
                .outerjoin(
                    User,  # Join to get original author's username
                    PromptOriginal.user_id == User.id
                )
                .where(Prompt.user_id == user_id)
                .where(Prompt.visibility == PromptVisibility.PRIVATE)
                .where(Prompt.is_deleted == False)
                .order_by(Prompt.created_at.desc())
            )            # We don't need this additional join since we already set up the joins above
            stmt = stmt.select_from(Prompt)
            
            result = await self.db_session.execute(stmt)
            prompts = result.all()
            
            return [
                {
                    "id": prompt.id,
                    "title": prompt.title,
                    "description": prompt.description,
                    "visibility": prompt.visibility.value,
                    "recommended_model": prompt.recommended_model,
                    "created_at": prompt.created_at.isoformat(),
                    "like_count": prompt.like_count,
                    "is_fork": prompt.original_prompt_id is not None,
                    "fork_origin": {
                        "original_prompt_id": prompt.original_prompt_id,
                        "original_title": prompt.original_prompt_title,
                        "original_author": prompt.original_author_username
                    } if prompt.original_prompt_id else None
                }
                for prompt in prompts
            ]
            
        except Exception as e:
            logger.error(f"Error fetching private prompts: {str(e)}", exc_info=True)
            return []



    async def get_user_public_prompts(self, user_id: int) -> List[Dict[str, Any]]:
        """
        Fetch all public prompts for a specific user.
        
        Args:
            user_id: ID of the user whose public prompts to fetch
            
        Returns:
            List of public prompts with their details
        """
        try:
            stmt = (
                select(
                    Prompt.id,
                    Prompt.title,
                    Prompt.description,
                    Prompt.created_at,
                    Prompt.like_count,
                    Prompt.user_id,
                    Prompt.recommended_model,
                    User.name.label("author_name"),
                    func.count(distinct(PromptComment.id)).label("comment_count"),
                    func.count(distinct(PromptFork.id)).label("fork_count")
                )
                .join(User, Prompt.user_id == User.id)
                .outerjoin(PromptComment, and_(PromptComment.prompt_id == Prompt.id,
                    PromptComment.is_deleted == False))
                .outerjoin(PromptFork, PromptFork.original_prompt_id == Prompt.id)
                .where(Prompt.user_id == user_id)
                .where(Prompt.visibility == PromptVisibility.PUBLIC)
                .where(Prompt.is_deleted == False)
                .group_by(Prompt.id, User.name,Prompt.title, Prompt.description, 
                    Prompt.created_at, Prompt.like_count, Prompt.user_id,Prompt.recommended_model)
                .order_by(Prompt.created_at.desc())
            )
            
            result = await self.db_session.execute(stmt)
            prompts = result.all()
            
            return [
                {
                    "id": prompt.id,
                    "title": prompt.title,
                    "description": prompt.description,
                    "created_at": prompt.created_at.isoformat(),
                    "like_count": prompt.like_count,
                    "comment_count": prompt.comment_count,
                    "fork_count": prompt.fork_count,
                    "recommended_model": prompt.recommended_model,
                    "author": {
                        "user_id": prompt.user_id,
                        "name": prompt.author_name
                    }
                }
                for prompt in prompts
            ]
            
        except Exception as e:
            logger.error(f"Error fetching user public prompts: {str(e)}", exc_info=True)
            return []
        
    async def get_user_org_prompts(self, user_id: int,account_id:int) -> List[Dict[str, Any]]:
        """
        Fetch all Organization prompts for a specific user.
        
        Args:
            user_id: ID of the user whose Organization prompts to fetch
            
        Returns:
            List of Organization prompts with their details
        """
        try:
            stmt = (
                select(
                    Prompt.id,
                    Prompt.title,
                    Prompt.description,
                    Prompt.created_at,
                    Prompt.like_count,
                    Prompt.user_id,
                    Prompt.recommended_model,
                    User.name.label("author_name"),
                    func.count(distinct(PromptComment.id)).label("comment_count"),
                    func.count(distinct(PromptFork.id)).label("fork_count")
                )
                .join(User, Prompt.user_id == User.id)
                .outerjoin(PromptComment, and_(PromptComment.prompt_id == Prompt.id,
                    PromptComment.is_deleted == False))
                .outerjoin(PromptFork, PromptFork.original_prompt_id == Prompt.id)
                .where(Prompt.user_id == user_id)
                .where(Prompt.visibility == PromptVisibility.ORG)
                .where(Prompt.is_deleted == False)
                .where(User.account_id == account_id)  # Filter by account ID
                .group_by(Prompt.id, User.name,Prompt.title, Prompt.description, 
                    Prompt.created_at, Prompt.like_count, Prompt.user_id,Prompt.recommended_model)
                .order_by(Prompt.created_at.desc())
            )
            
            result = await self.db_session.execute(stmt)
            prompts = result.all()
            
            return [
                {
                    "id": prompt.id,
                    "title": prompt.title,
                    "description": prompt.description,
                    "created_at": prompt.created_at.isoformat(),
                    "like_count": prompt.like_count,
                    "comment_count": prompt.comment_count,
                    "fork_count": prompt.fork_count,
                    "recommended_model": prompt.recommended_model,
                    "author": {
                        "user_id": prompt.user_id,
                        "name": prompt.author_name
                    }
                }
                for prompt in prompts
            ]
            
        except Exception as e:
            logger.error(f"Error fetching user public prompts: {str(e)}", exc_info=True)
            return []

    async def edit_private_prompt(
        self,
        prompt_id: int,
        user_id: int,
        new_title: Optional[str] = None,
        new_description: Optional[str] = None,
        recommended_model: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Edit a private prompt owned by the user.
        
        Args:
            prompt_id: ID of the prompt to edit
            user_id: ID of the user making the request
            new_title: New title (optional)
            new_description: New description (optional)
            new_visibility: New visibility (optional)
            
        Returns:
            Dictionary with success status and updated prompt data
        """
        try:
            # Get the prompt to edit
            result = await self.db_session.execute(
                select(Prompt)
                .where(Prompt.id == prompt_id)
                .where(Prompt.user_id == user_id)
                .where(Prompt.visibility == PromptVisibility.PRIVATE)
                .where(Prompt.is_deleted == False)
            )
            prompt = result.scalar_one_or_none()
            
            if not prompt:
                return {
                    "success": False,
                    "message": "Private prompt not found or you don't have permission to edit it"
                }

            # Validate at least one field is being updated
            if new_title is None and new_description is None and recommended_model is None:
                return {
                    "success": False,
                    "message": "No fields provided for update"
                }

            # Apply updates
            if new_title is not None:
                if not new_title.strip():
                    return {"success": False, "message": "Title cannot be empty"}
                prompt.title = new_title
                
            if new_description is not None:
                if not new_description.strip():
                    return {"success": False, "message": "Description cannot be empty"}
                prompt.description = new_description
            
            if recommended_model is not None:
                prompt.recommended_model = recommended_model
                
            

            prompt.modified_at = func.now()
            await self.db_session.commit()
            await self.db_session.refresh(prompt)
            
            return {
                "success": True,
                "message": "Prompt updated successfully",
                "prompt": {
                    "id": prompt.id,
                    "title": prompt.title,
                    "description": prompt.description,
                    "recommended_model": prompt.recommended_model,
                    "modified_at": prompt.modified_at.isoformat() if prompt.modified_at else None
                }
            }
            
        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error editing private prompt: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": f"Error editing prompt: {str(e)}"
            }
        
    
    async def share_private_prompt(
        self,
        prompt_id: int,
        owner_id: int,
        recipient_email: str
    ) -> Dict[str, Any]:
        """
        Share a private prompt with another user via email.
        
        Args:
            prompt_id: ID of the private prompt to share
            owner_id: ID of the user who owns the prompt
            recipient_email: Email of the user to share with
            
        Returns:
            Dictionary with success status and share details
        """
        try:
            # Verify the prompt exists and is owned by the user
            prompt_result = await self.db_session.execute(
                select(Prompt)
                .where(Prompt.id == prompt_id)
                .where(Prompt.user_id == owner_id)
                .where(Prompt.visibility == PromptVisibility.PRIVATE)
                .where(Prompt.is_deleted == False)
            )
            prompt = prompt_result.scalar_one_or_none()
            
            if not prompt:
                return {
                    "success": False,
                    "message": "Private prompt not found or you don't have permission to share it"
                }

            # Check if recipient exists in the system
            recipient_result = await self.db_session.execute(
                select(User)
                .where(func.lower(User.email) == func.lower(recipient_email))
            )
            recipient = recipient_result.scalar_one_or_none()
            
            if not recipient:
                return {
                    "success": False,
                    "message": "Recipient not found in the system"
                }

            # Check if prompt is already shared with this user
            existing_share = await self.db_session.execute(
                select(PromptShare)
                .where(PromptShare.prompt_id == prompt_id)
                .where(PromptShare.recipient_id == recipient.id)
            )
            if existing_share.scalar_one_or_none():
                return {
                    "success": False,
                    "message": "Prompt already shared with this user"
                }

            # Create the share record
            new_share = PromptShare(
                prompt_id=prompt_id,
                sender_id=owner_id,
                recipient_id=recipient.id,
                recipient_email=recipient_email,
                is_accepted=None
            )
            
            self.db_session.add(new_share)
            await self.db_session.commit()
            await self.db_session.refresh(new_share)
            
            # TODO: Add email notification logic here
            
            return {
                "success": True,
                "message": "Prompt shared successfully",
                "share": {
                    "id": new_share.id,
                    "prompt_id": new_share.prompt_id,
                    "recipient_email": new_share.recipient_email,
                    "shared_at": new_share.created_at.isoformat(),
                    "status": "pending"  # is_accepted=False
                }
            }
            
        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error sharing private prompt: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": f"Error sharing prompt: {str(e)}"
            }
        
    async def get_prompt_shares(
        self, 
        prompt_id: int, 
        owner_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get list of all users with whom a prompt has been shared.
        
        Args:
            prompt_id: ID of the prompt
            owner_id: ID of the prompt owner
            
        Returns:
            List of share records with recipient details and status
        """
        try:
            # Verify the prompt exists and is owned by the user
            prompt_result = await self.db_session.execute(
                select(Prompt)
                .where(Prompt.id == prompt_id)
                .where(Prompt.user_id == owner_id)
                .where(Prompt.is_deleted == False)
            )
            if not prompt_result.scalar_one_or_none():
                return []

            # Get all shares for this prompt
            stmt = (
                select(
                    PromptShare.id,
                    PromptShare.is_accepted,
                    PromptShare.created_at,
                    User.name.label("recipient_name"),
                    User.email.label("recipient_email")
                )
                .join(User, PromptShare.recipient_id == User.id)
                .where(PromptShare.prompt_id == prompt_id)
                .order_by(PromptShare.created_at.desc())
            )
            
            result = await self.db_session.execute(stmt)
            shares = result.all()
            
            return [
                {
                    "share_id": share.id,
                    "recipient_name": share.recipient_name,
                    "recipient_email": share.recipient_email,
                    "status": (
                        "Accepted" if share.is_accepted is True
                        else "Rejected" if share.is_accepted is False
                        else "Pending"
                    ),
                    "shared_at": share.created_at.isoformat()
                }
                for share in shares
            ]
            
        except Exception as e:
            logger.error(f"Error fetching prompt shares: {str(e)}", exc_info=True)
            return []
        
    async def get_pending_share_requests(
        self,
        recipient_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get list of all pending prompt share requests for a user.
        
        Args:
            recipient_id: ID of the user who received shares
            
        Returns:
            List of pending share requests with prompt and sender details
        """
        try:
            stmt = (
                select(
                    PromptShare.id.label("share_id"),
                    PromptShare.created_at,
                    Prompt.id.label("prompt_id"),
                    Prompt.title,
                    Prompt.description,
                    User.id.label("sender_id"),
                    User.name.label("sender_name"),
                    User.email.label("sender_email")
                )
                .join(Prompt, PromptShare.prompt_id == Prompt.id)
                .join(User, PromptShare.sender_id == User.id)
                .where(PromptShare.recipient_id == recipient_id)
                .where(PromptShare.is_accepted == None)  # Pending status
                .where(Prompt.is_deleted == False)
                .order_by(PromptShare.created_at.desc())
            )
            
            result = await self.db_session.execute(stmt)
            requests = result.all()
            
            return [
                {
                    "share_id": request.share_id,
                    "prompt_id": request.prompt_id,
                    "prompt_title": request.title,
                    "prompt_description": request.description,
                    "sender": {
                        "id": request.sender_id,
                        "name": request.sender_name,
                        "email": request.sender_email
                    },
                    "shared_at": request.created_at.isoformat(),
                    "status": "Pending"
                }
                for request in requests
            ]
            
        except Exception as e:
            logger.error(f"Error fetching pending share requests: {str(e)}", exc_info=True)
            return []
        
    async def respond_to_share_request(
        self,
        share_id: int,
        recipient_id: int,
        accept: bool
    ) -> Dict[str, Any]:
        """
        Accept or reject a prompt share request.
        
        Args:
            share_id: ID of the share request
            recipient_id: ID of the user responding to the share
            accept: True to accept, False to reject
            
        Returns:
            Dictionary with success status and updated share details
        """
        try:
            # Verify the share exists and belongs to the recipient
            share_result = await self.db_session.execute(
                select(PromptShare)
                .where(PromptShare.id == share_id)
                .where(PromptShare.recipient_id == recipient_id)
                .where(PromptShare.is_accepted == None)  # Only allow responding to pending shares
            )
            share = share_result.scalar_one_or_none()
            
            if not share:
                return {
                    "success": False,
                    "message": "Share request not found or already responded to"
                }

            # Update the share status
            share.is_accepted = accept
            share.modified_at = func.now()
            
            await self.db_session.commit()
            await self.db_session.refresh(share)
            
            return {
                "success": True,
                "message": f"Share request {'accepted' if accept else 'rejected'} successfully",
                "share": {
                    "id": share.id,
                    "prompt_id": share.prompt_id,
                    "status": "Accepted" if accept else "Rejected",
                    "modified_at": share.modified_at.isoformat()
                }
            }
            
        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error responding to share request: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": f"Error responding to share request: {str(e)}"
            }
        
    async def get_accepted_shared_prompts(
        self,
        user_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get list of all prompts that have been shared with the user and accepted.
        
        Args:
            user_id: ID of the user to get accepted shared prompts for
            
        Returns:
            List of shared prompts with their details and sender information
        """
        try:
            stmt = (
                select(
                    Prompt.id,
                    Prompt.title,
                    Prompt.description,
                    Prompt.recommended_model,
                    Prompt.created_at,
                    PromptShare.created_at.label("shared_at"),
                    PromptShare.id.label("share_id"),
                    User.id.label("owner_id"),
                    User.name.label("owner_name"),
                    User.email.label("owner_email")
                )
                .join(PromptShare, Prompt.id == PromptShare.prompt_id)
                .join(User, Prompt.user_id == User.id)  # Join with owner's user record
                .where(PromptShare.recipient_id == user_id)
                .where(PromptShare.is_accepted == True)  # Only accepted shares
                .where(Prompt.is_deleted == False)
                .order_by(PromptShare.created_at.desc())
            )
            
            result = await self.db_session.execute(stmt)
            shared_prompts = result.all()
            
            return [
                {
                    "prompt": {
                        "id": prompt.id,
                        "title": prompt.title,
                        "description": prompt.description,
                        "recommended_model": prompt.recommended_model,
                        "created_at": prompt.created_at.isoformat()
                    },
                    "share": {
                        "id": prompt.share_id,
                        "shared_at": prompt.shared_at.isoformat()
                    },
                    "owner": {
                        "id": prompt.owner_id,
                        "name": prompt.owner_name,
                        "email": prompt.owner_email
                    }
                }
                for prompt in shared_prompts
            ]
            
        except Exception as e:
            logger.error(f"Error fetching accepted shared prompts: {str(e)}", exc_info=True)
            return []
    
    async def get_fork_users_for_prompt(
    self,
    prompt_id: int,
    owner_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get list of all users who forked a specific prompt
        
        Args:
            prompt_id: ID of the original prompt
            owner_id: ID of the prompt owner (for verification)
            
        Returns:
            List of fork users with their details and fork timestamps
        """
        try:
            # First verify prompt exists and belongs to requesting user
            prompt = await self.db_session.execute(
                select(Prompt)
                .where(Prompt.id == prompt_id)
                .where(Prompt.user_id == owner_id)
                .where(Prompt.is_deleted == False)
            )
            if not prompt.scalar_one_or_none():
                return []  # Or you could raise an exception here
            
            # Get fork information
            stmt = (
                select(
                    PromptFork.id.label("fork_id"),
                    PromptFork.created_at,
                    User.id.label("user_id"),
                    User.name,
                    User.email
                )
                .join(User, PromptFork.user_id == User.id)
                .where(PromptFork.original_prompt_id == prompt_id)
                .order_by(PromptFork.created_at.desc())
            )
            
            result = await self.db_session.execute(stmt)
            forks = result.all()
            
            return [
                {
                    "fork_id": fork.fork_id,
                    "user": {
                        "id": fork.user_id,
                        "name": fork.name,
                        "email": fork.email
                    },
                    "forked_at": fork.created_at.isoformat(),
                    "original_prompt_id": prompt_id
                }
                for fork in forks
            ]
            
        except Exception as e:
            logger.error(f"Error fetching fork users for prompt {prompt_id}: {str(e)}", exc_info=True)
            return []
        
    async def follow_creator(
        self,
        follower_id: int,
        creator_id: int
    ) -> Dict[str, Any]:
        """
        Follow a public creator
        
        Args:
            follower_id: ID of the user who wants to follow
            creator_id: ID of the creator to follow
            
        Returns:
            Dictionary with success status and follow details
        """
        try:
            # Verify creator exists and has public content
            creator = await self.db_session.execute(
                select(User)
                .where(User.id == creator_id)
            )
            creator = creator.scalar_one_or_none()
            
            if not creator:
                return {
                    "success": False,
                    "message": "Creator not found"
                }
            
            # Check if already following
            existing_follow = await self.db_session.execute(
                select(UserFollow)
                .where(UserFollow.follower_id == follower_id)
                .where(UserFollow.following_id == creator_id)
            )
            
            if existing_follow.scalar_one_or_none():
                return {
                    "success": False,
                    "message": "Already following this creator"
                }
            
            # Create new follow relationship
            new_follow = UserFollow(
                follower_id=follower_id,
                following_id=creator_id
            )
            
            self.db_session.add(new_follow)
            await self.db_session.commit()
            
            return {
                "success": True,
                "message": "Successfully followed creator",
                "follow": {
                    "id": new_follow.id,
                    "follower_id": follower_id,
                    "creator_id": creator_id,
                    "created_at": new_follow.created_at.isoformat()
                }
            }
            
        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error following creator: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": "Internal server error"
            }
        
    async def get_following_users(self, user_id: int) -> List[Dict[str, Any]]:
        """
        Get list of users that the specified user is following
        
        Args:
            user_id: ID of the user whose following list to get
            
        Returns:
            List of followed users with follow details
        """
        try:
            stmt = (
                select(
                    UserFollow.created_at.label("followed_at"),
                    User.id.label("user_id"),
                    User.name.label("user_name"),
                    User.email.label("user_email")
                )
                .join(User, UserFollow.following_id == User.id)
                .where(UserFollow.follower_id == user_id)
                .order_by(UserFollow.created_at.desc())
            )
            
            result = await self.db_session.execute(stmt)
            following = result.mappings().all()  # Get results as dictionaries
            
            return [
                {
                    "user": {
                        "id": row["user_id"],
                        "name": row["user_name"],
                        "email": row["user_email"]
                    },
                    "followed_at": row["followed_at"].isoformat()
                }
                for row in following
            ]
            
        except Exception as e:
            logger.error(f"Error getting following list: {str(e)}", exc_info=True)
            return []

    async def get_follower_users(
    self, 
    user_id: int
    ) -> List[Dict[str, Any]]:
        """
        Get list of users who are following the specified user
        
        Args:
            user_id: ID of the user whose followers to get
            
        Returns:
            List of followers with follow details and is_following status
        """
        try:
            # Subquery to check if current user follows each follower
            is_following_subq = (
                select(
                    UserFollow.following_id.label("followed_user_id"),
                    literal(True).label("is_following")
                )
                .where(UserFollow.follower_id == user_id)
                .subquery()
            )

            stmt = (
                select(
                    UserFollow.created_at.label("followed_at"),
                    User.id.label("user_id"),
                    User.name.label("user_name"),
                    User.email.label("user_email"),
                    func.coalesce(is_following_subq.c.is_following, False).label("is_following")
                )
                .join(User, UserFollow.follower_id == User.id)
                .outerjoin(
                    is_following_subq,
                    is_following_subq.c.followed_user_id == User.id
                )
                .where(UserFollow.following_id == user_id)
                .order_by(UserFollow.created_at.desc())
            )
            
            result = await self.db_session.execute(stmt)
            followers = result.mappings().all()
            
            return [
                {
                    "user": {
                        "id": row["user_id"],
                        "name": row["user_name"],
                        "email": row["user_email"]
                    },
                    "followed_at": row["followed_at"].isoformat(),
                    "is_following": bool(row["is_following"]) if user_id else False
                }
                for row in followers
            ]
            
        except Exception as e:
            logger.error(f"Error getting followers list: {str(e)}", exc_info=True)
            return []
        
    async def unfollow_creator(
    self,
    follower_id: int,
    creator_id: int
    ) -> Dict[str, Any]:
        """
        Unfollow a creator
        
        Args:
            follower_id: ID of the user who wants to unfollow
            creator_id: ID of the creator to unfollow
            
        Returns:
            Dictionary with success status and operation details
        """
        try:
            # Check if follow relationship exists
            follow = await self.db_session.execute(
                select(UserFollow)
                .where(UserFollow.follower_id == follower_id)
                .where(UserFollow.following_id == creator_id)
            )
            follow = follow.scalar_one_or_none()
            
            if not follow:
                return {
                    "success": False,
                    "message": "You are not following this creator"
                }
            
            # Delete the follow relationship
            await self.db_session.delete(follow)
            await self.db_session.commit()
            
            return {
                "success": True,
                "message": "Successfully unfollowed creator",
                "unfollow": {
                    "follower_id": follower_id,
                    "creator_id": creator_id,
                    "unfollowed_at": datetime.utcnow().isoformat()
                }
            }
            
        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error unfollowing creator: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": "Internal server error"
            }


    
    async def delete_prompt(
        self,
        prompt_id: int,
        user_id: int
    ) -> Dict[str, Any]:
        try:
            stmt = select(Prompt).where(
                and_(
                    Prompt.id == prompt_id,
                    Prompt.is_deleted == False
                )
            )
            result = await self.db_session.execute(stmt)
            prompt = result.scalar_one_or_none()

            if not prompt:
                return {
                    "success": False,
                    "message": "Prompt not found"
                }

            if prompt.user_id != user_id:
                return {
                    "success": False,
                    "message": "You can only delete your own prompts"
                }

            prompt.is_deleted = True
            self.db_session.add(prompt)

            await self.db_session.commit()

            return {
                "success": True,
                "message": "Prompt deleted successfully",
                "prompt": {
                    "id": prompt.id,
                    "title": prompt.title,
                    "deleted_at": prompt.modified_at.isoformat()
                }
            }

        except Exception as e:
            await self.db_session.rollback()
            logger.error(f"Error deleting prompt: {str(e)}", exc_info=True)
            return {
                "success": False,
                "message": f"Error deleting prompt: {str(e)}"
            }

    async def get_org_creators(
        self,
        account_id: int,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Get all unique creators in an organization with their aggregated stats.
        This is optimized for the Creator leaderboard.
        
        Args:
            account_id: ID of the organization/account
            limit: Maximum number of creators to return
            offset: Number of creators to skip
            
        Returns:
            Dictionary with creators list and metadata
        """
        try:
            # Subquery to get aggregated stats for each creator
            creator_stats_subq = (
                select(
                    Prompt.user_id.label("creator_id"),
                    func.count(distinct(Prompt.id)).label("prompt_count"),
                    func.coalesce(func.sum(Prompt.like_count), 0).label("total_likes"),
                    func.count(distinct(PromptFork.id)).label("total_forks")
                )
                .outerjoin(PromptFork, PromptFork.original_prompt_id == Prompt.id)
                .where(Prompt.visibility == PromptVisibility.ORG)
                .where(Prompt.is_deleted == False)
                .group_by(Prompt.user_id)
                .subquery()
            )

            # Main query to get creators with their stats
            stmt = (
                select(
                    User.id.label("creator_id"),
                    User.name.label("creator_name"),
                    User.email.label("creator_email"),
                    func.coalesce(creator_stats_subq.c.prompt_count, 0).label("prompt_count"),
                    func.coalesce(creator_stats_subq.c.total_likes, 0).label("total_likes"),
                    func.coalesce(creator_stats_subq.c.total_forks, 0).label("total_forks")
                )
                .join(creator_stats_subq, User.id == creator_stats_subq.c.creator_id)
                .where(User.account_id == account_id)
                .order_by(
                    creator_stats_subq.c.prompt_count.desc(),
                    creator_stats_subq.c.total_likes.desc()
                )
                .limit(limit)
                .offset(offset)
            )

            result = await self.db_session.execute(stmt)
            creators = result.all()

            # Get total count for pagination
            count_stmt = (
                select(func.count(distinct(User.id)))
                .join(creator_stats_subq, User.id == creator_stats_subq.c.creator_id)
                .where(User.account_id == account_id)
            )
            total = (await self.db_session.execute(count_stmt)).scalar()

            return {
                "creators": [
                    {
                        "id": str(creator.creator_id),
                        "name": creator.creator_name,
                        "email": creator.creator_email,
                        "promptCount": creator.prompt_count,
                        "totalLikes": creator.total_likes,
                        "totalForks": creator.total_forks
                    }
                    for creator in creators
                ],
                "meta": {
                    "total": total,
                    "limit": limit,
                    "offset": offset,
                    "has_next": (offset + limit) < total
                }
            }

        except Exception as e:
            logger.error(f"Error fetching org creators: {str(e)}", exc_info=True)
            return {
                "creators": [],
                "meta": {"total": 0, "limit": limit, "offset": offset, "has_next": False}
            }
