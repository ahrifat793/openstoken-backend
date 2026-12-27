from datetime import date, datetime, time, timedelta, timezone

# Bangladesh has no summer time, so a fixed offset is always right
BANGLADESH = timezone(timedelta(hours=6))


def today() -> date:
    """The date in Bangladesh. The server itself runs on UTC, which is 6 hours behind."""
    return datetime.now(BANGLADESH).date()


def start_of_today() -> datetime:
    return datetime.combine(today(), time(), BANGLADESH)


def has_bangla(text: str) -> bool:
    return any("\u0980" <= char <= "\u09ff" for char in text)
