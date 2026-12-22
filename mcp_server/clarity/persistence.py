"""
Backend persistence for Clarity clusters.

Handles saving and retrieving cluster snapshots via the backend API.
Failures are logged but don't crash tool responses - user still sees their clusters.

IMPORTANT:
    This module intentionally does NOT normalize or merge cluster state.
    It is a pure read/write layer. Reconciliation logic (if ever needed) lives
    in the load_saved_board tool, not here.

TIMEOUT GUARANTEE:
    All HTTP calls are wrapped with asyncio.wait_for(timeout=TIMEOUT_S).
    TIMEOUT_S=8.0 leaves margin within the ~10s MCP execution window.
"""

import asyncio

import structlog

TIMEOUT_S = 8.0

from .http_client import get_http_client
from .config import BACKEND_URL, INTERNAL_API_SECRET

logger = structlog.get_logger(__name__)


async def persist_cluster(
    user_id: str,
    cluster_data: dict,
    thoughts_exhausted: bool,
    correctly_clustered: bool | None,
    correlation_id: str | None = None,
    content_hash: str | None = None,
) -> str | None:
    """
    Persist cluster snapshot to backend.

    Args:
        user_id: User ID from JWT
        cluster_data: Logical cluster data (no UI metadata)
        thoughts_exhausted: DEPRECATED - always pass False
        correctly_clustered: DEPRECATED - always pass None
        correlation_id: Optional correlation ID for distributed tracing
        content_hash: SHA256 hash of board content for saved state detection

    Returns:
        cluster_id on success, None on failure

    Note:
        Failure is logged but doesn't raise - caller can continue without persistence.
    """
    # Bind correlation_id to logger for consistent tracing
    log = logger.bind(correlation_id=correlation_id) if correlation_id else logger

    try:
        # Build headers
        headers = {"X-User-ID": user_id}
        if INTERNAL_API_SECRET:
            headers["X-Internal-Secret"] = INTERNAL_API_SECRET
        if correlation_id:
            headers["X-Correlation-ID"] = correlation_id

        # Build payload
        payload = {
            "cluster_data": cluster_data,
            "thoughts_exhausted": thoughts_exhausted,
            "correctly_clustered": correctly_clustered,
        }
        if content_hash is not None:
            payload["content_hash"] = content_hash

        client = get_http_client()
        response = await asyncio.wait_for(
            client.post(
                f"{BACKEND_URL}/api/clarity/clusters",
                headers=headers,
                json=payload,
            ),
            timeout=TIMEOUT_S,
        )

        if response.status_code == 201:
            cluster_id = response.json().get("cluster_id")
            if not cluster_id:
                # Backend returned 201 but missing cluster_id - contract violation
                log.warning("clarity.persist.malformed_response",
                           user_id=user_id,
                           response_bytes=len(response.content))
                return None
            log.info("clarity.persist.success",
                    cluster_id=cluster_id,
                    user_id=user_id)
            return cluster_id

        # Granular error handling for better observability
        if response.status_code in (401, 403):
            # Auth issues: likely internal secret mismatch or missing user
            log.error("clarity.persist.auth_failed",
                     status=response.status_code,
                     user_id=user_id,
                     response_bytes=len(response.content))
        elif response.status_code == 422:
            # Validation failed: likely schema drift between MCP and backend
            log.error("clarity.persist.validation_failed",
                     status=response.status_code,
                     user_id=user_id,
                     response_bytes=len(response.content))
        else:
            # Other errors (404, 500, etc.)
            log.warning("clarity.persist.failed",
                       status=response.status_code,
                       user_id=user_id,
                       response_bytes=len(response.content))
        return None

    except Exception as e:
        log.warning("clarity.persist.error",
                   error_type=type(e).__name__,
                   user_id=user_id)
        return None


async def get_cluster(user_id: str, correlation_id: str | None = None) -> dict | None:
    """
    Fetch user's cluster snapshot from backend.

    Args:
        user_id: User ID from JWT
        correlation_id: Optional correlation ID for distributed tracing

    Returns:
        - Full response dict on success (cluster_id, cluster_data, thoughts_exhausted,
          correctly_clustered, created_at)
        - None if no snapshot exists (404)
        - {"status": "error"} sentinel on backend errors (5xx, timeout, exception)

    Note:
        Failure is logged but doesn't raise - caller checks for error sentinel.
    """
    # Bind correlation_id to logger for consistent tracing
    log = logger.bind(correlation_id=correlation_id) if correlation_id else logger

    try:
        # Build headers
        headers = {"X-User-ID": user_id}
        if INTERNAL_API_SECRET:
            headers["X-Internal-Secret"] = INTERNAL_API_SECRET
        if correlation_id:
            headers["X-Correlation-ID"] = correlation_id

        client = get_http_client()
        response = await asyncio.wait_for(
            client.get(
                f"{BACKEND_URL}/api/clarity/clusters",
                headers=headers,
            ),
            timeout=TIMEOUT_S,
        )

        if response.status_code == 200:
            data = response.json()
            # Contract: backend returns single dict, not list
            if isinstance(data, list):
                log.warning("clarity.retrieve.contract_violation",
                           user_id=user_id,
                           error="Backend returned list, expected dict")
                return {"status": "error"}
            log.info("clarity.retrieve.success",
                    cluster_id=data.get("cluster_id"),
                    user_id=user_id)
            return data

        if response.status_code == 404:
            # Expected: user has no snapshot yet
            log.debug("clarity.retrieve.not_found",
                     user_id=user_id)
            return None

        # Granular error handling for better observability
        if response.status_code in (401, 403):
            # Auth issues: likely internal secret mismatch or missing user
            log.error("clarity.retrieve.auth_failed",
                     status=response.status_code,
                     user_id=user_id,
                     response_bytes=len(response.content))
        else:
            # Other errors (500, etc.)
            log.warning("clarity.retrieve.failed",
                       status=response.status_code,
                       user_id=user_id,
                       response_bytes=len(response.content))
        return {"status": "error"}

    except Exception as e:
        log.warning("clarity.retrieve.error",
                   error_type=type(e).__name__,
                   user_id=user_id)
        return {"status": "error"}


async def delete_cluster(user_id: str, correlation_id: str | None = None) -> dict:
    """
    Delete user's cluster snapshot from backend.

    Args:
        user_id: User ID from JWT
        correlation_id: Optional correlation ID for distributed tracing

    Returns:
        Response dict with status and details:
        - {"status": "deleted", "deleted": {"clarity_clusters": N}}
        - {"status": "no_data"}
        - {"status": "rejected", "message": "..."}  (confirm missing)
        - {"status": "error", "message": "..."}

    Note:
        Always returns a dict, never raises. Caller handles status appropriately.
    """
    # Bind correlation_id to logger for consistent tracing
    log = logger.bind(correlation_id=correlation_id) if correlation_id else logger

    log.info("clarity.delete.starting", user_id=user_id)

    try:
        # Build headers
        headers = {"X-User-ID": user_id}
        if INTERNAL_API_SECRET:
            headers["X-Internal-Secret"] = INTERNAL_API_SECRET
        if correlation_id:
            headers["X-Correlation-ID"] = correlation_id

        client = get_http_client()
        # Use request() instead of delete() because httpx delete() doesn't support json param
        response = await asyncio.wait_for(
            client.request(
                "DELETE",
                f"{BACKEND_URL}/api/clarity/data",
                headers=headers,
                # The MCP tool has no confirm parameter (Claude's approval prompt for the
                # destructive annotation is the user-facing safeguard); the backend still
                # requires confirm=True as a guard against accidental callers.
                json={"confirm": True},
            ),
            timeout=TIMEOUT_S,
        )

        if response.status_code == 200:
            data = response.json()
            log.info("clarity.delete.success",
                    user_id=user_id,
                    status=data.get("status"))
            return data

        # Auth issues
        if response.status_code in (401, 403):
            log.error("clarity.delete.auth_failed",
                     status=response.status_code,
                     user_id=user_id,
                     response_bytes=len(response.content))
            return {"status": "error", "message": "The MindSort AI server could not authorize the request to its storage service, so the board was not deleted. Please try again later or contact mindsort@priority-guard.com."}

        # Validation failed (confirm=false)
        if response.status_code == 400:
            log.warning("clarity.delete.rejected",
                       status=response.status_code,
                       user_id=user_id,
                       response_bytes=len(response.content))
            return {"status": "rejected", "message": response.json().get("detail", "Deletion rejected.")}

        # Other errors (500, etc.)
        log.error("clarity.delete.failed",
                 status=response.status_code,
                 user_id=user_id,
                 response_bytes=len(response.content))
        return {"status": "error", "message": "Deleting your MindSort AI board could not be confirmed. Please try again later or contact mindsort@priority-guard.com."}

    except Exception as e:
        log.error("clarity.delete.error",
                 error_type=type(e).__name__,
                 user_id=user_id)
        return {"status": "error", "message": "Deleting your MindSort AI board could not be confirmed. Please try again later or contact mindsort@priority-guard.com."}
