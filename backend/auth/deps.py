"""The one place that decides who may touch what. main.py adds `authorize` to every private router."""
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from lang import say
from auth.security import decode_token
from graph.queries import owns_node, user_exists

_bearer = HTTPBearer(auto_error=False)


async def current_user_id(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    payload = decode_token(credentials.credentials) if credentials else None
    if not payload:
        raise HTTPException(status_code=401, detail=say("Потрібна авторизація", "Sign in first"))
    return payload["sub"]


async def authorize(request: Request, uid: str = Depends(current_user_id)) -> None:
    """A path names either its user ({user_id}) or a record ({task_id}, {goal_id}...). Both must belong to the caller."""
    for name, value in request.path_params.items():
        if name == "user_id" and value != uid:
            raise HTTPException(status_code=403, detail=say("Немає доступу", "No access"))
    if not user_exists(uid):
        raise HTTPException(status_code=404, detail="User not found")
    for name, value in request.path_params.items():
        if name != "user_id" and name.endswith("_id") and not owns_node(uid, value):
            raise HTTPException(status_code=404, detail="Not found")
