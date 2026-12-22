from uuid import uuid4

from sqlalchemy import func, select

from app.errors import DomainError
from app.models import History, TrainingRequest, now
from app.states import get_state


def find_request(db, item_id, lock=False):
    stmt = select(TrainingRequest).where(TrainingRequest.id == item_id)
    if lock:
        stmt = stmt.with_for_update()
    item = db.scalar(stmt)
    if item is None:
        raise DomainError(404, "not_found", "Заявка не найдена")
    return item


def record(db, item, action, old, role, actor, comment):
    db.add(History(request_id=item.id, action=action, from_status=old, to_status=item.status,
                   actor_role=role, actor=actor, comment=comment))


def create_request(db, data, role, actor):
    if role != "employee":
        raise DomainError(403, "forbidden", "Создавать заявки может только сотрудник")
    with db.begin():
        uid = uuid4()
        item = TrainingRequest(id=uid, number=f"TR-{uid.hex[:12].upper()}",
                               status="draft", **data.model_dump())
        db.add(item)
        db.flush()
        record(db, item, "create", None, role, actor, None)
    return item


def execute_action(db, item_id, action, role, actor, payload):
    with db.begin():
        item = find_request(db, item_id, lock=True)
        old = item.status
        get_state(old).apply(item, action, role, payload)
        item.updated_at = now()
        record(db, item, action, old, role, actor, payload.comment)
        db.flush()
    return item


def list_requests(db, statuses, created_from, created_to, department, limit, offset):
    filters = []
    if statuses:
        filters.append(TrainingRequest.status.in_(statuses))
    if created_from:
        filters.append(TrainingRequest.created_at >= created_from)
    if created_to:
        filters.append(TrainingRequest.created_at <= created_to)
    if department:
        filters.append(TrainingRequest.department == department)
    count = db.scalar(select(func.count()).select_from(TrainingRequest).where(*filters))
    items = db.scalars(select(TrainingRequest).where(*filters).order_by(
        TrainingRequest.created_at.desc(), TrainingRequest.id.desc()).limit(limit).offset(offset)).all()
    return {"items": items, "total": count}


def history(db, item_id):
    find_request(db, item_id)
    return db.scalars(select(History).where(History.request_id == item_id).order_by(History.id)).all()
