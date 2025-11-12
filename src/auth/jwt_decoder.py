import jwt
from jwt import ExpiredSignatureError, InvalidTokenError
from typing import Optional, Dict, Any

class JWTDecoder:
    def __init__(self, secret: str, algorithms: Optional[list] = None, audience: Optional[str] = None):
        self.secret = secret
        self.algorithms = algorithms or ["HS256"]
        self.audience = audience

    def decode_token(self, token: str) -> Dict[str, Any]:
        try:
            payload = jwt.decode(
                token,
                self.secret,
                algorithms=self.algorithms,
                audience=self.audience,
            )
            return payload
        except ExpiredSignatureError:
            raise ValueError("Token has expired")
        except InvalidTokenError as e:
            raise ValueError(f"Invalid token: {str(e)}")
        except Exception as e:
            raise ValueError(f"Invalid token: {str(e)}")

    def get_all_claims(self, token: str) -> Dict[str, Any]:
        return self.decode_token(token)

    def get_headers(self, token: str) -> Dict[str, Any]:
        return jwt.get_unverified_header(token)