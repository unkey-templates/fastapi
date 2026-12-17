# Railpack looks for this file in the repository root. With fastapi and uvicorn
# in production dependencies, it starts:
#   uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
from app.main import app

__all__ = ["app"]
