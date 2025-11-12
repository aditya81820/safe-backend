from mangum import Mangum
from src.main import app  # assuming your FastAPI app is in main.py

handler = Mangum(app)