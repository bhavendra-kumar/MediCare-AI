from __future__ import annotations

import asyncio
import heapq
import json
import re
import threading
import time
import uuid
from datetime import date as dt_date
from datetime import datetime, time as dt_time, timedelta, timezone
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.config.settings import get_instance_id
from app.database.db import (
    appointments_collection,
    doctors_collection,
    slot_events_collection,
    slot_holds_collection,
)
from app.utils.exceptions import ConflictError, NotFoundError, ValidationError
from app.utils.logging_config import get_logger
from app.utils.redis_client import get_redis_client, mark_redis_failure

logger = get_logger("services.appointments")

HOLD_TTL_SECONDS = 120

DEFAULT_DAILY_SLOTS: list[str] = [
    "09:00",
    "09:30",
    "10:00",
    "10:30",
    "11:00",
    "11:30",
    "12:00",
    "14:00",
    "14:30",
    "15:00",
    "15:30",
    "16:00",
    "17:00",
    "18:00",
    "19:00",
    "20:00",
]

_TIME_24_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
_TIME_12_RE = re.compile(r"^(1[0-2]|0?[1-9]):([0-5]\d)\s*(AM|PM)$", re.IGNORECASE)


def normalize_slot_time(raw_time: str) -> str:
    """Normalize 12h ('10:00 AM', '2:00 PM') or 24h ('14:00') slot string to HH:MM."""
    cleaned = (raw_time or "").strip()
    m24 = _TIME_24_RE.match(cleaned)
    if m24:
        return f"{int(m24.group(1)):02d}:{m24.group(2)}"

    m12 = _TIME_12_RE.match(cleaned)
    if m12:
        hour = int(m12.group(1))
        minute = m12.group(2)
        meridiem = m12.group(3).upper()
        if meridiem == "AM":
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12
        return f"{hour:02d}:{minute}"

    raise ValidationError("Invalid appointment time format. Expected HH:MM or HH:MM AM/PM.")


def format_display_time(canonical_hhmm: str) -> str:
    """Convert canonical 24h HH:MM into 12-hour display string like '2:00 PM'."""
    hh, mm = map(int, canonical_hhmm.split(":"))
    suffix = "AM" if hh < 12 else "PM"
    hour12 = hh % 12 or 12
    return f"{hour12}:{mm:02d} {suffix}"


def _local_now(tz_offset: int | None = None) -> datetime:
    """Return current naive local datetime according to client tz_offset (UTC - local, in minutes)."""
    if tz_offset is None:
        return datetime.now()
    clamped = max(-840, min(840, int(tz_offset)))
    return (datetime.now(timezone.utc) - timedelta(minutes=clamped)).replace(tzinfo=None)


def _format_day_prefix(target_date: dt_date, today_date: dt_date) -> str:
    if target_date == today_date:
        return "Today"
    if target_date == today_date + timedelta(days=1):
        return "Tomorrow"
    return target_date.strftime("%b %d")


class AppointmentRealtimeHub:
    """
    Cross-instance coordinator for short-lived slot holds and live SSE broadcasts.
    - Persists holds in MongoDB (slot_holds_collection) with unique (doctor, date, slot_time)
      so concurrent holds across different FastAPI instances cannot collide.
    - Mirrors events via Redis pub/sub when available, else MongoDB slot_events_collection,
      with in-memory fast path for single-process unit tests.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._holds: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._holds_by_doctor_date: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
        self._holds_by_user: dict[str, set[tuple[str, str, str]]] = {}
        self._expiry_heap: list[tuple[float, tuple[str, str, str], str]] = []
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]] = set()
        self._redis_stop = threading.Event()
        self._redis_thread: threading.Thread | None = None
        self._redis_active = False

    def clear_holds(self) -> None:
        with self._lock:
            self._holds.clear()
            self._holds_by_doctor_date.clear()
            self._holds_by_user.clear()
            self._expiry_heap.clear()
        try:
            slot_holds_collection.delete_many({})
        except Exception:
            pass

    def _is_real_mongo_collection(self, col: Any) -> bool:
        return hasattr(col, "create_index")

    def _sync_shared_holds_for(self, doctor: str, date_str: str) -> dict[str, dict[str, Any]] | None:
        if not self._is_real_mongo_collection(slot_holds_collection):
            return None
        try:
            now_dt = datetime.now(timezone.utc)
            docs = list(
                slot_holds_collection.find(
                    {
                        "doctor": doctor,
                        "date": date_str,
                        "expires_at": {"$gt": now_dt},
                    },
                    {"_id": 0},
                )
            )
            result: dict[str, dict[str, Any]] = {}
            for doc in docs:
                slot_time = str(doc.get("slot_time") or doc.get("time") or "")
                if not slot_time:
                    continue
                exp = doc.get("expires_at")
                exp_ts = exp.timestamp() if isinstance(exp, datetime) else float(doc.get("expires_at_ts", 0.0))
                result[slot_time] = {
                    "hold_id": doc.get("hold_id", ""),
                    "user_id": doc.get("user_id", ""),
                    "doctor": doctor,
                    "date": date_str,
                    "time": slot_time,
                    "expires_at": exp_ts,
                    "expires_at_iso": doc.get("expires_at_iso") or (
                        exp.isoformat() if isinstance(exp, datetime) else ""
                    ),
                }
            return result
        except Exception as exc:
            logger.debug("Shared slot_holds lookup failed (%s); falling back to local.", type(exc).__name__)
            return None

    def _index_hold_locked(self, key: tuple[str, str, str], hold_doc: dict[str, Any]) -> None:
        prev = self._holds.get(key)
        if prev is not None and prev["user_id"] != hold_doc["user_id"]:
            old_user_keys = self._holds_by_user.get(prev["user_id"])
            if old_user_keys is not None:
                old_user_keys.discard(key)
                if not old_user_keys:
                    self._holds_by_user.pop(prev["user_id"], None)

        self._holds[key] = hold_doc
        dd_key = (key[0], key[1])
        dd_bucket = self._holds_by_doctor_date.get(dd_key)
        if dd_bucket is None:
            dd_bucket = {}
            self._holds_by_doctor_date[dd_key] = dd_bucket
        dd_bucket[key[2]] = hold_doc

        user_id = hold_doc["user_id"]
        user_keys = self._holds_by_user.get(user_id)
        if user_keys is None:
            user_keys = set()
            self._holds_by_user[user_id] = user_keys
        user_keys.add(key)

        heapq.heappush(self._expiry_heap, (hold_doc["expires_at"], key, hold_doc["hold_id"]))

    def _remove_hold_locked(self, key: tuple[str, str, str]) -> dict[str, Any] | None:
        hold = self._holds.pop(key, None)
        if hold is None:
            return None

        dd_key = (key[0], key[1])
        dd_bucket = self._holds_by_doctor_date.get(dd_key)
        if dd_bucket is not None:
            dd_bucket.pop(key[2], None)
            if not dd_bucket:
                self._holds_by_doctor_date.pop(dd_key, None)

        user_id = hold["user_id"]
        user_keys = self._holds_by_user.get(user_id)
        if user_keys is not None:
            user_keys.discard(key)
            if not user_keys:
                self._holds_by_user.pop(user_id, None)
        return hold

    def _prune_expired_locked(self, now_ts: float) -> list[tuple[str, str, str]]:
        # Handle direct test mutations if someone inserts into _holds without indexing
        if not self._expiry_heap and self._holds:
            expired = [key for key, item in self._holds.items() if item["expires_at"] <= now_ts]
            for key in expired:
                self._remove_hold_locked(key)
            return expired

        expired_keys: list[tuple[str, str, str]] = []
        while self._expiry_heap and self._expiry_heap[0][0] <= now_ts:
            exp_ts, key, hold_id = heapq.heappop(self._expiry_heap)
            current = self._holds.get(key)
            # Skip stale heap entries from overwritten or already-released holds
            if current is None or current["hold_id"] != hold_id or current["expires_at"] != exp_ts:
                continue
            self._remove_hold_locked(key)
            expired_keys.append(key)
        return expired_keys

    def active_holds_for(self, doctor: str, date_str: str) -> dict[str, dict[str, Any]]:
        shared = self._sync_shared_holds_for(doctor, date_str)
        if shared is not None:
            return shared
        now_ts = time.time()
        with self._lock:
            self._prune_expired_locked(now_ts)
            bucket = self._holds_by_doctor_date.get((doctor, date_str))
            if not bucket:
                return {}
            return {slot_time: dict(hold) for slot_time, hold in bucket.items()}

    def get_hold(self, doctor: str, date_str: str, canonical_time: str) -> dict[str, Any] | None:
        if self._is_real_mongo_collection(slot_holds_collection):
            try:
                now_dt = datetime.now(timezone.utc)
                doc = slot_holds_collection.find_one(
                    {
                        "doctor": doctor,
                        "date": date_str,
                        "slot_time": canonical_time,
                        "expires_at": {"$gt": now_dt},
                    },
                    {"_id": 0},
                )
                if doc:
                    exp = doc.get("expires_at")
                    exp_ts = exp.timestamp() if isinstance(exp, datetime) else float(doc.get("expires_at_ts", 0.0))
                    return {
                        "hold_id": doc.get("hold_id", ""),
                        "user_id": doc.get("user_id", ""),
                        "doctor": doctor,
                        "date": date_str,
                        "time": canonical_time,
                        "expires_at": exp_ts,
                        "expires_at_iso": doc.get("expires_at_iso", ""),
                    }
                return None
            except Exception as exc:
                logger.debug("Shared get_hold failed (%s); falling back to local.", type(exc).__name__)
        now_ts = time.time()
        with self._lock:
            self._prune_expired_locked(now_ts)
            hold = self._holds.get((doctor, date_str, canonical_time))
            return dict(hold) if hold else None

    def acquire_hold(
        self,
        *,
        user_id: str,
        doctor: str,
        date_str: str,
        canonical_time: str,
        ttl_seconds: int = HOLD_TTL_SECONDS,
    ) -> dict[str, Any]:
        now_dt = datetime.now(timezone.utc)
        now_ts = now_dt.timestamp()
        expires_at = now_ts + ttl_seconds
        expires_dt = now_dt + timedelta(seconds=ttl_seconds)
        expires_iso = expires_dt.isoformat()
        hold_id = uuid.uuid4().hex[:12]
        released_events: list[dict[str, Any]] = []

        if self._is_real_mongo_collection(slot_holds_collection):
            try:
                # Prune expired hold on the exact target slot first
                slot_holds_collection.delete_many(
                    {
                        "doctor": doctor,
                        "date": date_str,
                        "slot_time": canonical_time,
                        "expires_at": {"$lte": now_dt},
                    }
                )
                existing_doc = slot_holds_collection.find_one(
                    {"doctor": doctor, "date": date_str, "slot_time": canonical_time},
                    {"_id": 0},
                )
                if existing_doc and existing_doc.get("user_id") != user_id:
                    raise ConflictError(
                        "This slot is currently being reserved by another patient. Please pick another time.",
                        error_code="SLOT_HELD",
                    )

                # Release previous holds by this user across all instances
                prev_holds = list(
                    slot_holds_collection.find({"user_id": user_id}, {"_id": 0, "doctor": 1, "date": 1, "slot_time": 1})
                )
                for ph in prev_holds:
                    if (ph.get("doctor"), ph.get("date"), ph.get("slot_time")) != (doctor, date_str, canonical_time):
                        slot_holds_collection.delete_one(
                            {
                                "user_id": user_id,
                                "doctor": ph.get("doctor"),
                                "date": ph.get("date"),
                                "slot_time": ph.get("slot_time"),
                            }
                        )
                        released_events.append(
                            {
                                "event": "slot_released",
                                "doctor": ph.get("doctor"),
                                "date": ph.get("date"),
                                "time": ph.get("slot_time"),
                            }
                        )

                hold_doc = {
                    "hold_id": hold_id,
                    "user_id": user_id,
                    "doctor": doctor,
                    "date": date_str,
                    "slot_time": canonical_time,
                    "time": canonical_time,
                    "expires_at": expires_dt,
                    "expires_at_ts": expires_at,
                    "expires_at_iso": expires_iso,
                    "instance_id": get_instance_id(),
                }
                if existing_doc and existing_doc.get("user_id") == user_id:
                    slot_holds_collection.update_one(
                        {"doctor": doctor, "date": date_str, "slot_time": canonical_time, "user_id": user_id},
                        {"$set": hold_doc},
                    )
                else:
                    try:
                        slot_holds_collection.insert_one(hold_doc)
                    except DuplicateKeyError as exc:
                        raise ConflictError(
                            "This slot is currently being reserved by another patient. Please pick another time.",
                            error_code="SLOT_HELD",
                        ) from exc

                ret = {
                    "hold_id": hold_id,
                    "user_id": user_id,
                    "doctor": doctor,
                    "date": date_str,
                    "time": canonical_time,
                    "expires_at": expires_at,
                    "expires_at_iso": expires_iso,
                }
                for rel in released_events:
                    self.publish(rel)
                self.publish(
                    {
                        "event": "slot_held",
                        "doctor": doctor,
                        "date": date_str,
                        "time": canonical_time,
                        "expires_at_iso": expires_iso,
                    }
                )
                return ret
            except ConflictError:
                raise
            except Exception as exc:
                logger.warning("Shared acquire_hold failed (%s); falling back to local.", type(exc).__name__)

        with self._lock:
            self._prune_expired_locked(now_ts)
            target_key = (doctor, date_str, canonical_time)
            existing = self._holds.get(target_key)
            if existing and existing["user_id"] != user_id:
                raise ConflictError(
                    "This slot is currently being reserved by another patient. Please pick another time.",
                    error_code="SLOT_HELD",
                )

            user_keys = self._holds_by_user.get(user_id)
            if user_keys:
                for key in list(user_keys):
                    if key != target_key:
                        self._remove_hold_locked(key)
                        released_events.append(
                            {
                                "event": "slot_released",
                                "doctor": key[0],
                                "date": key[1],
                                "time": key[2],
                            }
                        )

            hold_doc = {
                "hold_id": hold_id,
                "user_id": user_id,
                "doctor": doctor,
                "date": date_str,
                "time": canonical_time,
                "expires_at": expires_at,
                "expires_at_iso": expires_iso,
            }
            self._index_hold_locked(target_key, hold_doc)

        for rel in released_events:
            self.publish(rel)
        self.publish(
            {
                "event": "slot_held",
                "doctor": doctor,
                "date": date_str,
                "time": canonical_time,
                "expires_at_iso": hold_doc["expires_at_iso"],
            }
        )
        return dict(hold_doc)

    def release_user_holds(
        self,
        user_id: str,
        *,
        doctor: str | None = None,
        date_str: str | None = None,
        canonical_time: str | None = None,
        silent: bool = False,
    ) -> int:
        released_keys: list[tuple[str, str, str]] = []
        if self._is_real_mongo_collection(slot_holds_collection):
            try:
                query: dict[str, Any] = {"user_id": user_id}
                if doctor is not None:
                    query["doctor"] = doctor
                if date_str is not None:
                    query["date"] = date_str
                if canonical_time is not None:
                    query["slot_time"] = canonical_time
                existing = list(
                    slot_holds_collection.find(query, {"_id": 0, "doctor": 1, "date": 1, "slot_time": 1})
                )
                if existing:
                    slot_holds_collection.delete_many(query)
                    for doc in existing:
                        released_keys.append((doc["doctor"], doc["date"], doc["slot_time"]))
                if not silent:
                    for key in released_keys:
                        self.publish(
                            {
                                "event": "slot_released",
                                "doctor": key[0],
                                "date": key[1],
                                "time": key[2],
                            }
                        )
                return len(released_keys)
            except Exception as exc:
                logger.debug("Shared release_user_holds failed (%s); falling back to local.", type(exc).__name__)

        with self._lock:
            user_keys = self._holds_by_user.get(user_id)
            if user_keys:
                for key in list(user_keys):
                    if doctor is not None and key[0] != doctor:
                        continue
                    if date_str is not None and key[1] != date_str:
                        continue
                    if canonical_time is not None and key[2] != canonical_time:
                        continue
                    if self._remove_hold_locked(key) is not None:
                        released_keys.append(key)

        if not silent:
            for key in released_keys:
                self.publish(
                    {
                        "event": "slot_released",
                        "doctor": key[0],
                        "date": key[1],
                        "time": key[2],
                    }
                )
        return len(released_keys)

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        entry = (loop, queue)
        with self._lock:
            self._subscribers.add(entry)
        return entry

    def unsubscribe(self, entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]) -> None:
        with self._lock:
            self._subscribers.discard(entry)

    def publish_local(self, serialized: str) -> None:
        with self._lock:
            subscribers = list(self._subscribers)

        for loop, queue in subscribers:
            if loop.is_closed():
                self.unsubscribe((loop, queue))
                continue

            def _enqueue(q: asyncio.Queue[str] = queue, msg: str = serialized) -> None:
                try:
                    q.put_nowait(msg)
                except asyncio.QueueFull:
                    try:
                        q.get_nowait()
                        q.put_nowait(msg)
                    except Exception:
                        pass

            try:
                loop.call_soon_threadsafe(_enqueue)
            except RuntimeError:
                self.unsubscribe((loop, queue))

    def _handle_remote_redis_message(self, raw_data: Any) -> None:
        if not raw_data:
            return
        serialized = raw_data if isinstance(raw_data, str) else str(raw_data)
        try:
            parsed = json.loads(serialized)
            if isinstance(parsed, dict) and parsed.get("origin_instance") == get_instance_id():
                return
        except (ValueError, TypeError):
            pass
        self.publish_local(serialized)

    def start_redis_listener(self) -> None:
        """Start background Redis pub/sub listener so cross-instance SSE events fan out."""
        with self._lock:
            if self._redis_thread is not None and self._redis_thread.is_alive():
                return
            self._redis_stop.clear()
            t = threading.Thread(
                target=self._redis_listener_loop,
                daemon=True,
                name="appointments-redis-pubsub",
            )
            self._redis_thread = t
            t.start()

    def stop_redis_listener(self) -> None:
        self._redis_stop.set()
        self._redis_active = False
        with self._lock:
            thread = self._redis_thread
            self._redis_thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    def _redis_listener_loop(self) -> None:
        channel = "medicare:appointments:events"
        while not self._redis_stop.is_set():
            client = get_redis_client()
            if client is None:
                self._redis_active = False
                self._redis_stop.wait(5.0)
                continue
            pubsub = None
            try:
                pubsub = client.pubsub(ignore_subscribe_messages=True)
                pubsub.subscribe(channel)
                self._redis_active = True
                logger.info("Subscribed to Redis channel %s for cross-instance SSE.", channel)
                while not self._redis_stop.is_set():
                    msg = pubsub.get_message(timeout=1.0)
                    if msg and msg.get("type") == "message":
                        self._handle_remote_redis_message(msg.get("data"))
            except Exception as exc:
                self._redis_active = False
                mark_redis_failure(exc)
                self._redis_stop.wait(5.0)
            finally:
                self._redis_active = False
                if pubsub is not None:
                    try:
                        pubsub.close()
                    except Exception:
                        pass

    def publish(self, payload: dict[str, Any]) -> None:
        now_dt = datetime.now(timezone.utc)
        enriched = {
            **payload,
            "server_time": now_dt.isoformat(),
            "origin_instance": get_instance_id(),
        }
        serialized = json.dumps(enriched)
        self.publish_local(serialized)

        # Cross-instance event fan-out via Redis pub/sub when available AND subscribed
        client = get_redis_client()
        if client is not None and self._redis_active:
            try:
                client.publish("medicare:appointments:events", serialized)
                return
            except Exception as exc:
                mark_redis_failure(exc)

        # Shared MongoDB event log fallback (auto-expires after 5 minutes)
        if self._is_real_mongo_collection(slot_events_collection):
            try:
                slot_events_collection.insert_one(
                    {
                        "seq_ts": now_dt.timestamp(),
                        "origin_instance": get_instance_id(),
                        "payload": serialized,
                        "expires_at": now_dt + timedelta(minutes=5),
                    }
                )
            except Exception:
                pass


realtime_hub = AppointmentRealtimeHub()


def _doctor_slot_schedule(doc: dict[str, Any]) -> list[str]:
    raw_slots = doc.get("slots")
    if isinstance(raw_slots, list) and raw_slots:
        seen: set[str] = set()
        for s in raw_slots:
            try:
                seen.add(normalize_slot_time(str(s)))
            except ValidationError:
                continue
        if seen:
            return sorted(seen)
    return list(DEFAULT_DAILY_SLOTS)


def _booked_slot_times(doctor_name: str, date_str: str) -> set[str]:
    docs = list(
        appointments_collection.find(
            {"doctor": doctor_name, "date": date_str, "status": {"$ne": "cancelled"}},
            {"_id": 0, "slot_time": 1, "time": 1, "status": 1},
        )
    )
    booked: set[str] = set()
    for doc in docs:
        if str(doc.get("status", "scheduled")).lower() == "cancelled":
            continue
        raw_time = str(doc.get("slot_time") or doc.get("time") or "").strip()
        if not raw_time:
            continue
        try:
            booked.add(normalize_slot_time(raw_time))
        except ValidationError:
            booked.add(raw_time)
    return booked


def _batch_booked_slot_times(
    doctor_names: list[str],
    date_window: list[str],
) -> dict[tuple[str, str], set[str]]:
    """Load booked slots across all doctors and dates in a single projected query."""
    if not doctor_names or not date_window:
        return {}
    docs = appointments_collection.find(
        {
            "doctor": {"$in": doctor_names},
            "date": {"$in": date_window},
            "status": {"$ne": "cancelled"},
        },
        {"_id": 0, "doctor": 1, "date": 1, "slot_time": 1, "time": 1, "status": 1},
    )
    booked_map: dict[tuple[str, str], set[str]] = {}
    for doc in docs:
        if str(doc.get("status", "scheduled")).lower() == "cancelled":
            continue
        raw_time = str(doc.get("slot_time") or doc.get("time") or "").strip()
        if not raw_time:
            continue
        d_name = str(doc.get("doctor") or "")
        d_date = str(doc.get("date") or "")[:10]
        if not d_name or not d_date:
            continue
        bucket = booked_map.get((d_name, d_date))
        if bucket is None:
            bucket = set()
            booked_map[(d_name, d_date)] = bucket
        try:
            bucket.add(normalize_slot_time(raw_time))
        except ValidationError:
            bucket.add(raw_time)
    return booked_map


def _is_slot_in_past(date_obj: dt_date, canonical_time: str, now_local: datetime) -> bool:
    hh, mm = map(int, canonical_time.split(":"))
    slot_dt = datetime.combine(date_obj, dt_time(hh, mm))
    return slot_dt <= now_local


def get_doctor_slots(
    doctor_name: str,
    date_str: str,
    *,
    tz_offset: int | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    """Return real-time slot availability for a doctor on a given YYYY-MM-DD date."""
    clean_date = date_str.strip()[:10]
    try:
        date_obj = dt_date.fromisoformat(clean_date)
    except ValueError as exc:
        raise ValidationError("Invalid date format. Expected YYYY-MM-DD.") from exc

    doctor_doc = doctors_collection.find_one({"name": doctor_name}, {"_id": 0})
    schedule = _doctor_slot_schedule(doctor_doc or {})
    booked = _booked_slot_times(doctor_name, clean_date)
    holds = realtime_hub.active_holds_for(doctor_name, clean_date)
    now_local = _local_now(tz_offset)

    slots_payload: list[dict[str, Any]] = []
    for slot_time in schedule:
        is_past = _is_slot_in_past(date_obj, slot_time, now_local)
        hold = holds.get(slot_time)
        held_by_me = bool(hold and user_id and hold.get("user_id") == user_id)

        if is_past:
            status = "past"
        elif slot_time in booked:
            status = "booked"
        elif hold:
            status = "held"
        else:
            status = "available"

        slots_payload.append(
            {
                "time": slot_time,
                "display_time": format_display_time(slot_time),
                "status": status,
                "held_by_me": held_by_me,
                "hold_expires_at": hold.get("expires_at_iso") if hold else None,
            }
        )

    return {
        "doctor": doctor_name,
        "date": clean_date,
        "server_time": datetime.now(timezone.utc).isoformat(),
        "slots": slots_payload,
    }


def _compute_doctor_live_summary(
    doc: dict[str, Any],
    *,
    tz_offset: int | None = None,
    user_id: str | None = None,
    now_local: datetime | None = None,
    booked_map: dict[tuple[str, str], set[str]] | None = None,
) -> dict[str, Any]:
    if now_local is None:
        now_local = _local_now(tz_offset)
    today_date = now_local.date()
    schedule = _doctor_slot_schedule(doc)
    doctor_name = doc.get("name", "")

    next_slot: dict[str, str] | None = None
    available_today = 0

    for offset in range(7):
        check_date = today_date + timedelta(days=offset)
        date_str = check_date.isoformat()
        if booked_map is not None:
            booked = booked_map.get((doctor_name, date_str), set())
        else:
            booked = _booked_slot_times(doctor_name, date_str)
        holds = realtime_hub.active_holds_for(doctor_name, date_str)

        for slot_time in schedule:
            if _is_slot_in_past(check_date, slot_time, now_local):
                continue
            if slot_time in booked:
                continue
            hold = holds.get(slot_time)
            if hold and hold.get("user_id") != user_id:
                continue

            if offset == 0:
                available_today += 1

            if next_slot is None:
                display_time = format_display_time(slot_time)
                day_prefix = _format_day_prefix(check_date, today_date)
                next_slot = {
                    "date": date_str,
                    "time": slot_time,
                    "display_time": display_time,
                    "label": f"{day_prefix}, {display_time}",
                }

        # Once we counted all remaining slots for today and found at least one slot, stop scanning future days
        if offset == 0 and next_slot is not None:
            break
        if next_slot is not None:
            break

    if next_slot is None:
        availability_status = "Fully Booked"
        available_label = "No upcoming slots"
    elif next_slot["date"] == today_date.isoformat():
        hh, mm = map(int, next_slot["time"].split(":"))
        slot_dt = datetime.combine(today_date, dt_time(hh, mm))
        minutes_away = int((slot_dt - now_local).total_seconds() // 60)
        availability_status = "Available Soon" if minutes_away <= 90 else "Available Today"
        available_label = next_slot["label"]
    else:
        availability_status = "Next Available Tomorrow"
        available_label = next_slot["label"]

    enriched = dict(doc)
    enriched["available"] = available_label
    enriched["next_available_slot"] = next_slot
    enriched["available_today"] = available_today
    enriched["availability_status"] = availability_status
    enriched["slots_schedule"] = schedule
    enriched["server_time"] = datetime.now(timezone.utc).isoformat()
    return enriched


def get_doctors(tz_offset: int | None = None, user_id: str | None = None) -> list[dict[str, Any]]:
    raw_doctors = list(doctors_collection.find({}, {"_id": 0}))
    if not raw_doctors:
        return []
    now_local = _local_now(tz_offset)
    today_date = now_local.date()
    doctor_names = [str(doc.get("name") or "") for doc in raw_doctors if doc.get("name")]
    date_window = [(today_date + timedelta(days=offset)).isoformat() for offset in range(7)]
    booked_map = _batch_booked_slot_times(doctor_names, date_window)
    return [
        _compute_doctor_live_summary(
            doc,
            tz_offset=tz_offset,
            user_id=user_id,
            now_local=now_local,
            booked_map=booked_map,
        )
        for doc in raw_doctors
    ]


def acquire_slot_hold(
    user_id: str,
    doctor_name: str,
    date_str: str,
    time_str: str,
    *,
    tz_offset: int | None = None,
) -> dict[str, Any]:
    clean_date = date_str.strip()[:10]
    try:
        date_obj = dt_date.fromisoformat(clean_date)
    except ValueError as exc:
        raise ValidationError("Invalid appointment date format. Expected YYYY-MM-DD.") from exc

    canonical_time = normalize_slot_time(time_str)
    now_local = _local_now(tz_offset)
    if _is_slot_in_past(date_obj, canonical_time, now_local):
        raise ValidationError("Cannot reserve a consultation slot in the past.")

    booked = _booked_slot_times(doctor_name, clean_date)
    if canonical_time in booked:
        raise ConflictError(
            "This consultation slot was just booked by another patient.",
            error_code="SLOT_ALREADY_BOOKED",
        )

    hold = realtime_hub.acquire_hold(
        user_id=user_id,
        doctor=doctor_name,
        date_str=clean_date,
        canonical_time=canonical_time,
    )
    hold["display_time"] = format_display_time(canonical_time)
    return hold


def release_slot_hold(
    user_id: str,
    doctor_name: str | None = None,
    date_str: str | None = None,
    time_str: str | None = None,
) -> int:
    canonical_time = normalize_slot_time(time_str) if time_str else None
    clean_date = date_str.strip()[:10] if date_str else None
    return realtime_hub.release_user_holds(
        user_id,
        doctor=doctor_name,
        date_str=clean_date,
        canonical_time=canonical_time,
    )


def book_appointment(
    data: dict[str, Any],
    *,
    tz_offset: int | None = None,
) -> dict[str, Any]:
    doc = dict(data)
    doctor_name = str(doc.get("doctor") or "").strip()
    clean_date = str(doc.get("date") or "").strip()[:10]
    raw_time = str(doc.get("time") or "").strip()
    user_id = str(doc.get("user_id") or "")

    try:
        date_obj = dt_date.fromisoformat(clean_date)
    except ValueError as exc:
        raise ValidationError("Invalid appointment date format. Expected YYYY-MM-DD.") from exc

    canonical_time = normalize_slot_time(raw_time)
    now_local = _local_now(tz_offset)
    if _is_slot_in_past(date_obj, canonical_time, now_local):
        raise ValidationError("Cannot book a consultation slot in the past.")

    booked = _booked_slot_times(doctor_name, clean_date)
    if canonical_time in booked:
        raise ConflictError(
            "This consultation slot is already booked. Please choose another available time.",
            error_code="SLOT_ALREADY_BOOKED",
        )

    hold = realtime_hub.get_hold(doctor_name, clean_date, canonical_time)
    if hold and hold.get("user_id") != user_id:
        raise ConflictError(
            "This slot is currently reserved by another patient. Please pick another time.",
            error_code="SLOT_HELD",
        )

    display_time = format_display_time(canonical_time)
    doc["doctor"] = doctor_name
    doc["date"] = clean_date
    doc["time"] = display_time
    doc["slot_time"] = canonical_time
    doc["status"] = doc.get("status") or "scheduled"
    doc["created_at"] = datetime.now(timezone.utc).isoformat()

    result = appointments_collection.insert_one(doc)
    doc["_id"] = result.inserted_id

    realtime_hub.release_user_holds(user_id, doctor=doctor_name, date_str=clean_date, silent=True)
    realtime_hub.publish(
        {
            "event": "appointment_booked",
            "doctor": doctor_name,
            "date": clean_date,
            "time": canonical_time,
            "display_time": display_time,
        }
    )
    return doc


def reschedule_appointment(
    user_id: str,
    appointment_id: str,
    new_date: str,
    new_time: str,
    *,
    tz_offset: int | None = None,
) -> dict[str, Any]:
    if not ObjectId.is_valid(appointment_id):
        raise NotFoundError("Appointment not found.")

    existing = appointments_collection.find_one(
        {"_id": ObjectId(appointment_id), "user_id": user_id}
    )
    if not existing:
        raise NotFoundError("Appointment not found.")

    clean_date = new_date.strip()[:10]
    try:
        date_obj = dt_date.fromisoformat(clean_date)
    except ValueError as exc:
        raise ValidationError("Invalid appointment date format. Expected YYYY-MM-DD.") from exc

    canonical_time = normalize_slot_time(new_time)
    now_local = _local_now(tz_offset)
    if _is_slot_in_past(date_obj, canonical_time, now_local):
        raise ValidationError("Cannot reschedule to a time in the past.")

    doctor_name = str(existing.get("doctor") or "").strip()
    old_date = str(existing.get("date") or "").strip()[:10]
    old_slot_raw = str(existing.get("slot_time") or existing.get("time") or "")
    try:
        old_canonical_time = normalize_slot_time(old_slot_raw) if old_slot_raw else ""
    except ValidationError:
        old_canonical_time = ""

    # Check conflicts excluding the appointment being rescheduled
    docs = list(
        appointments_collection.find(
            {"doctor": doctor_name, "date": clean_date, "status": {"$ne": "cancelled"}},
            {"_id": 1, "slot_time": 1, "time": 1, "status": 1},
        )
    )
    for doc in docs:
        if str(doc.get("_id")) == appointment_id:
            continue
        if str(doc.get("status", "scheduled")).lower() == "cancelled":
            continue
        raw_t = str(doc.get("slot_time") or doc.get("time") or "").strip()
        try:
            if normalize_slot_time(raw_t) == canonical_time:
                raise ConflictError(
                    "Selected time slot is already booked. Please choose another slot.",
                    error_code="SLOT_ALREADY_BOOKED",
                )
        except ValidationError:
            continue

    hold = realtime_hub.get_hold(doctor_name, clean_date, canonical_time)
    if hold and hold.get("user_id") != user_id:
        raise ConflictError(
            "This slot is currently reserved by another patient. Please pick another time.",
            error_code="SLOT_HELD",
        )

    display_time = format_display_time(canonical_time)
    updated_at = datetime.now(timezone.utc).isoformat()
    appointments_collection.update_one(
        {"_id": ObjectId(appointment_id), "user_id": user_id},
        {
            "$set": {
                "date": clean_date,
                "time": display_time,
                "slot_time": canonical_time,
                "updated_at": updated_at,
            }
        },
    )
    updated_doc = appointments_collection.find_one(
        {"_id": ObjectId(appointment_id), "user_id": user_id}
    )

    realtime_hub.release_user_holds(user_id, doctor=doctor_name, silent=True)
    realtime_hub.publish(
        {
            "event": "appointment_rescheduled",
            "doctor": doctor_name,
            "old_date": old_date,
            "old_time": old_canonical_time,
            "date": clean_date,
            "time": canonical_time,
            "display_time": display_time,
        }
    )
    return updated_doc or {
        **existing,
        "date": clean_date,
        "time": display_time,
        "slot_time": canonical_time,
        "updated_at": updated_at,
    }


def get_appointments(user_id: str) -> list[dict[str, Any]]:
    return list(
        appointments_collection.find({"user_id": user_id}).sort("created_at", -1)
    )


def delete_appointment(user_id: str, appointment_id: str) -> bool:
    if not ObjectId.is_valid(appointment_id):
        return False

    existing = appointments_collection.find_one(
        {"_id": ObjectId(appointment_id), "user_id": user_id}
    )
    result = appointments_collection.delete_one(
        {
            "_id": ObjectId(appointment_id),
            "user_id": user_id,
        }
    )
    if result.deleted_count > 0 and existing:
        slot_raw = str(existing.get("slot_time") or existing.get("time") or "")
        try:
            canonical_time = normalize_slot_time(slot_raw) if slot_raw else ""
        except ValidationError:
            canonical_time = slot_raw
        realtime_hub.publish(
            {
                "event": "appointment_cancelled",
                "doctor": str(existing.get("doctor") or ""),
                "date": str(existing.get("date") or ""),
                "time": canonical_time,
            }
        )
    return result.deleted_count > 0
