import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from .const import DOMAIN
from .api import Client, AuthError, ParseError

class ZkhConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            user_input[CONF_USERNAME] = user_input[CONF_USERNAME].strip()
            await self.async_set_unique_id(user_input[CONF_USERNAME])
            self._abort_if_unique_id_configured()
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
                    await Client(session, user_input[CONF_USERNAME], user_input[CONF_PASSWORD]).read()
            except AuthError: errors['base'] = 'invalid_auth'
            except ParseError: errors['base'] = 'parse_error'
            except (aiohttp.ClientError, TimeoutError): errors['base'] = 'cannot_connect'
            else: return self.async_create_entry(title='ЖКХ-Центр '+user_input[CONF_USERNAME], data=user_input)
        return self.async_show_form(step_id='user', data_schema=vol.Schema({vol.Required(CONF_USERNAME):str,vol.Required(CONF_PASSWORD):TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}), errors=errors)

    @staticmethod
    def async_get_options_flow(config_entry):
        return ZkhOptionsFlow()


from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig, TimeSelector
from homeassistant.helpers import entity_registry as er
import re
from decimal import Decimal, InvalidOperation


def suggest_source(hass, meter):
    if not re.search(r'отоплен|тепл|heat', meter.get('kind', ''), re.I):
        return None
    registry = er.async_get(hass)
    candidates = []
    for state in hass.states.async_all('sensor'):
        item = registry.async_get(state.entity_id)
        if item and item.platform == DOMAIN:
            continue
        try:
            value = Decimal(state.state)
            if not value.is_finite() or value < 0:
                continue
        except InvalidOperation:
            continue
        name = state.entity_id + ' ' + state.name
        if re.search(r'температур|temperature|power|мощност|расход|flow', name, re.I):
            continue
        if re.search(r'тепло|teplo|теплосчет|heat_energy|thermal_energy|отоплен', name, re.I):
            candidates.append(state.entity_id)
    return candidates[0] if len(candidates) == 1 else None


class ZkhOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        coord = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        if not coord or not coord.data:
            return self.async_abort(reason='not_ready')
        if user_input is not None:
            return self.async_create_entry(title='', data=dict(user_input))
        fields = {}
        for mid, meter in coord.data['meters'].items():
            key = 'source_' + mid
            old = self.config_entry.options.get(key)
            suggested = old or (suggest_source(self.hass, meter) if key not in self.config_entry.options else None)
            marker = vol.Optional(key, description={'suggested_value': suggested} if suggested else {})
            fields[marker] = EntitySelector(EntitySelectorConfig(domain='sensor', exclude_entities=[e.entity_id for e in er.async_get(self.hass).entities.values() if e.platform == DOMAIN]))
            fields[vol.Required('auto_' + mid, default=self.config_entry.options.get('auto_' + mid, False))] = bool
            fields[vol.Required('day_' + mid, default=self.config_entry.options.get('day_' + mid, 15))] = vol.All(vol.Coerce(int), vol.Range(min=15, max=25))
            fields[vol.Required('time_' + mid, default=self.config_entry.options.get('time_' + mid, '11:00:00'))] = TimeSelector()
            fields[vol.Required('notify_' + mid, default=self.config_entry.options.get('notify_' + mid, True))] = bool
        # Dynamic field labels are supplied by placeholders in the step description.
        description = '\n'.join(f'{m["serial"]} ({m["kind"]}): source_{mid} — источник, auto_{mid} — автоотправка, day_{mid} — день, time_{mid} — время (МСК), notify_{mid} — уведомления' for mid,m in coord.data['meters'].items())
        return self.async_show_form(step_id='init', data_schema=vol.Schema(fields), description_placeholders={'meters': description})
