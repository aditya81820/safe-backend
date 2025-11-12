import asyncio
import subprocess
from sqlalchemy.future import select
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from src.routes.users import router as users_router
from src.routes.proxy import router as proxy_router
from src.routes.prompt_library import router as prompt_library_router
from dotenv import load_dotenv
import os
from src.db import engine, init_db
from src.database_models.rdbms_models.user import User
from src.database_models.rdbms_models import Base
from src.db import async_session
from src.auth.jwt_claims import verify_api_key
from src.routes.groups import router as groups_router
from src.routes.labs import router as labs_router
from src.routes.general_chat import router as general_chat_router
from src.routes.lab_chat import router as lab_chat_router
from src.env import settings

# Local realtime WS (only enabled in LOCAL mode)
if settings.LOCAL:
    from src.realtime.local_ws import router as local_ws_router, init_ws_background

load_dotenv()

DEBUG = os.getenv("DEBUG", "false").lower() == "true"

app = FastAPI(
    debug=DEBUG,
    # docs_url=None,
    # redoc_url=None,
    # openapi_url=None
)


# 🔹 Add CORS middleware (adjust "allow_origins" as needed)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://safe.bytemasks.com","http://localhost:5173"],  # Change "*" to ["http://localhost:5173"] for more security
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*","Authorization"],
)

# Include routers
app.include_router(users_router, prefix="/api/identity", tags=["Users"])
app.include_router(proxy_router, prefix="/api/proxy", tags=["proxy"])
app.include_router(prompt_library_router, prefix="/api/prompt-library", tags=["Prompt Library"])
app.include_router(groups_router, prefix="/api/groups", tags=["Groups"])
app.include_router(labs_router, prefix="/api/labs", tags=["Labs"])
app.include_router(general_chat_router, prefix="/api/general-chat", tags=["General Chat"])
app.include_router(lab_chat_router, prefix="/api/lab-chat", tags=["Lab Chat"])

# Enable local WebSocket endpoint and background worker in LOCAL mode
if settings.LOCAL:
    app.include_router(local_ws_router, tags=["Local WS"])
    init_ws_background(app)

@app.get("/test")
async def read_root():
    return {"message": "Welcome to the ByteMasks Safe!"}

@app.post("/run-migrations")
def run_migrations_api(api_key: str = Depends(verify_api_key)):
    """Run Alembic migrations (upgrade head) via API."""
    result = subprocess.run(["alembic", "upgrade", "head"], capture_output=True, text=True)
    return {
        "status": "success" if result.returncode == 0 else "error",
        "stdout": result.stdout,
        "stderr": result.stderr,
        "returncode": result.returncode
    }