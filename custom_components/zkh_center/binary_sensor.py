from homeassistant.components.binary_sensor import BinarySensorEntity
from .entity import Entity
from .const import DOMAIN
class Allowed(Entity,BinarySensorEntity):
    @property
    def is_on(self): return self.coordinator.data['allowed']
    @property
    def extra_state_attributes(self): return {'period':self.coordinator.data['period']}
async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Allowed(hass.data[DOMAIN][entry.entry_id],'allowed','Передача доступна')])
