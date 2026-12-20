from pydantic import BaseModel, ConfigDict, Field


class TextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=6000)
    biz_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._-]{1,64}$")
