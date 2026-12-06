from pydantic import BaseModel


class PingResponse(BaseModel):
    app: str
