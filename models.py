from pydantic import BaseModel
from typing import Optional

class ConfigUpdate(BaseModel):
    email_to: Optional[str] = None
    email_cc: Optional[str] = None
    fecha_minima: Optional[str] = None          # formato: "2026-05-10"
    intervalo_minutos: Optional[int] = None
    expo_push_token: Optional[str] = None
