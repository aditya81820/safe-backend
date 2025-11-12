import logging
from typing import Dict, List, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from src.database_models.rdbms_models.chat import UniqueChat

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class UniqueChatController:
    def __init__(self, db_session: AsyncSession) -> None:
        """
        Initialize the UniqueChatController.
        
        Args:
            db_session: The database session for database operations
        """
        self.db_session = db_session

    async def get_by_user_id(self, user_id: int) -> List[Dict[str, Any]]:
        """
        Fetches all unique chats for a specific user.
        
        Args:
            user_id: The ID of the user whose chats to fetch
            
        Returns:
            A list of unique chat objects with formatted dates
        """
        try:
            stmt = (
                select(UniqueChat)
                .where(UniqueChat.user_id == user_id)
                .where(UniqueChat.is_deleted == False)
                .order_by(UniqueChat.modified_at.desc())
            )
            result = await self.db_session.execute(stmt)
            unique_chats = result.scalars().all()

            # Convert to dictionaries for the response
            return [
                {
                    "id": chat.id,
                    "session_id": chat.session_id,
                    "title": chat.title,
                    "created_at": chat.created_at.isoformat() if chat.created_at else None,
                    "modified_at": chat.modified_at.isoformat() if chat.modified_at else None
                }
                for chat in unique_chats
            ]
        except Exception as e:
            logger.error(f"Error fetching unique chats for user {user_id}: {e}", exc_info=True)
            return []
    