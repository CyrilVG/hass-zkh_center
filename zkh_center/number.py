from homeassistant.components.number import NumberEntity, NumberMode
from .entity import Entity
from .const import DOMAIN
class Reading(Entity,NumberEntity):
    _attr_native_min_value=0
    _attr_native_max_value=999999999
    _attr_native_step=0.001
    _attr_mode=NumberMode.BOX
    @property
    def native_value(self):
        value=self.coordinator.pending.get(self.mid,self.meter.get('reading'))
        return float(value) if value is not None else None
    async def async_set_native_value(self,value):
        self.coordinator.pending[self.mid]=value
        self.async_write_ha_state()
async def async_setup_entry(hass,entry,async_add_entities):
    c=hass.data[DOMAIN][entry.entry_id]
    async_add_entities([Reading(c,'new','Новые показания',mid) for mid in c.data['meters']])
