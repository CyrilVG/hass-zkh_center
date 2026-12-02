import asyncio
from datetime import timedelta
from homeassistant.util import dt as dt_util
from decimal import Decimal
import aiohttp
import voluptuous as vol
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant.exceptions import HomeAssistantError, ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.helpers import config_validation as cv
from .api import Client, AuthError, ParseError, SubmissionError
from .const import DOMAIN, PLATFORMS
from .source import source_value
from .schedule import Schedule
import logging
_LOGGER = logging.getLogger(__name__)

class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, session):
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(minutes=entry.options.get('update_minutes', 60)))
        self.entry = entry
        self.session = session
        self.client = Client(session, entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
        self.lock = asyncio.Lock()
        self.pending = {}
        self.last_successful_poll = None
    async def _async_update_data(self):
        async with self.lock:
            try:
                result = await self.client.read()
                self.last_successful_poll = dt_util.utcnow()
                return result
            except AuthError as e: raise ConfigEntryAuthFailed('Login failed') from e
            except (ParseError, aiohttp.ClientError, TimeoutError) as e: raise UpdateFailed(type(e).__name__) from e
    async def send(self, meter_id, value):
        async with self.lock:
            try: result = await self.client.submit(meter_id, Decimal(str(value)))
            except (SubmissionError, ParseError, AuthError, aiohttp.ClientError, TimeoutError, ArithmeticError) as e:
                raise HomeAssistantError(str(e) if isinstance(e, SubmissionError) else 'Request failed; check account before retrying') from e
            self.last_successful_poll = dt_util.utcnow()
            self.async_set_updated_data(result)

async def async_setup_entry(hass, entry):
    session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
    coord = Coordinator(hass, entry, session)
    try: await coord.async_config_entry_first_refresh()
    except BaseException:
        await session.close()
        raise
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coord
    coord.schedule = Schedule(coord)
    await coord.schedule.start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload_entry))
    if not hass.services.has_service(DOMAIN, 'submit_reading'):
        async def submit(call):
            matches = [c for c in hass.data[DOMAIN].values() if c.entry.data[CONF_USERNAME] == call.data['account']]
            if len(matches) != 1: raise HomeAssistantError('Account not found')
            if not call.data['confirm']: raise HomeAssistantError('Explicit confirmation required')
            await matches[0].send(call.data['meter_id'], call.data['reading'])
        hass.services.async_register(DOMAIN, 'submit_reading', submit, schema=vol.Schema({vol.Required('account'):cv.string, vol.Required('meter_id'):cv.string, vol.Required('reading'):vol.Coerce(float), vol.Required('confirm'):cv.boolean}))
    if not hass.services.has_service(DOMAIN, 'submit_source'):
        async def submit_source(call):
            matches = [c for c in hass.data[DOMAIN].values() if c.entry.data[CONF_USERNAME] == call.data['account']]
            if len(matches) != 1: raise HomeAssistantError('Account not found')
            if not call.data['confirm']: raise HomeAssistantError('Explicit confirmation required')
            c = matches[0]
            mid = call.data['meter_id']
            await c.send(mid, source_value(c, mid))
        hass.services.async_register(DOMAIN, 'submit_source', submit_source, schema=vol.Schema({vol.Required('account'):cv.string, vol.Required('meter_id'):cv.string, vol.Required('confirm'):cv.boolean}))
    return True

async def _reload_entry(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)

async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS): return False
    coord = hass.data[DOMAIN].pop(entry.entry_id)
    await coord.schedule.stop()
    await coord.session.close()
    if not hass.data[DOMAIN]:
        hass.services.async_remove(DOMAIN, 'submit_reading')
        hass.services.async_remove(DOMAIN, 'submit_source')
    return True
