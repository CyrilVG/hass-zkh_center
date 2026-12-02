from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from .entity import Entity
from .const import DOMAIN
from .source import source_value
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.core import callback
class Sensor(Entity, SensorEntity):
    def __init__(self, coord, key, name, mid=None, device_class=None, unit=None):
        super().__init__(coord,key,name,mid)
        self.key=key
        self._attr_device_class=device_class
        self._attr_native_unit_of_measurement=unit
    @property
    def native_value(self):
        value=(self.meter if self.mid else self.coordinator.data).get(self.key)
        return float(value) if self.key in ('reading','balance') and value is not None else value
    @property
    def extra_state_attributes(self):
        if self.key=='reading': return {k:str(v) for k,v in self.meter.items() if k in ('serial','kind','model','installed','digits') and v is not None} | {'meter_id':self.mid}
        return None
class SourceSensor(Entity, SensorEntity):
    @property
    def native_value(self):
        try: return float(source_value(self.coordinator,self.mid))
        except HomeAssistantError: return None
    @property
    def extra_state_attributes(self):
        return {'source_entity': self.coordinator.entry.options.get('source_'+self.mid)}
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        @callback
        def changed(event):
            self.async_write_ha_state()
        self.async_on_remove(async_track_state_change_event(self.hass,[self.coordinator.entry.options['source_'+self.mid]],changed))

async def async_setup_entry(hass, entry, async_add_entities):
    c=hass.data[DOMAIN][entry.entry_id]
    entities=[Sensor(c,'balance','Баланс',device_class=SensorDeviceClass.MONETARY,unit='RUB')]
    for mid in c.data['meters']:
        entities += [Sensor(c,'reading','Принятые показания',mid),Sensor(c,'date','Дата показаний',mid,SensorDeviceClass.DATE),Sensor(c,'verification','Дата поверки',mid,SensorDeviceClass.DATE)]
        if entry.options.get('source_'+mid): entities.append(SourceSensor(c,'source','Показания из источника',mid))
    async_add_entities(entities)
