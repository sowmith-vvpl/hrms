"""
Audit Log API Routes - read-only access to the audit trail.
Access is controlled by the "auditLogs.view" permission in the role matrix.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import Optional
import logging

from app.core.database import get_db
from app.core.rbac import require_permission
from app.models.user import User
from app.services import audit_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/audit-logs', tags=['Audit Logs'])


@router.get(
    '',
    response_model=dict,
    summary='List audit log entries (newest first)'
)
def list_audit_logs(
    search: Optional[str] = Query(None, description='Matches user, target or description'),
    action: Optional[str] = Query(None),
    module: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias='status', pattern='^(success|failed)$'),
    date_from: Optional[str] = Query(None, description='ISO date or datetime (inclusive)'),
    date_to: Optional[str] = Query(None, description='ISO date or datetime (exclusive for datetimes)'),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_permission('auditLogs', 'view')),
    db: Session = Depends(get_db),
):
    try:
        return audit_service.query_logs(
            db,
            search=search,
            action=action,
            module=module,
            status=status_filter,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Invalid date filter. Use YYYY-MM-DD or an ISO datetime.'
        )
    except Exception as e:
        logger.error(f'Error fetching audit logs: {e}')
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail='Error fetching audit logs'
        )


@router.get(
    '/filters',
    response_model=dict,
    summary='Distinct actions and modules present in the audit trail'
)
def audit_log_filters(
    current_user: User = Depends(require_permission('auditLogs', 'view')),
    db: Session = Depends(get_db),
):
    try:
        return audit_service.filter_options(db)
    except Exception as e:
        logger.error(f'Error fetching audit filters: {e}')
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail='Error fetching audit filters'
        )
