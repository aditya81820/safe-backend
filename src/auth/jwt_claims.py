from fastapi import Depends, HTTPException, status,Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from src.validation_models.jwt_claims import JWTClaims
from src.auth.jwt_decoder import JWTDecoder
from pydantic import ValidationError
import os
from dotenv import load_dotenv
import jwt
from datetime import datetime, timedelta
from src.env import settings

# Load environment variables
load_dotenv()

security = HTTPBearer()
API_KEY = settings.API_KEY

# Initialize JWTDecoder with required parameters
jwt_decoder = JWTDecoder(
    secret=settings.JWT_SECRET_KEY,  # Use the same secret key as token generator
    algorithms=settings.JWT_ALGORITHM,  # Use the same algorithm as token generator
)

def get_claims(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> JWTClaims:
    token = credentials.credentials
    
    # If token starts with Bearer, strip it
    if token.startswith('Bearer '):
        token = token[7:]
    
    try:
        # Step 1: decode & validate signature + exp
        raw_claims = jwt_decoder.get_all_claims(token)
    except ValueError as e:
        if "expired" in str(e).lower():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="token_expired",
                headers={"WWW-Authenticate": "Bearer"},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        # Step 2: validate structure and allowed values
        return JWTClaims(**raw_claims)
    except ValidationError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="invalid_token_claims",
        )
    
def admin_claims(
    account_id: int,
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> JWTClaims:
    # First get the claims using the existing function
    claims = get_claims(credentials)

    # Check if user is an admin
    if claims.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="admin_access_required",
        )

    # Validate account_id matches the claim
    if claims.account_id != account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="account_id_mismatch",
        )

    return claims

def standard_claims(
    account_id: int,
    user_id: int,
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> JWTClaims:
    # First get the claims using the existing function
    claims = get_claims(credentials)
    
    # Validate account_id matches the claim
    if claims.account_id != account_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="account_id_mismatch",
        )
    
    # Validate user_id matches the claim
    if claims.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id_mismatch",
        )
    
    return claims



def verify_api_key(api_key: str = Header(...)):
    if api_key != API_KEY:
        raise HTTPException(status_code=403, detail="Unauthorized")