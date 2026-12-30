"""Safety, GDPR export/delete, and Admin moderation queue endpoints."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rate_limit import rate_limit_dependency
from app.core.security import get_current_user_claims, verify_csrf_double_submit
from app.db.models import Block, Match, Report, User, UserRoleEnum
from app.db.session import get_db_session
from app.schemas import AdminReportUpdateRequest, BlockCreateRequest, ReportCreateRequest

router = APIRouter(tags=["safety"])


@router.post(
    "/blocks",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_double_submit)],
)
async def block_user(
    payload: BlockCreateRequest,
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """Block a user and immediately deactivate any shared mutual Match."""
    blocker_id = UUID(str(claims["sub"]))
    if blocker_id == payload.blocked_user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot block yourself"
        )
    existing_block = (
        await session.execute(
            select(Block).where(
                and_(
                    Block.blocker_id == blocker_id,
                    Block.blocked_id == payload.blocked_user_id,
                )
            )
        )
    ).scalar_one_or_none()
    if existing_block is None:
        session.add(
            Block(
                blocker_id=blocker_id,
                blocked_id=payload.blocked_user_id,
                reason=payload.reason,
            )
        )

    await session.execute(
        update(Match)
        .where(
            or_(
                and_(
                    Match.user1_id == blocker_id,
                    Match.user2_id == payload.blocked_user_id,
                ),
                and_(
                    Match.user1_id == payload.blocked_user_id,
                    Match.user2_id == blocker_id,
                ),
            )
        )
        .values(is_active=False)
    )
    await session.flush()
    return {"status": "blocked"}


@router.post(
    "/reports",
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(verify_csrf_double_submit),
        Depends(rate_limit_dependency("reports", max_requests=10, window_seconds=300)),
    ],
)
async def report_user(
    payload: ReportCreateRequest,
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Submit a safety report against a profile or chat message into the Admin queue."""
    reporter_id = UUID(str(claims["sub"]))
    report = Report(
        reporter_id=reporter_id,
        reported_id=payload.reported_user_id,
        reason=payload.reason,
        details=payload.details,
    )
    session.add(report)
    await session.flush()
    return {"status": "report_submitted", "report_id": str(report.id)}


@router.get("/account/export")
async def export_gdpr_data(
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """GDPR Article 20 data portability export endpoint."""
    user_id = UUID(str(claims["sub"]))
    user = (
        await session.execute(
            select(User)
            .where(User.id == user_id)
            .options(
                selectinload(User.profile),
                selectinload(User.preference),
                selectinload(User.personality),
                selectinload(User.values),
                selectinload(User.user_tags),
            )
        )
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return {
        "user_id": str(user.id),
        "email": user.email,
        "date_of_birth": user.date_of_birth.isoformat(),
        "created_at": user.created_at.isoformat(),
        "profile": {
            "display_name": user.profile.display_name if user.profile else None,
            "city": user.profile.city if user.profile else None,
            "intent": user.profile.intent.value if user.profile else None,
            "height_cm": user.profile.height_cm if user.profile else None,
            "weight_kg": user.profile.weight_kg if user.profile else None,
        },
        "tags": [
            {"tag_id": ut.tag_id, "kind": ut.kind.value, "importance": ut.importance}
            for ut in user.user_tags
        ],
    }


@router.delete(
    "/account",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_csrf_double_submit)],
)
async def delete_account(
    immediate_hard_delete: bool = True,
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """GDPR account deletion (supports immediate hard delete of all PII via ON DELETE CASCADE or 30-day purge)."""
    user_id = UUID(str(claims["sub"]))
    if immediate_hard_delete:
        await session.execute(delete(User).where(User.id == user_id))
        return {"status": "pii_hard_deleted"}

    await session.execute(
        update(User)
        .where(User.id == user_id)
        .values(is_active=False, deletion_requested_at=datetime.now(tz=UTC))
    )
    return {"status": "scheduled_for_hard_delete_within_30_days"}


def _require_admin(claims: dict[str, Any] = Depends(get_current_user_claims)) -> dict[str, Any]:
    if claims.get("role") != UserRoleEnum.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required"
        )
    return claims


@router.get("/admin/reports", dependencies=[Depends(_require_admin)])
async def list_moderation_reports(
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """Admin endpoint to inspect the open safety report queue."""
    stmt = select(Report).order_by(Report.created_at.desc()).limit(100)
    reports = list((await session.execute(stmt)).scalars().all())
    return [
        {
            "id": str(r.id),
            "reporter_id": str(r.reporter_id),
            "reported_id": str(r.reported_id),
            "reason": r.reason,
            "details": r.details,
            "status": r.status.value,
            "created_at": r.created_at.isoformat(),
        }
        for r in reports
    ]


@router.patch(
    "/admin/reports/{report_id}",
    dependencies=[Depends(_require_admin), Depends(verify_csrf_double_submit)],
)
async def resolve_moderation_report(
    report_id: UUID,
    payload: AdminReportUpdateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """Admin endpoint to resolve a report and optionally suspend the reported user."""
    report = (
        await session.execute(select(Report).where(Report.id == report_id))
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    report.status = payload.status
    report.admin_notes = payload.admin_notes
    if payload.suspend_reported_user:
        await session.execute(
            update(User)
            .where(User.id == report.reported_id)
            .values(is_suspended=True, is_active=False)
        )
    await session.flush()
    return {"status": "updated"}
