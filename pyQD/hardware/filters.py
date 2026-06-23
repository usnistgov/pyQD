from ..hardware.stages import IndexedPositionerBase
from typing import Dict
import time

class FilterDevice:
    """
    Device to set optical filters. e.g., slot-based filter slider/wheel
    """
    def __init__(
        self,
        indexed_positioner: IndexedPositionerBase = None,
        slot_map: Dict[str,int] = None,
    ):
        self.device = indexed_positioner
        self.slot_map = slot_map or {}
        if self.device is None:
            raise RuntimeError('No Slider provided!')

    def home(self):
        self.device.home()

    def set(self, name):
        if name not in self.slot_map:
            raise KeyError(f"Name '{name}'' not in slot map")
        # avoid hardware query if already at slot
        if self.current == name:
            return
        self.device.set_slot(self.slot_map[name])
        # should wait for things to settle
        time.sleep(1)
    
    @property
    def current(self,):
        if self.device is not None:
            slot = self.device.get_position()
            # reverse slot:name mapping
            for name, s in self.slot_map.items():
                if s == slot:
                    return name
        return None
    
