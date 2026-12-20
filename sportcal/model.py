from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Event:
    uid: str
    start: datetime  # aware, UTC
    duration: timedelta
    title: str
    sport: str
    description: str = ""
    location: str = ""
