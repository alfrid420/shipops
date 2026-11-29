"""Config vars — environment settings per project.

Values are Fernet-encrypted at rest and the API only ever returns a
masked preview. The full value is never sent to a browser or a log.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, ConfigVar, User
from ..schemas import ConfigVarCreate, ConfigVarOut
from ..security import decrypt_value, encrypt_value, mask_value, require_role
from ..serializers import user_out  # noqa: F401  (keeps import style consistent)

router = APIRouter(prefix="/api", tags=["config"])


def _out(var: ConfigVar):
    return {
        "id": var.id,
        "project": var.project,
        "key": var.key,
        "masked_value": mask_value(decrypt_value(var.value_enc)),
        "updated_at": var.updated_at,
    }


@router.get("/projects/{project}/config", response_model=list[ConfigVarOut])
def list_config(project: str, db: Session = Depends(get_db),
                user: User = Depends(require_role("admin", "operator"))):
    rows = db.query(ConfigVar).filter(ConfigVar.project == project).order_by(ConfigVar.key).all()
    return [_out(r) for r in rows]


@router.post("/projects/{project}/config", response_model=ConfigVarOut, status_code=201)
def upsert_config(project: str, body: ConfigVarCreate, db: Session = Depends(get_db),
                  user: User = Depends(require_role("admin"))):
    existing = (
        db.query(ConfigVar).filter(ConfigVar.project == project, ConfigVar.key == body.key).first()
    )
    if existing:
        existing.value_enc = encrypt_value(body.value)
        existing.updated_by_id = user.id
        existing.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(existing)
        var = existing
    else:
        var = ConfigVar(project=project, key=body.key, value_enc=encrypt_value(body.value),
                        updated_by_id=user.id)
        db.add(var)
        db.commit()
        db.refresh(var)
    db.add(AuditLog(actor_id=user.id, action="config var set", target=f"{project}:{body.key}",
                    detail="Value stored encrypted; never returned in full."))
    db.commit()
    return _out(var)


@router.delete("/projects/{project}/config/{var_id}", status_code=204)
def delete_config(project: str, var_id: int, db: Session = Depends(get_db),
                  user: User = Depends(require_role("admin"))):
    var = db.query(ConfigVar).filter(ConfigVar.id == var_id, ConfigVar.project == project).first()
    if not var:
        raise HTTPException(status_code=404, detail="Config var not found")
    db.delete(var)
    db.add(AuditLog(actor_id=user.id, action="config var deleted", target=f"{project}:{var.key}"))
    db.commit()
    return None
