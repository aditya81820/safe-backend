from typing import Any, Dict
from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.db import get_db
from src.validation_models.prompt_library import (
    AddCommentRequest, CommentListResponse, CreatePromptRequest, CreatePromptResponse, EditPrivatePromptRequest, EditPrivatePromptResponse, PrivatePromptsListResponse, PromptSharesListResponse,
    PublicPromptsListResponse, SharePromptRequest, SharePromptResponse, ShareRequestsListResponse, ShareResponseRequest, ShareResponseResponse, ToggleLikeRequest, ToggleLikeResponse,
    ForkPromptRequest, ForkPromptResponse, PromptSortOption, UserPublicPromptsResponse, AcceptedSharesListResponse
)
from src.controllers.prompt_library import PromptLibraryController
from src.validation_models.jwt_claims import JWTClaims
from src.auth.jwt_claims import standard_claims

router = APIRouter()

@router.post("/prompts/", response_model=CreatePromptResponse, status_code=status.HTTP_201_CREATED)
async def create_prompt(
    prompt_data: CreatePromptRequest,
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Create a new prompt in the library (development version without auth).
    
    Parameters:
    - title: Prompt title (required)
    - description: Prompt content (required)
    - visibility: Either 'public' or 'private' (default: 'private')
    - user_id: ID of the user creating the prompt (required)
    
    Returns the created prompt data if successful.
    """
    # Verify user_id matches the JWT claim
    if prompt_data.user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )
    
    controller = PromptLibraryController(db_session=session)
    result = await controller.create_prompt(
        title=prompt_data.title,
        description=prompt_data.description,
        user_id=prompt_data.user_id,
        visibility=prompt_data.visibility,
        recommended_model=prompt_data.recommended_model
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result


@router.get("/prompts/public/", response_model=PublicPromptsListResponse)
async def get_public_prompts(
    sort: PromptSortOption = Query(PromptSortOption.NEWEST, description="Sort option for prompts"),
    limit: int = Query(10, ge=1),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch all public prompts with their details including:
    - Prompt information (title, description, etc.)
    - Creator username
    - Like count
    - Comment count
    - Fork count
    
    Parameters:
    - sort: Sort option for prompts, can be "newest" (default) or "most_liked"
    
    Returns a list of public prompts ordered by the specified sort option
    """   
    user_id = claims.user_id if claims else None
    controller = PromptLibraryController(db_session=session)
    return await controller.get_public_prompts(sort_option=sort, current_user_id=user_id, limit=limit, offset=offset)

@router.get("/prompts/org/", response_model=PublicPromptsListResponse)
async def get_org_public_prompts(
    sort: PromptSortOption = Query(PromptSortOption.NEWEST, description="Sort option for prompts"),
    limit: int = Query(10, ge=1),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch all Organization prompts with their details including:
    - Prompt information (title, description, etc.)
    - Creator username
    - Like count
    - Comment count
    - Fork count
    
    Parameters:
    - sort: Sort option for prompts, can be "newest" (default) or "most_liked"
    
    Returns a list of public prompts ordered by the specified sort option
    """   
    user_id = claims.user_id if claims else None
    account_id = claims.account_id if claims else None
    controller = PromptLibraryController(db_session=session)
    return await controller.get_org_prompts(sort_option=sort, current_user_id=user_id,account_id=account_id, limit=limit, offset=offset)

@router.get("/prompts/trending/", response_model=PublicPromptsListResponse)
async def get_trending_prompts(
    limit: int = Query(10, ge=1),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch trending public prompts based on like growth in the last 24 hours.
    """
    user_id = claims.user_id if claims else None
    controller = PromptLibraryController(db_session=session)
    return await controller.get_trending_prompts(current_user_id=user_id, limit=limit, offset=offset)


@router.get("/prompts/org/trending/", response_model=PublicPromptsListResponse)
async def get_org_trending_prompts(
    limit: int = Query(10, ge=1),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch organization trending prompts based on like growth in the last 24 hours.
    """
    user_id = claims.user_id if claims else None
    account_id = claims.account_id if claims else None
    controller = PromptLibraryController(db_session=session)
    return await controller.get_org_trending_prompts(current_user_id=user_id,account_id=account_id, limit=limit, offset=offset)

@router.post(
    "/prompts/{prompt_id}/toggle-like/",
    response_model=ToggleLikeResponse,
    status_code=status.HTTP_200_OK
)
async def toggle_prompt_like(
    prompt_id: int = Path(..., description="ID of the prompt to like/unlike"),
    request: ToggleLikeRequest = None,
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Toggle like on a prompt.
    - If the user hasn't liked the prompt, adds a like
    - If the user has already liked the prompt, removes the like
    
    Returns the updated like count and current like status.
    """
    if not request:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User ID is required"
        )
    
    # Verify user_id matches the JWT claim
    if request.user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )

    controller = PromptLibraryController(db_session=session)
    result = await controller.toggle_like(prompt_id=prompt_id, user_id=request.user_id)
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result


@router.post(
    "/prompts/{prompt_id}/comments/",
    response_model=dict,
    status_code=status.HTTP_201_CREATED
)
async def add_comment(
    prompt_id: int = Path(..., description="ID of the prompt to comment on"),
    request: AddCommentRequest = Body(...),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Add a new comment to a prompt."""
    # Verify user_id matches the JWT claim
    if request.user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )

    controller = PromptLibraryController(db_session=session)
    result = await controller.add_comment(
        prompt_id=prompt_id,
        user_id=request.user_id,
        comment_text=request.comment
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result


@router.get(
    "/prompts/{prompt_id}/comments/",
    response_model=CommentListResponse
)
async def get_comments(
    prompt_id: int = Path(..., description="ID of the prompt to get comments for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Get all active comments for a prompt (newest first)."""
    controller = PromptLibraryController(db_session=session)
    comments = await controller.get_comments(prompt_id)
    return {"comments": comments}


@router.delete(
    "/comments/{comment_id}/",
    response_model=dict
)
async def delete_comment(
    comment_id: int = Path(..., description="ID of the comment to delete"),
    user_id: int = Query(..., description="ID of the user making the request"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """Soft delete a comment (mark as deleted)."""
    # Verify user_id matches the JWT claim
    if user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )

    controller = PromptLibraryController(db_session=session)
    result = await controller.delete_comment(comment_id, user_id)
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result


@router.post(
    "/prompts/{prompt_id}/fork/",
    response_model=ForkPromptResponse,
    status_code=status.HTTP_201_CREATED
)
async def fork_prompt(
    prompt_id: int = Path(..., description="ID of the public prompt to fork"),
    request: ForkPromptRequest = Body(...),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fork a public prompt into the user's private prompts.
    
    Creates a private copy of the public prompt that the user can modify.
    Maintains a reference to the original prompt.
    
    Parameters:
    - prompt_id: ID of the public prompt to fork
    - user_id: ID of the user creating the fork
    - new_title: Optional new title for the forked prompt
    
    Returns the created fork details if successful.
    """
    # Verify user_id matches the JWT claim
    if request.user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )

    controller = PromptLibraryController(db_session=session)
    result = await controller.fork_prompt(
        original_prompt_id=prompt_id,
        user_id=request.user_id,
        new_title=request.new_title
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result


@router.get("/prompts/private/", response_model=PrivatePromptsListResponse)
async def get_private_prompts(
    user_id: int = Query(..., description="ID of the user to fetch private prompts for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch all private prompts for a specific user.
    
    For prompts that were forked from public prompts, includes information about:
    - Original prompt ID
    - Original prompt title
    - Original author's username
    
    Returns:
        List of private prompts ordered by creation date (newest first)
    """
    # Verify user_id matches the JWT claim
    if user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )

    controller = PromptLibraryController(db_session=session)
    prompts = await controller.get_private_prompts(user_id)
    return {"prompts": prompts}


@router.get("/users/{user_id}/prompts/public/", response_model=UserPublicPromptsResponse)
async def get_user_public_prompts(
    user_id: int = Path(..., description="ID of the user to fetch public prompts for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch all public prompts created by a specific user.
    
    Includes:
    - Basic prompt details
    - Like count
    - Comment count
    - Fork count
    - Author information
    
    Returns:
        List of public prompts ordered by creation date (newest first)
    """
    controller = PromptLibraryController(db_session=session)
    prompts = await controller.get_user_public_prompts(user_id)
    return {"prompts": prompts}


@router.get("/users/{user_id}/prompts/org/", response_model=UserPublicPromptsResponse)
async def get_user_org_prompts(
    user_id: int = Path(..., description="ID of the user to fetch Org prompts for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch all Org prompts created by a specific user.
    
    Includes:
    - Basic prompt details
    - Like count
    - Comment count
    - Fork count
    - Author information
    
    Returns:
        List of Org prompts ordered by creation date (newest first)
    """
    controller = PromptLibraryController(db_session=session)
    account_id = claims.account_id if claims else None
    prompts = await controller.get_user_org_prompts(user_id,account_id)
    return {"prompts": prompts}




@router.put(
    "/prompts/private/{prompt_id}/",
    response_model=EditPrivatePromptResponse,
    status_code=status.HTTP_200_OK
)
async def edit_private_prompt(
    prompt_id: int = Path(..., description="ID of the private prompt to edit"),
    request: EditPrivatePromptRequest = Body(...),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Edit a private prompt owned by the user.
    
    Allows updating:
    - Title
    - Description
    
    At least one field must be provided for update.
    """

    if request.user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )
    
    controller = PromptLibraryController(db_session=session)
    result = await controller.edit_private_prompt(
        prompt_id=prompt_id,
        user_id=request.user_id,
        new_title=request.new_title,
        new_description=request.new_description,
        recommended_model=request.recommended_model
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result


@router.post(
    "/prompts/{prompt_id}/share/",
    response_model=SharePromptResponse,
    status_code=status.HTTP_201_CREATED
)
async def share_private_prompt(
    prompt_id: int = Path(..., description="ID of the private prompt to share"),
    request: SharePromptRequest = Body(...),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Share a private prompt with another user via email.
    
    Parameters:
    - prompt_id: ID of the private prompt to share
    - user_id: ID of the prompt owner
    - recipient_email: Email of the user to share with
    
    Returns share details if successful.
    """
    if request.user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )
    controller = PromptLibraryController(db_session=session)
    result = await controller.share_private_prompt(
        prompt_id=prompt_id,
        owner_id=request.user_id,
        recipient_email=request.recipient_email
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result

@router.get(
    "/prompts/{prompt_id}/shares/",
    response_model=PromptSharesListResponse
)
async def get_prompt_shares(
    prompt_id: int = Path(..., description="ID of the prompt"),
    user_id: int = Query(..., description="ID of the prompt owner"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Get list of all users with whom a prompt has been shared.
    
    Includes:
    - Recipient name and email
    - Share status (pending/accepted)
    - Share timestamp
    
    Returns empty list if no shares exist or if prompt doesn't belong to user.
    """
    if user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )
    controller = PromptLibraryController(db_session=session)
    shares = await controller.get_prompt_shares(
        prompt_id=prompt_id,
        owner_id=user_id
    )
    
    return {"shares": shares}


@router.get(
    "/prompts/share-requests/",
    response_model=ShareRequestsListResponse
)
async def get_pending_share_requests(
    user_id: int = Query(..., description="ID of the recipient user"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Get list of all pending prompt share requests for a user.
    
    Includes:
    - Prompt details (id, title, description)
    - Sender information
    - Share timestamp
    - Status (always "Pending" for this endpoint)
    
    Returns empty list if no pending requests exist.
    """
    if user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id mismatch with token"
        )
    controller = PromptLibraryController(db_session=session)
    requests = await controller.get_pending_share_requests(
        recipient_id=user_id
    )
    
    return {"requests": requests}


@router.post(
    "/prompts/shares/{share_id}/respond/",
    response_model=ShareResponseResponse,
    status_code=status.HTTP_200_OK
)
async def respond_to_share_request(
    share_id: int = Path(..., description="ID of the share request to respond to"),
    request: ShareResponseRequest = Body(...),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Accept or reject a prompt share request.
    
    Parameters:
    - share_id: ID of the share request
    - user_id: ID of the recipient user
    - accept: True to accept, False to reject
    
    Returns the updated share details if successful.
    """
    # Verify user_id matches the JWT claim
    if request.user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User ID does not match the authenticated user"
        )

    controller = PromptLibraryController(db_session=session)
    result = await controller.respond_to_share_request(
        share_id=share_id,
        recipient_id=request.user_id,
        accept=request.accept
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result


@router.get(
    "/prompts/shares/accepted/",
    response_model=AcceptedSharesListResponse
)
async def get_accepted_shared_prompts(
    user_id: int = Query(..., description="ID of the user to get accepted shares for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Get list of all prompts that have been shared with the user and accepted.
    
    Returns a list of prompts with their details and information about who shared them.
    Prompts are ordered by share date (newest first).
    """
    # Verify user_id matches the JWT claim
    if user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User ID does not match the authenticated user"
        )
    
    controller = PromptLibraryController(db_session=session)
    prompts = await controller.get_accepted_shared_prompts(user_id)
    return {"prompts": prompts}


@router.get(
    "/prompts/{prompt_id}/fork-users",
    response_model=Dict[str, Any],
    status_code=status.HTTP_200_OK
)
async def get_fork_users_for_prompt(
    prompt_id: int = Path(..., description="ID of the prompt to get fork users for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Get list of all users who forked a specific prompt (only accessible by prompt owner)
    
    Includes:
    - Fork user details (id, name, email)
    - Fork timestamp
    - Original prompt ID
    
    Returns empty list if no forks exist.
    """
    # Verify ownership first
    controller = PromptLibraryController(db_session=session)
    fork_users = await controller.get_fork_users_for_prompt(
        prompt_id=prompt_id,
        owner_id=claims.user_id  # Only owner can see who forked
    )
    
    return {"fork_users": fork_users}



@router.post(
    "/users/{creator_id}/follow",
    response_model=Dict[str, Any],
    status_code=status.HTTP_201_CREATED
)
async def follow_creator(
    creator_id: int = Path(..., description="ID of the creator to follow"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Follow a public creator
    
    Validations:
    - Creator must exist and be public
    - Cannot follow yourself
    - No duplicate follows
    
    Returns:
    - Success message with follow details
    """
    # Validate not trying to follow self
    if creator_id == claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot follow yourself"
        )
    
    controller = PromptLibraryController(db_session=session)
    result = await controller.follow_creator(
        follower_id=claims.user_id,
        creator_id=creator_id
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result

@router.get(
    "/users/{user_id}/following",
    response_model=Dict[str, Any],
    status_code=status.HTTP_200_OK
)
async def get_following_users(
    user_id: int = Path(..., description="ID of the user to get following list for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Get list of users that the specified user is following
    
    Returns:
    - List of user profiles being followed with follow timestamp
    - Empty list if not following anyone
    """
    if user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Can only view your own following list"
        )
    
    controller = PromptLibraryController(db_session=session)
    following = await controller.get_following_users(user_id)
    
    return {"following": following}


@router.get(
    "/users/{user_id}/followers",
    response_model=Dict[str, Any],
    status_code=status.HTTP_200_OK
)
async def get_follower_users(
    user_id: int = Path(..., description="ID of the user to get followers list for"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Get list of users who are following the specified user
    
    Returns:
    - List of follower profiles with follow timestamp
    - Empty list if no followers
    """
    if user_id != claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Can only view your own followers list"
        )
    
    controller = PromptLibraryController(db_session=session)
    followers = await controller.get_follower_users(user_id)
    
    return {"followers": followers}

@router.delete(
    "/users/{creator_id}/unfollow",
    response_model=Dict[str, Any],
    status_code=status.HTTP_200_OK
)
async def unfollow_creator(
    creator_id: int = Path(..., description="ID of the creator to unfollow"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Unfollow a creator
    
    Validations:
    - Must be following the creator
    - Cannot unfollow yourself
    
    Returns:
    - Success message with unfollow details
    """
    # Validate not trying to unfollow self
    if creator_id == claims.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot unfollow yourself"
        )
    
    controller = PromptLibraryController(db_session=session)
    result = await controller.unfollow_creator(
        follower_id=claims.user_id,
        creator_id=creator_id
    )
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result["message"]
        )
    
    return result

@router.delete("/prompts/{prompt_id}", response_model=dict)
async def delete_prompt(
    prompt_id: int = Path(..., description="The ID of the prompt to delete"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Delete a prompt. Only the owner of the prompt can delete it.
    This is a soft delete - the prompt is marked as deleted but remains in the database.
    """
    controller = PromptLibraryController(db_session=session)
    result = await controller.delete_prompt(prompt_id, claims.user_id)
    
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN if "permission" in result["message"].lower() 
            else status.HTTP_404_NOT_FOUND,
            detail=result["message"]
        )
    
    return result

@router.get("/creators/org/", response_model=Dict[str, Any])
async def get_org_creators(
    limit: int = Query(50, ge=1, le=100, description="Maximum number of creators to return"),
    offset: int = Query(0, ge=0, description="Number of creators to skip"),
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
):
    """
    Fetch all creators in the organization with their aggregated stats.
    This is optimized for the Creator leaderboard.
    
    Returns:
        List of creators with their prompt count, total likes, and total forks
    """
    account_id = claims.account_id if claims else None
    if not account_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account ID is required"
        )
    
    controller = PromptLibraryController(db_session=session)
    return await controller.get_org_creators(account_id=account_id, limit=limit, offset=offset)