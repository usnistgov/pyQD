from .base import IndexedPositionerBase



class FixedPositioner(IndexedPositionerBase):
    """
    Dummy positioner for a fixed filter
    Behaves like a 1-slot indexed slider
    """
    def __init__(self, slot=1):
        self.slot=slot

    def home(self):
        pass

    def set_slot(self, idx:int):
        pass

    def get_position(self):
        return self.slot