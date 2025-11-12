from collections.abc import Sequence

from fastapi import APIRouter
from fastapi import Depends,HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from src.auth.jwt_claims import standard_claims, verify_api_key
from src.database_models.rdbms_models.user import Account, User as UserModel
from src.db import get_db
from src.validation_models.jwt_claims import JWTClaims
from src.database_models.rdbms_models.user import User
from src.validation_models.user import UserCreate
from src.validation_models.user import  UserPreferencesResponse, UserPreferencesSubmit
from sqlalchemy.orm import selectinload 
from src.database_models.rdbms_models.user_preferences import UserPreferences

#from src.database_models.nosql_models.user import async_save_user, async_get_user

router = APIRouter()


# @router.get("/users", response_model=list[User])
# async def get_users(limit: int = 10, offset: int = 0, session: AsyncSession = Depends(get_db), claims: JWTClaims = Depends(standard_claims)) -> Sequence[User]:
#     result = await session.execute(select(UserModel).offset(offset).limit(limit))
#     users = result.scalars().all()
#     # user_1_dynamo = await async_get_user(user_id=1)
#     # print(f"got user {user_1_dynamo.user_id} from dynamo")
#     return users


@router.post("/user", response_model=UserCreate)
async def create_user(
    user: UserCreate,
    session: AsyncSession = Depends(get_db),
    api_key: str = Depends(verify_api_key)
) -> UserCreate:
    """
    Create a new user in the database and return the created user.
    If the account doesn't exist, create the account as well.
    """
    # Check if account exists
    result = await session.execute(select(Account).where(Account.id == user.account_id))
    account = result.scalar_one_or_none()

    # If not, create it
    if not account:
        account = Account(id=user.account_id)
        session.add(account)
        await session.flush()  # Flush to generate necessary data without committing

    # Create the user
    new_user = User(
        id=user.id,
        name=user.name,
        account_id=account.id,
        email=user.email
    )
    session.add(new_user)
    await session.commit()
    await session.refresh(new_user)
    return new_user


@router.post("/users/{user_id}/preferences", response_model=UserPreferencesResponse)
async def save_or_update_user_preferences(
    user_id: int,
    preferences: UserPreferencesSubmit,
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
) -> UserPreferencesResponse:
    """
    Create or update user preferences in a single operation.
    Works for both initial form submission and updates.
    """
    # Verify user exists
    result = await session.execute(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.preferences))
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Check if preferences already exist
    if user.preferences:
        # Update existing preferences
        prefs = user.preferences
        update_data = preferences.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(prefs, field, value)
    else:
        # Create new preferences
        prefs = UserPreferences(
            user_id=user_id,
            **preferences.model_dump()
        )
        session.add(prefs)
        user.preferences = prefs
    
    await session.commit()
    await session.refresh(prefs)
    
    return prefs

@router.get("/users/{user_id}/preferences", response_model=UserPreferencesResponse)
async def get_user_preferences(
    user_id: int,
    session: AsyncSession = Depends(get_db),
    claims: JWTClaims = Depends(standard_claims)
) -> UserPreferencesResponse:
    """Get current preferences (returns empty fields if none exist)"""
    result = await session.execute(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.preferences))
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Return empty preferences if none exist
    if not user.preferences:
        return UserPreferencesResponse(
            user_id=user_id,
            preferred_name=None,
            profession=None,
            traits=None,
            additional_info=None
        )
    
    return user.preferences