from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from homeassistant.exceptions import HomeAssistantError


def source_value(coord, mid):
    entity_id = coord.entry.options.get('source_' + mid)
    if not entity_id:
        raise HomeAssistantError('Выберите источник показаний в настройках интеграции')
    state = coord.hass.states.get(entity_id)
    if state is None:
        raise HomeAssistantError('Сенсор источника отсутствует')
    try:
        value = Decimal(state.state)
        if not value.is_finite() or value < 0 or value > Decimal('999999999'):
            raise InvalidOperation
        return value.quantize(Decimal('0.001'), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise HomeAssistantError('Источник не содержит допустимого числового показания') from None

def fresh_source_value(coord, mid):
    """Check time of last HA state report, not last value change."""
    from homeassistant.util import dt as dt_util
    value = source_value(coord, mid)
    state = coord.hass.states.get(coord.entry.options['source_' + mid])
    reported = getattr(state, 'last_reported', state.last_updated)
    age = (dt_util.utcnow() - reported).total_seconds()
    if age < -60 or age > 86400 * coord.entry.options.get('source_age_days_' + mid, 7):
        raise HomeAssistantError('Данные источника устарели')
    return value
