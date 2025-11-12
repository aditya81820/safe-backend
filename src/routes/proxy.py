from sqlalchemy.future import select
from fastapi import APIRouter, Depends, Query, Path, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func
from src.database_models.rdbms_models.chat import UniqueChat, Chat
from src.constants import MODEL_TASK_MAPPING
from src.validation_models.proxy import TaskModelMappingResponse
from typing import Optional 
from src.validation_models.chat import UniqueChatListAdminResponse,BookmarkToggleResponse,BookmarkedChatListResponse
from fastapi import Body




from src.validation_models.chat import (
    ChatWebRequest, ChatWebResponse, 
    UniqueChatListResponse, SessionChatListResponse,
    ModelNamesResponse, DeselectChatResponse
)
from src.constants import MODELS
from src.controllers.chat import ChatController
from src.controllers.unique_chat import UniqueChatController
from src.controllers.session_chat import SessionChatController
from src.env import settings, AWSSettings
from src.db import get_db
from src.database_models.rdbms_models.user import Account, User
from sqlalchemy.future import select
from src.validation_models.jwt_claims import JWTClaims
from src.auth.jwt_claims import admin_claims, standard_claims
from src.services.user_info_service import get_user_info_from_monitor

router = APIRouter()






@router.post("/chat/", response_model=ChatWebResponse)
async def chat(request: ChatWebRequest, session: AsyncSession = Depends(get_db),claims: JWTClaims = Depends(standard_claims)):
    user_id = request.user_id
    account_id = request.account_id
    session_id = request.session_id
    user_input = request.user_input
    model_names = request.model_names
    image_base64 = request.image_base64  # Get the image if provided
    high_security_mode = request.high_security_mode

    # Create account if not exists
    account = await session.get(Account, account_id)
    if not account:
        account = Account(id=account_id)
        session.add(account)
        await session.commit()

    # Create user if not exists
    user = await session.get(User, user_id)
    if not user:
        result = await get_user_info_from_monitor(user_id)
        if not result:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User details not found"
            )
        email = result.get("email")
        name = result.get("name")
        user = User(id=user_id,name = name, account_id=account_id, email=email)
        session.add(user)
        await session.commit()

    aws_settings = AWSSettings(
        aws_region=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
    )

    chat_web_response = await ChatController(
        user_id=user_id,
        account_id=account_id,
        session_id=session_id,
        settings=aws_settings,
        db_session=session,
        local=settings.LOCAL
    ).run(user_input, [MODELS[model_name] for model_name in model_names],high_security_mode=high_security_mode, image_base64=image_base64)

    return ChatWebResponse(
        blocked_list=chat_web_response.blocked_list,
        responses=chat_web_response.responses,
        is_bookmark=False,  # New chats aren't bookmarked
        chat_uuid=chat_web_response.chat_uuid,
        session_id=session_id,
        user_id=user_id
    )



@router.get("/unique_chats/", response_model=UniqueChatListResponse)
async def get_unique_chats_by_user(
    user_id: int = Query(..., description="User ID to fetch unique chats for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Fetch all unique chats for a specific user."""
    
    # Use the dedicated UniqueChatController
    controller = UniqueChatController(db_session=session)
    chats = await controller.get_by_user_id(user_id)
    
    return UniqueChatListResponse(chats=chats)


@router.get("/session_chats/", response_model=SessionChatListResponse)
async def get_chats_by_session(
    session_id: str = Query(..., description="Session ID to fetch chats for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Fetch all chats for a specific session ID in ascending order of creation time."""
    
    # Use the dedicated SessionChatController
    controller = SessionChatController(db_session=session)
    chats = await controller.get_by_session_id(session_id)
    
    return SessionChatListResponse(chats=chats)


# @router.get("/models/", response_model=ModelNamesResponse)
# async def get_available_models():
#     """Fetch the names of all available AI models from the constants."""
    
#     # Return just the model names (keys from the MODELS dictionary)
#     model_names = list(MODELS.keys())
    
#     return ModelNamesResponse(models=model_names)

# END point for getting the mapping of tasks to models and their availability
@router.get("/task_model_mapping/", response_model=TaskModelMappingResponse)
async def get_task_model_mapping(claims: JWTClaims = Depends(standard_claims)):
    """Get the mapping of tasks to models and their availability"""
    return TaskModelMappingResponse(mappings=MODEL_TASK_MAPPING)

# END point for deselecting a chat by UUID
@router.patch("/chats/{chat_uuid}/deselect", response_model=DeselectChatResponse)
async def deselect_chat(
    chat_uuid: str = Path(..., description="The UUID of the chat to deselect"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Set a chat's is_selected status to false based on UUID."""
    
    controller = SessionChatController(db_session=session)
    result = await controller.deselect_chat(chat_uuid)
    
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result["message"])


    return DeselectChatResponse(
        success=result["success"],
        message=result["message"]
    )


@router.patch("/chats/{chat_uuid}/bookmark", response_model=BookmarkToggleResponse)
async def set_chat_bookmark(
    chat_uuid: str = Path(...),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    controller = SessionChatController(db_session=session)
    result = await controller.toggle_bookmark(chat_uuid)
    
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    
    return BookmarkToggleResponse(
        success=True,
        message=result["message"],
        is_bookmark=result["is_bookmark"],
        chat_uuid=chat_uuid
    )

# END point for soft delete unique_chat
@router.patch("/unique_chats/{session_id}/", response_model=DeselectChatResponse)
async def soft_delete_unique_chat(
    session_id: str = Path(..., description="The ID of the unique chat to delete"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Soft delete a unique chat by setting is_deleted to True."""
    try:
        # Get the unique chat from the database
        result = await session.execute(
            select(UniqueChat).where(UniqueChat.session_id == session_id)
        )
        unique_chat = result.scalars().first()
        
        if not unique_chat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Unique chat not found"
            )
            
        # Check if already soft deleted
        if unique_chat.is_deleted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unique chat is already deleted"
            )
            
        # Perform soft delete
        unique_chat.is_deleted = True
        unique_chat.modified_at = func.now()
        session.add(unique_chat)
        await session.commit()
        
        return DeselectChatResponse(
            success=True,
            message="Unique chat deleted successfully",
            session_id=session_id
        )
        
    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error soft deleting unique chat: {str(e)}"
        )

@router.get("/chats/bookmarked/", response_model=BookmarkedChatListResponse)
async def get_bookmarked_chats(
    user_id: int = Query(..., description="User ID to fetch bookmarked chats for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Fetch all bookmarked chats for a specific user."""
    
    # Verify the requesting user matches the user_id in the query
    if claims.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access these bookmarks"
        )
    
    controller = SessionChatController(db_session=session)
    chats = await controller.get_bookmarked_chats(user_id)
    
    return BookmarkedChatListResponse(chats=chats)    


@router.get("/admin/monitor_unique_chats/", response_model=UniqueChatListAdminResponse)
async def admin_monitor_unique_chats(
    selected_user_id: Optional[int] = Query(None),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(admin_claims)
):
    stmt = select(UniqueChat)
    if selected_user_id:
        stmt = stmt.where(UniqueChat.user_id == selected_user_id)
    
    result = await session.execute(stmt)
    chats = result.scalars().all()
    
    return UniqueChatListAdminResponse(
        chats=[
            {
                "id": chat.id,
                "session_id": chat.session_id,
                "title": chat.title,
                "is_deleted": chat.is_deleted,
                "created_at": chat.created_at.isoformat(),
                "modified_at": chat.modified_at.isoformat()
            }
            for chat in chats
        ]
    )
    

@router.patch("/unique_chats/{session_id}/rename/", response_model=DeselectChatResponse)
async def rename_unique_chat_title(
    session_id: str = Path(..., description="The ID of the unique chat to rename"),
    new_title: str = Body(..., embed=True),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Rename the title of a unique chat."""
    try:
        result = await session.execute(
            select(UniqueChat).where(UniqueChat.session_id == session_id)
        )
        unique_chat = result.scalars().first()

        if not unique_chat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Unique chat not found"
            )

        unique_chat.title = new_title
        unique_chat.modified_at = func.now()
        session.add(unique_chat)
        await session.commit()

        return DeselectChatResponse(
            success=True,
            message="Title updated successfully",
            session_id=session_id
        )

    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error renaming title: {str(e)}"
        )

    
# Add this endpoint to the router
@router.delete("/chats/{chat_uuid}/bookmark", response_model=BookmarkToggleResponse)
async def remove_chat_bookmark(
    chat_uuid: str = Path(...),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Remove bookmark from a specific chat"""
    controller = SessionChatController(db_session=session)
    result = await controller.remove_bookmark(chat_uuid)
    
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])
    
    return BookmarkToggleResponse(
        success=True,
        message=result["message"],
        is_bookmark=result["is_bookmark"],
        chat_uuid=chat_uuid
    )

