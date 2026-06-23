from ..hardware.stages.base import StickSlipStageBase, EncodedStageMixin

# hardware agnostic stepper for easier semi-manual operation
class Stepper(StickSlipStageBase, EncodedStageMixin):
    def __init__(
        self,
        stage_base: StickSlipStageBase
    ):
        return