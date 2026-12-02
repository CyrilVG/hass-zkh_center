"""Monthly submission, with persistent at-most-once attempt tracking."""
from datetime import datetime
from zoneinfo import ZoneInfo
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from datetime import timedelta
import asyncio
from .source import source_value

MOSCOW = ZoneInfo("Europe/Moscow")

def due(now, day, clock):
    return now.day == day and now.strftime("%H:%M") >= clock[:5]

class Schedule:
    def __init__(self, coord):
        self.coord = coord
        self.store = Store(coord.hass, 1, "zkh_center.schedule." + coord.entry.entry_id)
        self.records = {}
        self.lock = asyncio.Lock()

    async def start(self):
        self.records = await self.store.async_load() or {}
        self.coord.entry.async_on_unload(async_track_time_interval(
            self.coord.hass, self.tick, timedelta(minutes=1)))

    async def save(self, mid, status, month, now):
        self.records[mid] = {"status": status, "month": month, "time": now.isoformat()}
        await self.store.async_save(self.records)
        self.coord.async_update_listeners()

    async def tick(self, _now):
        async with self.lock:
            now = datetime.now(MOSCOW)
            month = now.strftime("%Y-%m")
            c = self.coord
            for mid in list(c.data["meters"]):
                opts = c.entry.options
                if not opts.get("auto_" + mid) or not due(now, opts.get("day_" + mid, 15), opts.get("time_" + mid, "11:00:00")):
                    continue
                if self.records.get(mid, {}).get("month") == month:
                    continue
                # Check source and live account before reserving an attempt.
                try:
                    value = source_value(c, mid)
                    await c.async_request_refresh()
                    if not c.last_update_success or not c.data["allowed"]:
                        continue
                    previous = c.data["meters"].get(mid, {}).get("reading")
                    if previous is None:
                        continue
                    if value <= previous:
                        await self.save(mid, "skipped", month, now)
                        continue
                except HomeAssistantError:
                    continue
                # Save before network write: a crash or ambiguous response must
                # never trigger a second automatic write this month.
                await self.save(mid, "pending", month, now)
                try:
                    await c.send(mid, value)
                except HomeAssistantError:
                    await self.save(mid, "unconfirmed", month, now)
                    if opts.get("notify_" + mid, True):
                        persistent_notification.async_create(
                            c.hass, "Отправка не подтверждена. Проверьте личный кабинет перед повторной передачей.",
                            title="ЖКХ-Центр", notification_id="zkh_center_" + c.entry.entry_id + "_" + mid)
                else:
                    await self.save(mid, "success", month, now)
