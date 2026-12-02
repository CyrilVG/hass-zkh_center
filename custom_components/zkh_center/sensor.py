from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from .entity import Entity
from .const import DOMAIN
from .source import source_value
from .schedule_math import next_slot, MOSCOW
from datetime import datetime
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

class DifferenceSensor(SourceSensor):
    @property
    def native_value(self):
        try:
            previous = self.meter.get('reading')
            if previous is not None:
                return float(source_value(self.coordinator, self.mid) - previous)
        except HomeAssistantError:
            pass
        return None

class ScheduleSensor(Entity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ['never', 'pending', 'skipped', 'unconfirmed', 'success']
    _attr_translation_key = 'schedule_status'
    _attr_icon = 'mdi:calendar-check-outline'
    @property
    def native_value(self):
        return self.coordinator.schedule.records.get(self.mid, {}).get('status', 'never')
    @property
    def extra_state_attributes(self):
        return dict(self.coordinator.schedule.records.get(self.mid, {}))

class ScheduleTimeSensor(Entity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    def __init__(self, coord, key, name, mid=None):
        super().__init__(coord, key, name, mid)
        self.key = key
    @property
    def native_value(self):
        c = self.coordinator
        if self.key == 'last_poll':
            return c.last_successful_poll
        record = c.schedule.records.get(self.mid, {})
        if self.key == 'last_success':
            raw = record.get('last_success') or (record.get('time') if record.get('status') == 'success' else None)
            return datetime.fromisoformat(raw) if raw else None
        opts = c.entry.options
        if not opts.get('auto_' + self.mid):
            return None
        return next_slot(datetime.now(MOSCOW), opts.get('day_' + self.mid, 15),
                         opts.get('time_' + self.mid, '11:00:00'), record.get('month'))
    @property
    def extra_state_attributes(self):
        if self.key == 'next_submission':
            return {'timezone': 'Europe/Moscow', 'enabled': bool(self.coordinator.entry.options.get('auto_' + self.mid))}
        return None

async def async_setup_entry(hass, entry, async_add_entities):
    c=hass.data[DOMAIN][entry.entry_id]
    entities=[Sensor(c,'balance','Баланс',device_class=SensorDeviceClass.MONETARY,unit='RUB'), ScheduleTimeSensor(c,'last_poll','Последнее успешное обновление')]
    for mid in c.data['meters']:
        entities += [Sensor(c,'reading','Принятые показания',mid),Sensor(c,'date','Дата показаний',mid,SensorDeviceClass.DATE),Sensor(c,'verification','Дата поверки',mid,SensorDeviceClass.DATE)]
        entities.extend([ScheduleSensor(c,'schedule_status','Результат автоотправки',mid), ScheduleTimeSensor(c,'next_submission','Следующая запланированная отправка',mid), ScheduleTimeSensor(c,'last_success','Последняя успешная автоотправка',mid)])
        if entry.options.get('source_'+mid):
            entities.extend([SourceSensor(c,'source','Показания из источника',mid), DifferenceSensor(c,'difference','Непереданное потребление',mid)])
    async_add_entities(entities)
