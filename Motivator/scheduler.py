# Motivator/scheduler.py
import time
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from Motivator.db import SessionLocal
from Motivator.models import User
from Motivator.send_quotes import send_users
from Motivator.db import engine
from Motivator.event_logger import log_event
from Motivator.utils.demo import demo_enabled, demo_phone
from dotenv import load_dotenv
load_dotenv()

CHECK_INTERVAL = 60  # seconds — check every minute

# -------------------------------------------------
# Logging setup
# -------------------------------------------------
log_handler = RotatingFileHandler("scheduler.log", maxBytes=1_000_000, backupCount=3)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[log_handler, logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# -------------------------------------------------
# Scheduling logic
# -------------------------------------------------
def is_user_due(now_utc: datetime, user: User) -> bool:
    if not user.local_time or not user.timezone:
        logger.debug(f"User {user.id} missing local_time or timezone")
        return False

    tz = ZoneInfo(user.timezone)
    local_now = now_utc.astimezone(tz)
    local_today = local_now.date()

    if user.last_sent == local_today:
        logger.debug(f"User {user.id} already sent today ({local_today})")
        return False

    send_hour, send_minute = map(int, user.local_time.split(":"))

    scheduled_local = local_now.replace(
        hour=send_hour,
        minute=send_minute,
        second=0,
        microsecond=0,
    )

    # logger.info(
    #     f"[DUE CHECK] user={user.id} "
    #     f"local_now={local_now} "
    #     f"scheduled_local={scheduled_local} "
    #     f"last_sent={user.last_sent}"
    # )

    # If worker was down, send late but only once per local day
    return local_now >= scheduled_local

def select_due_users(db, now_utc: datetime) -> list:
    """Opted-in users whose delivery time has arrived. Never includes the
    reviewer demo account (DEMO_PHONE) when demo mode is enabled."""
    query = db.query(User).filter(User.opted_in.is_(True))
    if demo_enabled():
        query = query.filter(User.phone != demo_phone())
    return [u for u in query.all() if is_user_due(now_utc, u)]


# -------------------------------------------------
# Scheduler loop
# -------------------------------------------------
def run_scheduler():
    logger.info("Motivator Scheduler started — checking every 60 seconds.")
    while True:
        try:
            db = SessionLocal()
            now_utc = datetime.now(timezone.utc)

            all_users = db.query(User).all()

            # for u in all_users:
            #     logger.info(
            #         f"[USER STATE] id={u.id} phone={u.phone} "
            #         f"opted_in={u.opted_in} "
            #         f"received_compliance={u.received_compliance}"
            #     )

            due_users = select_due_users(db, now_utc)

            if due_users:
                logger.info(
                    f"{len(due_users)} user(s) due — sending quotes"
                )
                send_users(db, due_users)
            else:
                logger.debug("No users due this minute")

        except Exception as e:
            logger.exception(f"Scheduler loop failed: {e}")

            log_db = SessionLocal()
            try:
                log_event(
                    log_db,
                    user_id=None,
                    event_type="scheduler_loop_failed",
                    source="scheduler",
                    error_message=str(e),
                )
                log_db.commit()
            finally:
                log_db.close()
        finally:
            db.close()

        time.sleep(CHECK_INTERVAL)

# -------------------------------------------------
# Entry point
# -------------------------------------------------
if __name__ == "__main__":
    run_scheduler()
