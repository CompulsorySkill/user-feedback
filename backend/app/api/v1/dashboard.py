"""首页聚合端点（公开）。"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import DashboardServiceDep
from app.schemas.dashboard import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardSummary, summary="首页聚合数据（公开）")
async def read_dashboard(service: DashboardServiceDep) -> DashboardSummary:
    return await service.summary()
