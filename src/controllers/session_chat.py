import logging
from typing import Dict, List, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import update, func
from src.database_models.rdbms_models.chat import Chat


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SessionChatController:


    def __init__(self, db_session: AsyncSession) -> None:
        """
        Initialize the SessionChatController.
        
        Args:
            db_session: The database session for database operations
        """
        self.db_session = db_session

    async def toggle_bookmark(self, chat_uuid: str):
        try:
            result = await self.db_session.execute(
             select(Chat).where(Chat.chat_uuid == chat_uuid)
            )
            chat = result.scalars().first()
        
            if not chat:
                return {"success": False, "message": "Chat message not found"}
            
            new_bookmark_status = not chat.is_bookmark
            chat.is_bookmark = new_bookmark_status
            chat.modified_at = func.now()
            self.db_session.add(chat)
            await self.db_session.commit()
        
            return {
                "success": True,
                "message": "Bookmark status toggled successfully",
                "is_bookmark": new_bookmark_status,  # Return updated status
                "chat_uuid": chat_uuid
            }
        
        except Exception as e:
            await self.db_session.rollback()
            return {"success": False, "message": f"Error toggling bookmark: {str(e)}"}
    
    async def get_bookmarked_chats(self, user_id: int) -> List[Dict[str, Any]]:
    
        try:
            stmt = (
                select(Chat)
                .where(Chat.user_id == user_id)
                .where(Chat.is_bookmark == True)
                .order_by(Chat.created_at.desc())  # Most recent first
            )
            result = await self.db_session.execute(stmt)
            chats = result.scalars().all()

            return [
                {
                    "id": chat.id,
                    "content": chat.content,
                    "role": chat.role.value,
                    "created_at": chat.created_at.isoformat() if chat.created_at else None,
                    "user_id": chat.user_id,
                    "chat_uuid": chat.chat_uuid,
                    "tokens_used": chat.tokens_used,
                    "session_id": chat.session_id,
                    "is_bookmark": chat.is_bookmark,  # ADD THIS LINE
                    "is_selected": chat.is_selected 
                }
                for chat in chats
            ]
        except Exception as e:
            logger.error(f"Error fetching bookmarked chats for user {user_id}: {e}", exc_info=True)
            return []

    async def get_by_session_id(self, session_id: str) -> List[Dict[str, Any]]:
        
        try:
            stmt = (
                select(Chat)
                .where(Chat.session_id == session_id)
                .where(Chat.is_selected == True)  # Add filter for is_selected
                .order_by(Chat.created_at.asc())  # Ascending order by created_at
            )
            result = await self.db_session.execute(stmt)
            chats = result.scalars().all()

            # Convert to dictionaries for the response
            return [
                {
                    "id": chat.id,
                    "content": chat.content,
                    "image_url": chat.image_url,
                    "role": chat.role.value,  # Convert enum to string
                    "created_at": chat.created_at.isoformat() if chat.created_at else None,
                    "user_id": chat.user_id,
                    "chat_uuid": chat.chat_uuid,
                    "is_selected": chat.is_selected,
                    "tokens_used": chat.tokens_used,
                    "is_bookmark": chat.is_bookmark
                }
                for chat in chats
            ]
        except Exception as e:
            logger.error(f"Error fetching chats for session {session_id}: {e}", exc_info=True)
            return []
            
    
    async def remove_bookmark(self, chat_uuid: str) -> Dict[str, Any]:
        """Remove bookmark from a chat by setting is_bookmark to False"""
        try:
            result = await self.db_session.execute(
                select(Chat).where(Chat.chat_uuid == chat_uuid)
            )
            chat = result.scalars().first()
    
            if not chat:
                return {"success": False, "message": "Chat message not found"}
        
        # Only update if currently bookmarked
            if chat.is_bookmark:
                chat.is_bookmark = False
                chat.modified_at = func.now()
                self.db_session.add(chat)
                await self.db_session.commit()
                message = "Bookmark removed successfully"
            else:
                message = "Chat was not bookmarked"
        
            return {
                "success": True,
                "message": message,
                "is_bookmark": False,
                "chat_uuid": chat_uuid
            }
    
        except Exception as e:
            await self.db_session.rollback()
            return {"success": False, "message": f"Error removing bookmark: {str(e)}"}

    async def deselect_chat(self, chat_uuid: str) -> Dict[str, Any]:
        """
        Sets the is_selected field to False for a chat with the given UUID.
        
        Args:
            chat_uuid: The UUID of the chat to deselect
            
        Returns:
            A dictionary with success status and message
        """
        try:
            # First check if the chat exists
            stmt = select(Chat).where(Chat.chat_uuid == chat_uuid)
            result = await self.db_session.execute(stmt)
            chat = result.scalar_one_or_none()
            
            if not chat:
                return {
                    "success": False,
                    "message": f"Chat with UUID {chat_uuid} not found"
                }
            
            # Update the is_selected field
            chat.is_selected = False
            await self.db_session.commit()
            
            return {
                "success": True,
                "message": f"Chat {chat_uuid} has been deselected"
            }
            
        except Exception as e:
            logger.error(f"Error deselecting chat {chat_uuid}: {e}", exc_info=True)
            await self.db_session.rollback()
            return {
                "success": False,
                "message": f"Error deselecting chat: {str(e)}"
            } 