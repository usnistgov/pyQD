from .navigation import EmitterNavigator, FieldNavigator
from .imaging import ImagingController
from .spectroscopy import Spectrometer
from ..hardware import Laser, SourceMeterBase

# config classes for various parameters
from .config import (
    FieldNavigationConfig,
    EmitterDetectionConfig,
    EmitterNavigationConfig,
    PowerSeriesConfig,
    PolarizationSeriesConfig,
    VoltageSeriesConfig,
    SaveConfig
)

import re
import json
import numpy as np
import pandas as pd
from pathlib import Path
from skimage import io
import time
from contextlib import contextmanager

PARQUET_DEFAULTS = dict(
    engine='pyarrow',
    compression='snappy',
    use_dictionary=True,
    write_statistics=True
)

# to help time process
@contextmanager
def timed(store:dict, key:str):
    t0=time.perf_counter()
    yield
    store[key] = time.perf_counter() - t0

def save_image(image, savedir, fname, format='tif', check_contrast=False):
    """
    Saves an image
    Currently supports .tif, .tiff, .png, .jpg, and .npy formats
    """
    savedir = Path(savedir)
    savedir.mkdir(exist_ok=True, parents=True)
    format = format.lower().lstrip('.')
    path = savedir/f"{fname}.{format}"
    if format in ('tif', 'tiff', 'png', 'jpg'):
        io.imsave(path, image, check_contrast=check_contrast)
    elif format=='npy':
        np.save(path, image)
    else:
        raise ValueError(f"Unsupported image format: {format}")

def save_dataframe(df, savedir, fname, format='.parquet', index=False):
    """
    Saves a pandas dataframe
    Currenty supports .pkl, .parquet, and .csv formats
    """
    savedir = Path(savedir)
    savedir.mkdir(exist_ok=True, parents=True)
    format = format.lower().lstrip('.')
    path = savedir/f"{fname}.{format}"
    if format=='parquet':
        df.to_parquet(path, index=index, **PARQUET_DEFAULTS)
    elif format=='csv':
        df.to_csv(path, index=index)
    elif format=='pkl':
        df.to_pickle(path)
    else:
        raise ValueError(f"Unsupported DataFrame format: {format}")

class Experiment:
    def __init__(
        self,
        spectrometer:Spectrometer = None,
        source_meter:SourceMeterBase = None,
        imager:ImagingController = None,
        laser:Laser = None,
        field_navigator:FieldNavigator = None,
        field_nav_cfg: FieldNavigationConfig = None,
        emitter_nav_cfg: EmitterNavigationConfig = None,
        emitter_det_cfg: EmitterDetectionConfig = None,
        power_series_cfg: PowerSeriesConfig = None,
        polarization_series_cfg: PolarizationSeriesConfig = None,
        voltage_series_cfg: VoltageSeriesConfig = None,
        save_cfg: SaveConfig = None
    ):
        # all hardware + wrappers we need
        self.spectrometer = spectrometer
        self.source_meter = source_meter
        self.laser = laser
        self.imager = imager
        self.field_nav = field_navigator
        # self.confocal_origin = confocal_origin

        # assign configuration
        self.field_nav_cfg = field_nav_cfg
        self.emitter_nav_cfg = emitter_nav_cfg
        self.emitter_det_cfg = emitter_det_cfg
        self.power_series_cfg = power_series_cfg
        self.voltage_series_cfg = voltage_series_cfg
        self.polarization_series_cfg = polarization_series_cfg
        self.save_cfg = save_cfg

        # flag early for any missing mandatory params
        if self.emitter_nav_cfg.confocal_origins is None:
            raise ValueError('Must set a confocal origin!')

    def measure_emitter(self, emitter_id, parent_dir, prefix='dot'):
        """
        Automates navigation+measurements for a single emitter
        """
        timing = {}
        t0 = time.perf_counter()
        emitter_id = int(emitter_id)
        base_dir = Path(parent_dir)/'dots'  # hardcoded for now
        emitter_dir = base_dir/f'{prefix}{emitter_id:03d}'

        # TODO: how should we handle bias during navigation?
        # can only operate source meter if we pass a config

        # TODO: pass compliance current?
        ### EMITTER NAVIGATION ###
        if self.emitter_nav_cfg.bias_voltage is not None:
            self.source_meter.set_voltage_source(compliance_current=40e-3)
            self.source_meter.output_on()
            self.source_meter.set_voltage(self.emitter_nav_cfg.bias_voltage)

        with timed(timing, 'navigation'):
            # TODO: REMOVE HARDCODED PARAMS
            nav_results = self.emitter_nav.navigate_to_emitter(
                emitter_id=emitter_id,
                tolerance_px=self.emitter_nav_cfg.tolerance_px,
                n_iters=self.emitter_nav_cfg.n_iters,
                step_exposure=self.emitter_nav_cfg.step_exposure,
                laser_power = self.emitter_nav_cfg.laser_power,
            )
            # yields distance_px, iterations, converged, roi_requested, roi_reached, roi_laser, stage_x, stage_y, stage_z

        ### ROI SAVING ###
        # save these even if not reached for debugging
        save_image(image=nav_results['roi_requested'], savedir=emitter_dir, fname='roi_requested', format=self.save_cfg.image_fmt)
        save_image(image=nav_results['roi_reached'], savedir=emitter_dir, fname='roi_reached', format=self.save_cfg.image_fmt)
        save_image(image=nav_results['roi_laser'], savedir=emitter_dir, fname='roi_laser', format=self.save_cfg.image_fmt)
    
        # if not within tolerance, log it (hardcoded threshold for now)
        if not nav_results['converged'] or nav_results['confidence']<0.85:
            pass
            # print(f"Skipping emitter: {emitter_id}, {nav_results['distance_px']}px away with {nav_results['confidence']*100:0.1f}% confidence")

        bpf = self.imager.filter.current
        # bpf_center = int(bpf.strip('nm'))
        # a more appropriate way to convert BPF name to usable number (just grab numerical digits? assuming a name like "LP900nm" or "BPF780nm")
        match = re.search(r'\d+', bpf)
        if match:
            bpf_center = float(match.group())
        else:
            raise ValueError('Could not convert filter name to valid center wavelength.')


        ### POWER SERIES ###
        if self.power_series_cfg is not None:

            # pre-sweep to determine best center wavelength, use either the given wavelength or fallback to BPF center for starting scan
            if self.power_series_cfg.wavelength_mode == 'auto':
                # TODO: make configurable?
                if self.power_series_cfg.wavelength_nm is not None:
                    start_wvl = self.power_series_cfg.wavelength_nm
                else:
                    start_wvl = bpf_center
                center_wvl = self.spectrometer.auto_center(
                    center_nm = start_wvl,
                    span_nm = 10,
                    step_nm = 5,
                    time_ms = 100,
                    power_uW = 1
                )

            # or set wvl based on bpf center
            elif self.power_series_cfg.wavelength_mode == 'bpf':
                center_wvl = bpf_center

            # elif self.power_series_cfg.wavelength_mode == 'step_n_glue':
            #     # have some logic to handle this?
            #     pass

            # fallback default?
            else:
                center_wvl = self.power_series_cfg.wavelength_nm

            with timed(timing, 'power_series'):
                self.imager.lighting_off()

                # temporarily hardcoding voltage setting here until I can think of a better solution
                if self.source_meter is not None:
                    self.source_meter.output_on()
                    self.source_meter.set_voltage(0.3)
                    
                power_series = self.spectrometer.power_series(
                    powers = self.power_series_cfg.powers,
                    time_ms = self.power_series_cfg.integration_time,
                    wavelength_nm = center_wvl,
                    power_scale = self.power_series_cfg.power_scale     # accounting for BS or other losses
                )
                if self.source_meter is not None:
                    self.source_meter.output_off()

                power_series['integration_time'] = self.power_series_cfg.integration_time
                # power series acqusition metadata
                metadata = {
                    'emitter_id': int(emitter_id),
                    'powers': list(self.power_series_cfg.powers),
                    'integration_time': float(self.power_series_cfg.integration_time),
                    'center_wavelength': float(center_wvl)
                }
                spectra_dir = emitter_dir/'power_series'
                # spectra_dir.mkdir(exist_ok=True, parents=True)
                # save power series + acqusition metadata
                fname = 'power_series'
                save_dataframe(df=power_series, savedir=spectra_dir, fname=fname, format=self.save_cfg.df_fmt)
                # power_series.to_pickle(spectra_dir/fname)
                with open(spectra_dir/'power_series_meta.json', 'w') as f:
                    json.dump(metadata, f, indent=4)

        ### POLARIZATION SERIES ###
        if self.polarization_series_cfg is not None:

            self.laser.power = self.polarization_series_cfg.power_uW
            
            # pre-sweep to determine best center wavelength
            if self.polarization_series_cfg.wavelength_mode == 'auto':
                # TODO: make configurable?
                center_wvl = self.spectrometer.auto_center(
                    center_nm = bpf_center,
                    span_nm = 10,
                    step_nm = 5,
                    time_ms = 100,
                    power_uW = 1
                )
            # or set wvl based on bpf center
            elif self.polarization_series_cfg.wavelength_mode == 'bpf':
                center_wvl = bpf_center
            # fallback default?
            else:
                center_wvl = self.polarization_series_cfg.wavelength_nm

            with timed(timing, 'polarization_series'):
                self.imager.lighting_off()

                # temporarily hardcoding voltage setting here until I can think of a better solution
                if self.source_meter is not None:
                    self.source_meter.output_on()
                    self.source_meter.set_voltage(0.3)
                    
                polarization_series = self.spectrometer.polarization_series(
                    hwp_angles = self.polarization_series_cfg.hwp_angles,
                    time_ms = self.polarization_series_cfg.integration_time,
                    wavelength_nm = center_wvl
                )
                if self.source_meter is not None:
                    self.source_meter.output_off()

                polarization_series['integration_time'] = self.polarization_series_cfg.integration_time
                # polarization series acqusition metadata
                metadata = {
                    'emitter_id': int(emitter_id),
                    'hwp_angles': list(self.polarization_series_cfg.hwp_angles.astype(float)),
                    'integration_time': float(self.polarization_series_cfg.integration_time),
                    'center_wavelength': float(center_wvl)
                }
                spectra_dir = emitter_dir/'polarization_series'
                # spectra_dir.mkdir(exist_ok=True, parents=True)
                # save series + acqusition metadata
                fname = 'polarization_series'
                save_dataframe(df=polarization_series, savedir=spectra_dir, fname=fname, format=self.save_cfg.df_fmt)
                with open(spectra_dir/'polarization_series_meta.json', 'w') as f:
                    json.dump(metadata, f, indent=4)


        ### VOLTAGE SERIES ###
        if self.voltage_series_cfg is not None:
            if self.voltage_series_cfg.wavelength_mode == 'auto':
                # TODO: make configurable?
                center_wvl = self.spectrometer.auto_center(
                    center_nm = bpf_center,
                    span_nm = 10,
                    step_nm = 5,
                    time_ms = 100,
                    power_uW = 1
                )
            elif self.voltage_series_cfg.wavelength_mode == 'bpf':
                center_wvl = bpf_center
            else:
                center_wvl = self.voltage_series_cfg.wavelength_nm

            with timed(timing, 'voltage_series'):
                self.imager.lighting_off()

                voltage_series = self.spectrometer.voltage_series(
                    voltages = self.voltage_series_cfg.voltages,
                    time_ms = self.voltage_series_cfg.integration_time,
                    wavelength_nm = center_wvl,
                    power_uW = self.voltage_series_cfg.power_uW,
                    compliance_current = self.voltage_series_cfg.compliance_current
                )

                voltage_series['integration_time'] = self.voltage_series_cfg.integration_time
                # power series acqusition metadata
                metadata = {
                    'emitter_id': emitter_id,
                    'voltages': list(self.voltage_series_cfg.voltages),
                    'power': self.voltage_series_cfg.power_uW,
                    'integration_time': self.voltage_series_cfg.integration_time,
                    'center_wavelength': center_wvl
                }
                spectra_dir = emitter_dir/'voltage_series'
                # spectra_dir.mkdir(exist_ok=True, parents=True)
                # save power series + acqusition metadata
                fname = 'voltage_series'
                save_dataframe(df=voltage_series, savedir=spectra_dir, fname=fname, format=self.save_cfg.df_fmt)
                # power_series.to_pickle(spectra_dir/fname)
                with open(spectra_dir/'voltage_series_meta.json', 'w') as f:
                    json.dump(metadata, f, indent=4)

        # after single emitter measurements, turn laser off
        self.laser.off()

        # total time spent navigating to & measuring emitter
        timing['total'] = time.perf_counter()-t0
        timing['emitter_id'] = emitter_id

        # return all useful info from dot measurement
        out_dict = {
            'emitter_id': emitter_id,
            'converged': nav_results['converged'],
            'confidence': nav_results['confidence'],
            'distance_px': nav_results['distance_px'],
            'iterations': nav_results['iterations'],
            'stage_x': nav_results['stage_x'],
            'stage_y': nav_results['stage_y'],
            'stage_z': nav_results['stage_z'],
            'nav_time': timing['navigation'],
            # gets measurements that were taken, np.nan for time otherwise
            'single_spectrum_time': timing.get('single_spectrum', np.nan),
            'power_series_time': timing.get('power_series', np.nan),
            'polarization_series_time': timing.get('polarization_series', np.nan),
            'voltage_series_time': timing.get('voltage_series', np.nan),
            'total_time': timing['total'],
            'emitter_dir': str(emitter_dir)
        }
        return out_dict
        
    def measure_field(self, parent_dir, field_name, filters, nav_bpf=None, resume=False, overwrite=False):
        """
        Automates navigation+field-level measurements
        """
        self.laser.off()
        field_timing = {}
        out_dict = {}
        t0 = time.perf_counter()
        field_dir = Path(parent_dir)/field_name
        # field_dir.mkdir(exist_ok=True, parents=True)

        # upfront check for which BPFs will need measured (or resuming)
        field_results_path = Path(field_dir/'field_results.csv')
        
        # if bpf data needs taken, move to target field
        with timed(field_timing, 'navigation'):
            field_nav_result = self.field_nav.navigate_to_field(
                field = field_name,
                center_kwargs = self.field_nav_cfg.center_params,
                autofocus_kwargs = self.field_nav_cfg.autofocus_params,
                autofocus = self.field_nav_cfg.autofocus,
                update_field = self.field_nav_cfg.update_field,
                mode = self.field_nav_cfg.mode,
                bpf = nav_bpf
            )

        emitter_navs = {}
        bpf_dirs = {}
        for bpf in filters:
            bpf_dir = field_dir/bpf
            bpf_dirs[bpf] = bpf_dir  # dict to access save dir later
            # set bpf-specific confocal origin
            if bpf not in self.emitter_nav_cfg.confocal_origins.keys() and 'default' not in self.emitter_nav_cfg.confocal_origins.keys():
                raise ValueError(f"BPF {bpf} and `default` not in confocal origin dict. Please provide a default value or bpf-specific origin.")
            confocal_origin = self.emitter_nav_cfg.confocal_origins[bpf]
            # change BPF acquire & time PL+VIS images
            with timed(field_timing, f'{bpf}_imaging'):
                self.imager.set_bandpass(bpf)
                vis_image = self.imager.snap_vis(raw=True, preview=False)
                vis_exposure = self.imager.cam.get_exposure_time()
                pl_image = self.imager.snap_pl(raw=True, preview=False)
                pl_exposure = self.imager.cam.get_exposure_time()
            # process & time emitters using PL image
            with timed(field_timing, f'{bpf}_emitter_selection'):
                # each filter has its own EmitterNavigator with given config params
                emitter_nav = EmitterNavigator(
                    imager = self.imager,
                    stage = self.field_nav.stage,
                    field_navigator = self.field_nav,
                    confocal_origin = confocal_origin,            # laser spot (raw image)
                    template_size = self.emitter_nav_cfg.template_size                  # template ROI size
                )
                df = emitter_nav.process_field(
                    pl_image,
                    self.emitter_det_cfg.dog_params,
                    self.emitter_det_cfg.filter_params,
                    self.emitter_det_cfg.fit_params
                )
                # each bpf has its own emitter navigator, could be resumed or processed field from scratch
                emitter_navs[bpf] = emitter_nav
                print(f'{field_name} {bpf}BPF: {len(df)} emitters selected for measurement')

            # save both widefield images and imaging metadata
            save_image(image=vis_image, savedir=bpf_dir, fname='vis', format=self.save_cfg.image_fmt)
            save_image(image=emitter_nav.home_image, savedir=bpf_dir, fname='pl', format=self.save_cfg.image_fmt)
            # save selected selected dot info for each bpf
            df = df.sort_values('emitter_id').reset_index(drop=True)
            df.to_csv(bpf_dir/'filtered_dots.csv', index=False)
            metadata = {
                'pl_exposure_time': pl_exposure,
                'vis_exposure_time': vis_exposure,
            }
            cam_props = self.imager.cam.properties
            metadata.update(cam_props)
            with open(bpf_dir/'image_metadata.json', 'w') as f:
                    json.dump(metadata, f, indent=4)

        if not emitter_navs:
            print(f"All requested BPFs for field {field_name} already measured.")
            return pd.read_csv(field_results_path)

        ### EMITTER MEASUREMENTS ###
        write_header_field = not field_results_path.exists()
        for bpf, emitter_nav in emitter_navs.items():
            bpf_dir = bpf_dirs[bpf]
            t_bpf_start = time.perf_counter()
            self.imager.set_bandpass(bpf)

            # update current emitter_nav
            self.emitter_nav = emitter_navs[bpf]
            df = self.emitter_nav.emitters_df
            # handle no emitters case
            if df.empty:
                print(f'No emitters to measure for {bpf}.')
                continue

            # sort emitters by visit order for "smart" pathing
            df = df.sort_values('visit_idx').reset_index(drop=True)

            # navigate to and measure each emitter
            results_path = bpf_dir/'emitter_results.csv'
            write_header = not results_path.exists()

            # if we have existing emitter results, read to resume existing automation
            for i, row in df.iterrows():
                emitter_result = self.measure_emitter(emitter_id=row.emitter_id, parent_dir=bpf_dir, prefix='dot')
                emitter_result['bpf'] = bpf
                emitter_result['field'] = field_name
                try:
                    pd.DataFrame([emitter_result]).to_csv(
                        results_path,
                        mode = 'a',
                        header = write_header,
                        index = False
                    )
                    write_header = False
                except PermissionError:
                    print('Could not update emitter_results.csv, make sure it is closed!')
                    continue

            # time spent navigating to and measuring dots with each BPF
            t_bpf_end = time.perf_counter()

            # combine emitter results into single, bpf-level df
            field_timing[f'{bpf}_measurement'] = t_bpf_end-t_bpf_start
            
            # combine field navigation + measurement results
            field_result = {
                'field': field_name,
                'bpf': bpf,
                'converged': field_nav_result['converged'],
                'iterations': field_nav_result['iterations'],
                'stage_x': field_nav_result['stage_x'],
                'stage_y': field_nav_result['stage_y'],
                'stage_z': field_nav_result['stage_z'],
                'nav_time': field_timing['navigation'],
                'imaging_time': field_timing[f'{bpf}_imaging'],
                'emitter_selection_time': field_timing[f'{bpf}_emitter_selection'],
                'measurement_time': field_timing[f'{bpf}_measurement'],
                'save_dir': str(bpf_dir),
            }

            # save bpf-level navigation+measurement stats iteratively to the field-level csv
            # write_header_field = not field_results_path.exists()
            try:
                pd.DataFrame([field_result]).to_csv(field_results_path, mode='a', header = write_header_field)
                write_header_field = False
            except PermissionError:
                print('Could not update field_results.csv, make sure it is closed!')
            
            # convert to dataframe and store in dict for final return
            out_dict[bpf] = pd.DataFrame([field_result])
        
            # just save these always as CSVs for human reader
            # emitter_results_df.to_csv(bpf_dir/'emitter_results.csv', index=False)
            # field_result_df.to_csv(bpf_dir/'field_results.csv', index=False)

        # total time spent navigating to & measuring all bpfs
        field_timing["total"] = time.perf_counter() - t0
        print(f"Total time on field {field_name}: {field_timing['total']:0.2f}s")
        if out_dict:
            out_df = pd.concat([df for df in out_dict.values()])
        else:
            out_df = pd.DataFrame()
        return out_df