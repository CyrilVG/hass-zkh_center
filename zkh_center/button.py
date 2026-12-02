from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError
from .entity import Entity
from .const import DOMAIN
from .source import source_value
class Refresh(Entity,ButtonEntity):
    async def async_press(self): await self.coordinator.async_request_refresh()
class Submit(Entity,ButtonEntity):
    @property
    def available(self):
        return super().available and self.coordinator.data['allowed']
    async def async_press(self):
        if self.mid not in self.coordinator.pending: raise HomeAssistantError('Введите новые показания')
        await self.coordinator.send(self.mid,self.coordinator.pending[self.mid])
        self.coordinator.pending.pop(self.mid,None)
class SubmitSource(Submit):
    async def async_press(self):
        await self.coordinator.send(self.mid, source_value(self.coordinator, self.mid))

async def async_setup_entry(hass,entry,async_add_entities):
    c=hass.data[DOMAIN][entry.entry_id]
    async_add_entities([Refresh(c,'refresh','Обновить данные')]+[Submit(c,'submit','Отправить показания',mid) for mid in c.data['meters']]+[SubmitSource(c,'submit_source','Отправить из сенсора',mid) for mid in c.data['meters'] if entry.options.get('source_'+mid)])
