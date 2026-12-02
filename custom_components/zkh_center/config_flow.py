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


from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig, TimeSelector, BooleanSelector, NumberSelector, NumberSelectorConfig, NumberSelectorMode, SelectSelector, SelectSelectorConfig, SelectSelectorMode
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
    async def async_step_select_meter(self, user_input=None):
        if user_input is not None and user_input['meter'] in self._meters:
            self._mid = user_input['meter']
            return await self.async_step_init()
        choices = [
            {'value': mid, 'label': f"{meter['kind']} — № {meter['serial']}"}
            for mid, meter in self._meters.items()
        ]
        return self.async_show_form(
            step_id='select_meter',
            data_schema=vol.Schema({
                vol.Required('meter'): SelectSelector(SelectSelectorConfig(
                    options=choices, mode=SelectSelectorMode.DROPDOWN))
            }),
        )

    async def async_step_init(self, user_input=None):
        coord = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        if not coord or not coord.data or not coord.data.get('meters'):
            return self.async_abort(reason='not_ready')
        self._meters = coord.data['meters']
        if not hasattr(self, '_mid'):
            if len(self._meters) == 1:
                self._mid = next(iter(self._meters))
            else:
                return await self.async_step_select_meter()
        if self._mid not in self._meters:
            return self.async_abort(reason='not_ready')
        mid = self._mid
        meter = self._meters[mid]
        opts = dict(self.config_entry.options)
        errors = {}
        if user_input is not None:
            user_input = dict(user_input)
            user_input['source_age_days'] = user_input.pop('Допустимый возраст показаний, дни')
            user_input['poll_days'] = user_input.pop('Интервал обновления кабинета, дни')
            if user_input['auto'] and not user_input.get('source'):
                errors['source'] = 'source_required'
            else:
                for key in ('source', 'auto', 'day', 'time', 'notify', 'source_age_days'):
                    storage_key = key + '_' + mid
                    if key == 'source' and not user_input.get(key):
                        opts.pop(storage_key, None)
                    else:
                        opts[storage_key] = int(user_input[key]) if key in ('day', 'source_age_days') else user_input[key]
                opts['poll_days'] = int(user_input['poll_days'])
                opts.pop('update_minutes', None)
                opts.pop('max_age_' + mid, None)
                return self.async_create_entry(title='', data=opts)
        source_key = 'source_' + mid
        suggested = opts.get(source_key)
        if source_key not in opts:
            suggested = suggest_source(self.hass, meter)
        fields = {
            vol.Optional('source', description={'suggested_value': suggested} if suggested else {}):
                EntitySelector(EntitySelectorConfig(domain='sensor', exclude_entities=[
                    e.entity_id for e in er.async_get(self.hass).entities.values() if e.platform == DOMAIN])),
            vol.Required('auto', default=opts.get('auto_' + mid, False)): BooleanSelector(),
            vol.Required('day', default=opts.get('day_' + mid, 15)):
                NumberSelector(NumberSelectorConfig(min=15, max=25, step=1, mode=NumberSelectorMode.BOX)),
            vol.Required('time', default=opts.get('time_' + mid, '11:00:00')): TimeSelector(),
            vol.Required('notify', default=opts.get('notify_' + mid, True)): BooleanSelector(),
            vol.Required('Допустимый возраст показаний, дни', default=opts.get('source_age_days_' + mid, 7)): NumberSelector(NumberSelectorConfig(min=1, max=10, step=1, mode=NumberSelectorMode.BOX)),
            vol.Required('Интервал обновления кабинета, дни', default=opts.get('poll_days', 7)): NumberSelector(NumberSelectorConfig(min=1, max=30, step=1, mode=NumberSelectorMode.BOX)),
        }
        suggested_values = dict(user_input or {})
        if 'source_age_days' in suggested_values:
            suggested_values['Допустимый возраст показаний, дни'] = suggested_values.pop('source_age_days')
            suggested_values['Интервал обновления кабинета, дни'] = suggested_values.pop('poll_days')
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), suggested_values)
        return self.async_show_form(
            step_id='init', data_schema=schema, errors=errors,
            description_placeholders={'serial': meter['serial'], 'kind': meter['kind']},
        )
