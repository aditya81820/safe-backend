from sqlalchemy.ext.declarative import declarative_base

# Unified Base for all models
Base = declarative_base()

# Import all models here to ensure they are registered
from .user import User  # noqa
from .chat import Chat  # noqa
from .prompt_library import Prompt, PromptComment, PromptLike, PromptFork , PromptShare , UserFollow
from .user import Account  # noqa
from .user_preferences import UserPreferences
# Add additional models as you create them