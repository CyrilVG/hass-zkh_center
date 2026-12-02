from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN
class Entity(CoordinatorEntity):
    _attr_has_entity_name = True
    def __init__(self, coord, key, name, meter_id=None):
        super().__init__(coord)
        self.mid = meter_id
        self._attr_name = name
        self._attr_unique_id = f'{coord.entry.entry_id}_{meter_id or "account"}_{key}'
        self._attr_device_info = {'identifiers': {(DOMAIN, f'{coord.entry.entry_id}_{meter_id or "account"}')}, 'name': ('Счётчик '+coord.data['meters'][meter_id]['serial']) if meter_id else coord.entry.title, 'manufacturer':'ЖКХ-Центр'}
    @property
    def meter(self): return self.coordinator.data['meters'].get(self.mid, {})
    @property
    def available(self): return super().available and (self.mid is None or self.mid in self.coordinator.data['meters'])
