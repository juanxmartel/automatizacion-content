from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from automatizacion_content.api.admin_auth import require_admin_token
from automatizacion_content.niches.repository import NicheConflictError, NicheRepository
from automatizacion_content.niches.schemas import (
    Niche,
    NicheCreate,
    NichePatch,
    NicheSummary,
)
from automatizacion_content.niches.security import URLValidationError

router = APIRouter(prefix="/niches", tags=["niches"])


def _repo(request: Request) -> NicheRepository:
    repo = getattr(request.app.state, "niche_repo", None)
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="niches subsystem not initialised",
        )
    return repo


@router.post(
    "",
    response_model=Niche,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_token)],
)
async def create_niche(body: NicheCreate, request: Request) -> Niche:
    repo = _repo(request)
    try:
        return await repo.create(body)
    except NicheConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except URLValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("", response_model=list[NicheSummary])
async def list_niches(request: Request) -> list[NicheSummary]:
    return await _repo(request).list_all()


@router.get(
    "/{slug}",
    response_model=Niche,
    dependencies=[Depends(require_admin_token)],
)
async def get_niche(slug: str, request: Request) -> Niche:
    niche = await _repo(request).get(slug)
    if niche is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"niche '{slug}' not found")
    return niche


@router.put(
    "/{slug}",
    response_model=Niche,
    dependencies=[Depends(require_admin_token)],
)
async def update_niche(slug: str, body: NichePatch, request: Request) -> Niche:
    try:
        niche = await _repo(request).update(slug, body)
    except URLValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if niche is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"niche '{slug}' not found")
    return niche


@router.delete(
    "/{slug}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin_token)],
)
async def delete_niche(slug: str, request: Request) -> Response:
    if not await _repo(request).delete(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"niche '{slug}' not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
