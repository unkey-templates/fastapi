from fastapi import APIRouter

from app.api.auth import router as auth_router
from app.api.bookmarks import router as bookmarks_router
from app.api.collections import router as collections_router
from app.api.demo import router as demo_router
from app.api.notes import router as notes_router
from app.api.tags import router as tags_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(collections_router)
api_router.include_router(bookmarks_router)
api_router.include_router(tags_router)
api_router.include_router(notes_router)
api_router.include_router(demo_router)
