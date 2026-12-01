from dataclasses import dataclass
from typing import Sequence, Tuple, Dict

@dataclass
class FieldNavigationConfig:
    """ Configures field navigation parameters. """
    center_params: dict 
    autofocus_params: dict 
    autofocus: bool = True
    mode: str = None
    update_field: bool = False

@dataclass
class EmitterNavigationConfig:
    """ Configures emitter navigation parameters. """
    tolerance_px: int = 2
    n_iters: int = 10
    template_size: int = 201   # enforce odd
    step_exposure: float = 50
    # confocal_origin: Tuple[int, int] = None
    confocal_origins: Dict = None
    laser_power: float = 0.7
    bias_voltage: float = None

@dataclass
class EmitterDetectionConfig:
    """ Configures PSF detection+selection parameters. """
    dog_params: dict
    filter_params: dict
    fit_params: dict


@dataclass
class PowerSeriesConfig:
    """ Configures power series acquisition parameters. """
    powers: Sequence[float]
    integration_time: float
    wavelength_mode: str = "auto"   # or "fixed"
    wavelength_nm: float = None     # required for fixed mode
    power_scale: float = 1.0        # e.g., if BS in path means power at sample is actually half of the PM readout

@dataclass
class PolarizationSeriesConfig:
    hwp_angles: Sequence[float]
    integration_time: float
    wavelength_mode: str = 'bpf'
    wavelength_nm: float = None
    power_uW: float = 1

@dataclass
class VoltageSeriesConfig:
    """ Configures power series acquisition parameters. """
    voltages: Sequence[float]
    integration_time: float
    wavelength_mode: str = "auto"   # or "fixed"
    wavelength_nm: float = None     # required for fixed mode
    power_uW: float = 1
    compliance_current: float = 40e-3


@dataclass
class SaveConfig:
    """ Configures file extensions for saving data. """
    image_fmt: str = 'tif'
    df_fmt: str = 'parquet'


# TODO:
#   - polarization series config
#   - single spectra config
