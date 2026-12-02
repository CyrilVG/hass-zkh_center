"""Monthly submission with persistent at-most-once attempt tracking."""
from datetime import datetime, timedelta
import asyncio
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from .source import fresh_source_value
from .schedule_math import MOSCOW, due

class Schedule:
    def __init__(self, coord):
        self.coord = coord
        self.store = Store(coord.hass, 1, "zkh_center.schedule." + coord.entry.entry_id)
        self.records = {}
        self.lock = asyncio.Lock()
        self.blocked = {}
        self.closed = False
        self.unsubscribe = None

    async def start(self):
        self.records = await self.store.async_load() or {}
        self.unsubscribe = async_track_time_interval(self.coord.hass, self.tick, timedelta(minutes=1))

    async def stop(self):
        self.closed = True
        if self.unsubscribe:
            self.unsubscribe()
        async with self.lock:
            pass

    async def save(self, mid, status, month, now):
        record = dict(self.records.get(mid, {}))
        record.update(status=status, month=month, time=now.isoformat())
        if status == "success":
            record["last_success"] = now.isoformat()
        updated = dict(self.records)
        updated[mid] = record
        await self.store.async_save(updated)
        self.records = updated
        self.coord.async_update_listeners()

    def notify(self, mid, message):
        if self.coord.entry.options.get("notify_" + mid, True):
            persistent_notification.async_create(
                self.coord.hass, message, title="ЖКХ-Центр",
                notification_id="zkh_center_" + self.coord.entry.entry_id + "_" + mid)

    def block(self, mid, reason):
        if self.blocked.get(mid) != reason:
            self.blocked[mid] = reason
            self.notify(mid, reason + ". Автоотправка пока не выполнена.")

    async def tick(self, _now):
        if self.closed or self.lock.locked():
            return
        async with self.lock:
            if self.closed:
                return
            now = datetime.now(MOSCOW)
            month = now.strftime("%Y-%m")
            c = self.coord
            for mid in list(c.data["meters"]):
                opts = c.entry.options
                if not opts.get("auto_" + mid) or not due(now, opts.get("day_" + mid, 15), opts.get("time_" + mid, "11:00:00")):
                    continue
                if self.records.get(mid, {}).get("month") == month:
                    continue
                try:
                    value = fresh_source_value(c, mid)
                except HomeAssistantError as err:
                    self.block(mid, str(err))
                    continue
                # At most one scheduled preflight per hour per account,
                # regardless of whether the server responds successfully.
                last = getattr(self, "_last_check", None)
                if last is None or (now - last).total_seconds() >= 3600:
                    self._last_check = now
                    await c.async_request_refresh()
                if not c.last_update_success or not c.data["allowed"]:
                    self.block(mid, "Сервер недоступен или приём показаний закрыт")
                    continue
                previous = c.data["meters"].get(mid, {}).get("reading")
                if previous is None:
                    self.block(mid, "Нет предыдущих принятых показаний")
                    continue
                if self.closed:
                    return
                if value < previous:
                    self.block(mid, "Показания источника меньше принятых")
                    continue
                if value == previous:
                    await self.save(mid, "skipped", month, now)
                    continue
                self.blocked.pop(mid, None)
                # Revalidate freshness immediately before reserving attempt.
                try:
                    value = fresh_source_value(c, mid)
                except HomeAssistantError as err:
                    self.block(mid, str(err))
                    continue
                if value <= previous:
                    self.block(mid, "Показания источника изменились")
                    continue
                await self.save(mid, "pending", month, now)
                try:
                    await c.send(mid, value)
                except HomeAssistantError:
                    await self.save(mid, "unconfirmed", month, datetime.now(MOSCOW))
                    self.notify(mid, "Отправка не подтверждена. Проверьте личный кабинет перед повторной передачей.")
                else:
                    await self.save(mid, "success", month, datetime.now(MOSCOW))
            c.async_update_listeners()
