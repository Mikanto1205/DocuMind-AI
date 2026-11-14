from pydantic import BaseModel

from app.features.users.schemas import UserOut


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
