from typing import Annotated, Literal

from pydantic import (
    AnyHttpUrl,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)

Name = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^\S(?:.*\S)?$")]
Slug = Annotated[str, Field(max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
EventType = Annotated[
    str, Field(max_length=120, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
]
Status = Literal["ACTIVE", "INACTIVE"]
Role = Literal["OWNER", "ADMIN", "MEMBER", "VIEWER"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    email: EmailStr
    password: Annotated[str, Field(min_length=1, max_length=128)]


class Register(Login):
    full_name: Name
    password: Annotated[str, Field(min_length=12, max_length=128)]


class NamedInput(Input):
    name: Name
    slug: Slug


class ProjectInput(NamedInput):
    description: str = Field(default="", max_length=2000)


class NamedPatch(Input):
    name: Name = None
    slug: Slug = None
    status: Status = None


class ProjectPatch(NamedPatch):
    description: str = Field(default=None, max_length=2000)


class AddMember(Input):
    email: EmailStr
    role: Role


class ChangeRole(Input):
    role: Role


class KeyInput(Input):
    name: Name
    expires_at: AwareDatetime | None = None


class EndpointInput(Input):
    name: Name
    url: AnyHttpUrl
    description: str = Field(default="", max_length=2000)
    timeout_seconds: int = Field(default=10, ge=1, le=60)
    status: Status = "ACTIVE"

    @field_validator("url")
    @classmethod
    def validate_url(cls, url):
        if (
            url.username is not None
            or url.password is not None
            or url.fragment is not None
        ):
            raise ValueError("Endpoint URLs cannot contain userinfo or fragments")
        return url


class EndpointPatch(EndpointInput):
    name: Name = None
    url: AnyHttpUrl = None
    description: str = Field(default=None, max_length=2000)
    timeout_seconds: int = Field(default=None, ge=1, le=60)
    status: Status = None


class SubscriptionInput(Input):
    event_type: EventType
    is_active: bool = True


class SubscriptionPatch(Input):
    is_active: bool


class EventInput(Input):
    event_type: EventType
    source: Name
    external_event_id: str | None = Field(default=None, max_length=200)
    payload: dict


class Accepted(BaseModel):
    event_id: str
    status: Literal["accepted"] = "accepted"
    matched_endpoints: int
    created_deliveries: int
    delivery_processing_enabled: bool = False
