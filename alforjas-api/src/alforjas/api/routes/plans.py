from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import Response

from alforjas.api.deps import OverpassDep, Owner, SessionDep, read_uploads
from alforjas.schemas import (
    AutoStagesIn,
    Ok,
    PlanDetail,
    PlanListItem,
    PlanUpdate,
    WaypointIn,
    WaypointSearchIn,
)
from alforjas.services import plans

router = APIRouter(prefix="/api/plans", tags=["planificador"], dependencies=[Owner])


@router.get("")
async def list_plans(session: SessionDep) -> list[PlanListItem]:
    return await plans.list_plans(session)


@router.post("")
async def create_plan(
    session: SessionDep,
    file: UploadFile = File(..., description="La ruta en GPX o KML"),
    name: str = Form("", max_length=200),
) -> PlanDetail:
    [(filename, data)] = await read_uploads([file], max_mb=50, max_files=1)
    return await plans.create(session, filename, data, name)


@router.get("/{plan_id}")
async def get_plan(plan_id: int, session: SessionDep) -> PlanDetail:
    return await plans.get_plan(session, plan_id)


@router.patch("/{plan_id}")
async def update_plan(plan_id: int, body: PlanUpdate, session: SessionDep) -> PlanDetail:
    return await plans.update(session, plan_id, body)


@router.delete("/{plan_id}")
async def delete_plan(plan_id: int, session: SessionDep) -> Ok:
    await plans.delete(session, plan_id)
    return Ok()


@router.post("/{plan_id}/reverse")
async def reverse_plan(plan_id: int, session: SessionDep) -> PlanDetail:
    return await plans.reverse(session, plan_id)


@router.post("/{plan_id}/auto-stages")
async def auto_stages(plan_id: int, body: AutoStagesIn, session: SessionDep) -> PlanDetail:
    return await plans.auto_stages(session, plan_id, body)


@router.post("/{plan_id}/waypoints/search")
async def search_waypoints(
    plan_id: int, body: WaypointSearchIn, session: SessionDep, overpass: OverpassDep
) -> PlanDetail:
    return await plans.search_waypoints(session, plan_id, body, overpass)


@router.post("/{plan_id}/waypoints")
async def add_waypoint(plan_id: int, body: WaypointIn, session: SessionDep) -> PlanDetail:
    return await plans.add_waypoint(session, plan_id, body)


@router.delete("/{plan_id}/waypoints")
async def clear_waypoints(plan_id: int, session: SessionDep) -> PlanDetail:
    return await plans.clear_waypoints(session, plan_id)


@router.delete("/{plan_id}/waypoints/{waypoint_id:path}")
async def delete_waypoint(plan_id: int, waypoint_id: str, session: SessionDep) -> PlanDetail:
    return await plans.delete_waypoint(session, plan_id, waypoint_id)


@router.get("/{plan_id}/gpx")
async def download_gpx(
    plan_id: int,
    session: SessionDep,
    stage: int | None = Query(None, ge=1, description="Solo esa etapa; sin él, todas en un fichero"),
) -> Response:
    filename, body = await plans.export_gpx(session, plan_id, stage)
    return Response(
        body,
        media_type="application/gpx+xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
