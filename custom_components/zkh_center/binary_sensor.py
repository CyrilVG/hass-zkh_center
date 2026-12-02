from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from homeassistant.exceptions import HomeAssistantError
from .source import fresh_source_value
from .entity import Entity
from .const import DOMAIN
class Allowed(Entity,BinarySensorEntity):
    @property
    def is_on(self): return self.coordinator.data['allowed']
    @property
    def extra_state_attributes(self): return {'period':self.coordinator.data['period']}
class Connection(Entity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    @property
    def available(self): return True
    @property
    def is_on(self): return self.coordinator.last_update_success

class SourceFresh(Entity, BinarySensorEntity):
    @property
    def is_on(self):
        try:
            fresh_source_value(self.coordinator, self.mid)
            return True
        except HomeAssistantError:
            return False

async def async_setup_entry(hass,entry,async_add_entities):
    c = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([Allowed(c,'allowed','Передача доступна'), Connection(c,'connection','Связь с сервером')] + [SourceFresh(c,'source_fresh','Источник актуален',mid) for mid in c.data['meters'] if entry.options.get('source_'+mid)])
