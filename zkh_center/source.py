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
