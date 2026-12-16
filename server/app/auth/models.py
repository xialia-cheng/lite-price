from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Password = Annotated[str, Field(min_length=8, max_length=256)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Email(Model):
    email: EmailStr


class Login(Email):
    password: str = Field(max_length=256)


class RegisterCode(Email):
    invite_code: str = Field(max_length=128)


class Register(RegisterCode):
    password: Password
    verification_code: str = Field(pattern=r"^[0-9]{6}$")


class Confirm(Email):
    code: str = Field(max_length=128)
    new_password: Password


class Delete(Model):
    password: str = Field(max_length=256)


class Change(Model):
    old_password: str = Field(max_length=256)
    new_password: Password


class Profile(Model):
    is_student: bool = False
    credentials: list[str] = Field(default=[], max_length=50)
    payment_methods: list[str] = Field(default=[], max_length=50)
    monthly_budget_cents: int | None = Field(None, ge=0, le=10**12)
    region: str = Field("", max_length=100)
    has_passport: bool = False


class Invite(Model):
    max_uses: int = Field(1, ge=1, le=100)


class Issued(Model):
    invite_code: str
    expires_at: int


class User(Email):
    id: str
    role: Literal["admin", "user"]
    created_at: int


class AdminUser(User):
    status: Literal["active", "disabled", "deleted"]
    last_login_at: int | None


class Users(Model):
    items: list[AdminUser]
    next_cursor: str | None


class Token(Model):
    token: str


class Session(Token):
    user: User


class Ok(Model):
    ok: Literal[True] = True


class Health(Model):
    version: str
    db: bool
    sources: dict[str, int]
    manual_version: str | None
