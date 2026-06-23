# from __future__ import annotations
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.spatial import cKDTree
from skimage.feature import match_template, blob_dog
from skimage.exposure import rescale_intensity
from skimage.filters import gaussian

from .image_utils import dog, extract_roi, fit_gaussian2d_in_roi, displacement_to_steps
from .fields import FieldNavigator
from ..imaging import ImagingController
from ...hardware import StickSlipStageBase

from typing import Dict, Tuple, List

# default parameters for PSF detection and filtering/selection
DEF_DOG_PARAMS = dict(
    min_sigma=1.2,
    max_sigma=2.5,
    sigma_ratio=1.3,
    threshold=0.05,
    overlap=0.9,
    exclude_border=50
)
DEF_FILTER_PARAMS = dict(
    ndots=10,
    min_proximity=15,
    brightness_range=(25,75),
    field_bounds=None,
    pad=20
)
DEF_FIT_PARAMS = dict(roi_size=31)

class EmitterDetector:
    """ Handles PSF detection and selection. """
    def __init__(
        self,
        image: np.ndarray,
        dog_params: Dict,
        filter_params: Dict,
        fit_params: Dict
    ):
        self.image = image
        self.dog_params = dog_params or DEF_DOG_PARAMS
        self.filter_params = filter_params or DEF_FILTER_PARAMS
        self.fit_params = fit_params or DEF_FIT_PARAMS

    def detect_candidates(self, image:np.ndarray=None) -> pd.DataFrame:
        """ Runs skimage Difference of Gaussians (DoG) blob detection usign internally configured params. """
        # image = image or self.image
        if image is None:
            raise ValueError("No image provided.")
        raw_image = image
        image = gaussian(image, sigma=1.2)
        p_low, p_high = np.percentile(image, [self.dog_params['threshold']*100, 99.95])
        image = rescale_intensity(image, in_range=(p_low, p_high))
        blobs = blob_dog(image, **self.dog_params)
        df = pd.DataFrame(blobs, columns=['y','x','r'])
        def max_roi_intensity(y,x, image, roi_size):
            patch = extract_roi(image, origin_xy=(x,y), roi_size=roi_size)
            return np.max(patch)
        # take max pixel I from a 5x5 patch around point
        df['pixel_intensity'] = [max_roi_intensity(y,x, raw_image, 5) for y,x in zip(df['y'], df['x'])]      
        df = df.sort_values(by='pixel_intensity', ascending=False).copy()
        return df
    
    def select_emitters(self, candidates_df: pd.DataFrame) -> pd.DataFrame:
        """ Full emitter selection processing using internally configured params. """
        # isolated = self.filter_by_proximity(candidates_df, min_dist=self.filter_params['min_proximity'])
        if self.filter_params['field_bounds'] is None:
            h,w = self.image.shape
            self.filter_params['field_bounds'] = (0,0,h,w)
        # first filter by bounds to reduce proximity tree size
        in_bounds = self.filter_by_bounds(candidates_df, *self.filter_params['field_bounds'], pad=self.filter_params['field_pad'])
        isolated = self.filter_by_proximity(in_bounds, min_dist=self.filter_params['min_proximity'])
        fitted = self.fit_selected_emitters(isolated, roi_size=self.fit_params['roi_size'])
        # after fitting, ensure that we didn't end up duplicating PSFs
        sigma = fitted.sigma_x.mean()
        emitters_df = self.remove_close_duplicates(fitted, tol=3*sigma)
        
        symmetric = self.filter_by_symmetry(emitters_df, max_ellipticity=self.filter_params['max_ellipticity'])
        in_brightness_percentile = self.filter_by_brightness(symmetric, candidates_df, *self.filter_params['brightness_range'])
        selected_emitters = self.select_brightest_emitters(in_brightness_percentile, n=self.filter_params['ndots'])
        emitters_df = selected_emitters.sort_values(by='pixel_intensity', ascending=False).reset_index(drop=True)
        selected_emitters = self.select_brightest_emitters(in_brightness_percentile, n=self.filter_params['ndots'])
        
        emitters_df['emitter_id'] = emitters_df.index.astype('int')
        emitters_df = emitters_df[['emitter_id', 'x', 'y', 'A', 'pixel_intensity', 'sigma_x', 'sigma_y', 'theta', 'ellipticity']].copy()
        return emitters_df

    def filter_by_bounds(self, emitters_df:pd.DataFrame, xmin:int, ymin:int, xmax:int, ymax:int, pad:int=0) -> pd.DataFrame:
        """ Keeps detected blobs that fall within specified bounds. """
        if emitters_df.empty:
            return emitters_df
        xmin+=pad
        ymin+=pad
        xmax-=pad
        ymax-=pad
        mask = emitters_df['x'].between(xmin, xmax) & emitters_df['y'].between(ymin, ymax)
        df = emitters_df[mask].copy().reset_index(drop=True)
        return df

    def filter_by_proximity(self, emitters_df:pd.DataFrame, min_dist:float=5) -> pd.DataFrame:
        """ Filter emitters by proximity/isolation """
        if emitters_df.empty:
            return emitters_df
        coords = emitters_df[['y', 'x']].values
        tree = cKDTree(coords)
        neighbors = tree.query_ball_tree(tree, r=min_dist)
        # A dot is isolated if the only neighbor is itself
        isolated_mask = [len(n) == 1 for n in neighbors]
        df = emitters_df[isolated_mask].copy().reset_index(drop=True)
        return df

    def filter_by_symmetry(self, emitters_df:pd.DataFrame, max_ellipticity:float=1.3) -> pd.DataFrame:
        """ Remove emitters with asymmetric PSF fits. """
        emitters_df['ellipticity'] = emitters_df[['sigma_x', 'sigma_y']].max(axis=1) / \
                                    emitters_df[['sigma_x', 'sigma_y']].min(axis=1)
        df = emitters_df[(emitters_df['ellipticity'] <= max_ellipticity)].copy().reset_index(drop=True)
        return df

    def filter_by_brightness(self, emitters_df:pd.DataFrame, full_emitters_df:pd.DataFrame, lower:float=50, upper:float=100) -> pd.DataFrame:
        """ Filter emitters by brightness percentile. """
        if emitters_df.empty or full_emitters_df.empty:
            return emitters_df
        intensities_full = full_emitters_df['pixel_intensity']
        lower_val = np.percentile(intensities_full, lower)
        upper_val = np.percentile(intensities_full, upper)
        mask = (emitters_df['pixel_intensity'] >= lower_val) & (emitters_df['pixel_intensity'] <= upper_val)
        df = emitters_df[mask].copy().reset_index(drop=True)
        return df

    def select_brightest_emitters(self, emitters_df:pd.DataFrame, n:int=10) -> pd.DataFrame:
        """ Keeps brightest n blobs (or all blobs if n>len(df)). """
        if emitters_df.empty:
            return emitters_df
        if n is not None and n<len(emitters_df):
            df = emitters_df.nlargest(n, 'pixel_intensity').copy().reset_index(drop=True)
        else:
            df = emitters_df.copy().reset_index(drop=True)
        return df

    def fit_selected_emitters(self, emitters_df:pd.DataFrame, roi_size:int=31) -> pd.DataFrame:
        """ Fits 2D Gaussians to provided PSFs. """
        image = self.image
        for i, dot in emitters_df.iterrows():
            row, col = int(np.round(dot.y.item())), int(np.round(dot.x.item()))
            # extract ODD sized ROI so emitter is at center pixel
            img_roi = extract_roi(image, origin_xy=(col,row), roi_size=roi_size)
            result = fit_gaussian2d_in_roi(img_roi, use_weights=True, normalize_weights=False)
            roi_origin = (row-roi_size//2, col-roi_size//2)
            emitters_df.loc[i,'x'] = result.params['x0'].value+roi_origin[1]
            emitters_df.loc[i,'y'] = result.params['y0'].value+roi_origin[0]
            emitters_df.loc[i,'sigma_x'] = result.params['sigma_x'].value
            emitters_df.loc[i,'sigma_y'] = result.params['sigma_y'].value
            emitters_df.loc[i,'theta'] = result.params['theta'].value
            emitters_df.loc[i, 'A'] = result.params['A'].value
        emitters_df = emitters_df.drop(columns=['r'])
        # choose a better way to compute pixel intensity?
        emitters_df['pixel_intensity'] = [image[int(y), int(x)] for y,x in zip(emitters_df['y'], emitters_df['x'])]      
        return emitters_df
    
    def remove_close_duplicates(self, emitters_df: pd.DataFrame, tol: float = 2.0) -> pd.DataFrame:
        """
        Removes PSFs that are very close in x/y (after fitting),
        keeping the brightest (highest pixel_intensity).
        Parameters
        ----------
        df : DataFrame
            Fitted emitters with columns ['x','y','pixel_intensity', ...]
        tol : float
            Distance threshold (pixels) below which PSFs are considered duplicates.
        """
        df = emitters_df
        if df.empty:
            return df
        df = df.sort_values('pixel_intensity', ascending=False).copy()
        coords = df[['x','y']].to_numpy()
        keep_mask = np.ones(len(df), dtype=bool)
        for i in range(len(coords)):
            if not keep_mask[i]:
                continue
            dx = coords[i+1:,0] - coords[i,0]
            dy = coords[i+1:,1] - coords[i,1]
            dist2 = dx*dx + dy*dy
            keep_mask[i+1:][dist2 < tol**2] = False
        return df[keep_mask].reset_index(drop=True)


class EmitterNavigator:
    """ Coordinates emitter detection and navigation """
    def __init__(
        self,
        stage: StickSlipStageBase = None,
        imager: ImagingController = None,
        confocal_origin: Tuple[int, int] = None,
        max_step: int = 200,
        field_navigator: FieldNavigator = None,
        template_size: int = 201
    ):
        self.stage = stage
        self.imager = imager
        self.origin = confocal_origin
        # self.origin = self._get_confocal_origin()
        self.field_nav = field_navigator
        self.home_position = field_navigator.home_position
        self.transformer = self.field_nav.transformer
        self.emitters_df = None
        self._max_step = max_step
        self._template_size = template_size
        self._current_image = None
        self._home_image = None

    # def _get_confocal_origin(self,):
    #     """ Reads current BPF and sets origin """
    #     current_bpf = self.imager.filter.current
    #     if current_bpf not in self.confocal_origins.keys() and 'default' not in self.confocal_origins.keys():
    #         raise ValueError(f"BPF {current_bpf} and `default` not in confocal origin dict. Please provide a default value or bpf-specific origin.")
    #     return self.confocal_origins[current_bpf]

    @property
    def home_image(self):
        return self._home_image
    @home_image.setter
    def home_image(self, image):
        self._home_image=image

    @property
    def field(self):
        return self.field_nav.current_field

    def _get_psf_sigma(self):
        """ Median sigma from PSF fits. """
        if self.emitters_df is not None:
            s = np.sqrt(self.emitters_df.sigma_x*self.emitters_df.sigma_y)
            sigma_psf = np.median(s[np.isfinite(s)])
        else:
            sigma_psf = 2   # default value just in case
        return sigma_psf

    def _get_displacement(
        self,
        image: np.ndarray,
        template: np.ndarray,
        origin: Tuple,
        dog_filter: bool = True,
        sigma1_scale: float = 1.2,
        sigma2_scale: float = 1.6,
        debug: bool = False
    ) -> Dict:
        """ Calculates displacment (in pixels) between origin and peak correlation. """
        image_raw = image
        sigma_psf = self._get_psf_sigma()
        if dog_filter:
            sigma1 = sigma1_scale*sigma_psf
            sigma2 = sigma2_scale*sigma1
            image = dog(image, sigma1=sigma1, sigma2=sigma2)
            template = dog(template, sigma1=sigma1, sigma2=sigma2)
        
        corr = match_template(image, template, pad_input=True)
        peak = np.unravel_index(np.argmax(corr), corr.shape)
        # fit correlation peak to avoid noisy raw PSF signal
        roi_size = 2*int(np.round(5*sigma_psf))+1
        row, col = int(np.round(peak[0])), int(np.round(peak[1]))   # peak is yx
        corr_roi = extract_roi(corr, origin_xy=(col,row), roi_size=roi_size)
        roi_origin = (row-roi_size//2, col-roi_size//2) # (y,x)

        # testing weighted centroid over corr fit
        z = np.clip(corr_roi, 0, None)
        weights = z**2   # emphasize the core strongly
        y, x = np.indices(z.shape)
        x0 = np.sum(x * weights) / np.sum(weights)
        y0 = np.sum(y * weights) / np.sum(weights)
        new_x, new_y = x0+roi_origin[1], y0+roi_origin[0]
        
        dot_pos = (new_x, new_y)
        dx = dot_pos[0]-origin[0]
        dy = -(dot_pos[1]-origin[1]) # +y is downward in image
        distance = np.hypot(dx,dy)

        if debug:
            from matplotlib.patches import Circle, FancyArrowPatch
            # display raw image with fitted peak location and correlation map
            raw_roi = extract_roi(image_raw, origin_xy=(col,row), roi_size=roi_size)
            print(f'dx={dx:0.2f}, dy={dy:0.2f}, dist={distance:0.2f}')
            fig, axs = plt.subplots(1,4, figsize=(15,3))
            # correlation map annotated with PSF fit center and calculated dx,dy vectors
            axs[0].imshow(corr)
            circ1 = Circle(xy=origin, radius=25, edgecolor='white', facecolor='none', ls=':', lw=1, label='Confocal Spot')
            circ2 = Circle(xy=(new_x, new_y), radius=25, edgecolor='red', facecolor='none', ls=':', lw=1, label='Corr Center')
            dx_arrow = FancyArrowPatch(posA=origin, posB=(origin[0]+dx, origin[1]), color='white', lw=0.5, arrowstyle='->', mutation_scale=5)
            dy_arrow = FancyArrowPatch(posA=(origin[0]+dx, origin[1]), posB=(origin[0]+dx, origin[1]-dy), color='white', lw=0.5, arrowstyle='->', mutation_scale=5)
            axs[0].add_patch(dx_arrow)
            axs[0].add_patch(dy_arrow)
            axs[0].add_patch(circ1)
            axs[0].add_patch(circ2)
            axs[0].set_title('Correlation')
            axs[0].legend()

            # raw PL image with dx, dy vectors
            axs[1].imshow(image_raw)
            dx_arrow = FancyArrowPatch(posA=origin, posB=(origin[0]+dx, origin[1]), color='white', lw=0.5, arrowstyle='->', mutation_scale=5)
            dy_arrow = FancyArrowPatch(posA=(origin[0]+dx, origin[1]), posB=(origin[0]+dx, origin[1]-dy), color='white', lw=0.5, arrowstyle='->', mutation_scale=5)
            axs[1].add_patch(dx_arrow)
            axs[1].add_patch(dy_arrow)
            circ1 = Circle(xy=origin, radius=25, edgecolor='white', facecolor='none', ls=':', lw=1, label='Confocal Spot')
            circ2 = Circle(xy=(new_x, new_y), radius=25, edgecolor='red', facecolor='none', ls=':', lw=1, label='Corr Center')
            axs[1].add_patch(circ1)
            axs[1].add_patch(circ2)
            axs[1].set_title('Raw PL')
            axs[1].legend()

            # close-up PL to show fine alignment
            axs[2].imshow(image_raw)
            circ = Circle(xy=origin, radius=5, edgecolor='white', facecolor='none', ls=':', lw=1, label='Confocal Spot')
            axs[2].add_patch(circ)
            axs[2].scatter(new_x, new_y, color='r', marker='.', s=10, label='Corr Center')
            axs[2].set_xlim(origin[0]-15, origin[0]+15)
            axs[2].set_ylim(origin[1]+15, origin[1]-15)
            axs[2].set_title('Raw PL (Zoomed)')
            axs[2].legend()

            # also show fit results to compare fitted PSF vs fitted corr peaks
            ax4 = axs[3].twinx()
            ax4.plot(raw_roi[roi_size//2], color='k', ls='none', marker='.', label='raw PSF')
            axs[3].plot(corr_roi[roi_size//2], color='r', ls='-', marker='.', label='Corr.')
            axs[3].vlines(x=[x0], ymin=-2, ymax=2, ls='--', color='r')
            axs[3].legend(loc='upper right')
            ax4.legend(loc='upper left')
            axs[3].set_ylim(np.min(corr_roi), np.max(corr_roi)*1.05)
            plt.show()
        return {"dx": dx, "dy": dy, "distance_px": distance, "peak": peak, "corr": corr}
    
    def _center_with_template(self, template:np.ndarray, tolerance_px:float=1, n_iters:int=5, exposure_time:float=100, debug:bool=False) -> Dict:
        """
        Centers template at the pump/collection spot
        Returns: {"distance_px": float, "iterations": int, "converged": bool}
        """
        dist_px = np.inf
        for i in range(n_iters):
            # snap PL preview & calculate displacement to origin
            self._current_image = self.imager.snap_pl(raw=True, exposure_time=exposure_time)
            results_dict = self._get_displacement(self._current_image, template, self.origin, debug=debug)
            dx, dy = results_dict['dx'], results_dict['dy']
            dist_px = results_dict['distance_px']
            if dist_px <= tolerance_px:
                return {
                    "distance_px": dist_px,
                    "iterations": i + 1,
                    "converged": True,
                }
            # update step size and compute step number from pixel displacement
            V, f = self.stage.set_speed_by_pixel_displacement(dx=dx, dy=dy)
            dx_stage, dy_stage = self.transformer.image_px_to_stage_delta(dx, dy)
            nx, ny = displacement_to_steps(dx_stage, dy_stage, amp=V, max_step=self._max_step)
            if debug:
                print(f"nx = {nx}, ny = {ny}")
            # assume successful if calcuated steps = 0
            if nx==0 and ny==0:
                return {
                    "distance_px": dist_px,
                    "iterations": i + 1,
                    "converged": True,
                }
            self.stage.step(axis="x", n=nx)
            self.stage.step(axis="y", n=ny)
        return {
            "distance_px": dist_px,
            "iterations": n_iters,
            "converged": False,
        }

    def _greedy_nn_order(self, emitters_df:pd.DataFrame, xcol:str='x', ycol:str='y') -> List:
        """ Provides a visit order for selected emitters. Order assigned by distance from confocal spot. """
        remaining = emitters_df.copy()
        visited = []
        dx = remaining[xcol]-self.origin[0]
        dy = remaining[ycol]-self.origin[1]
        idx = (dx**2+dy**2).idxmin()
        current = remaining.loc[idx]
        visited.append(idx)
        remaining = remaining.drop(idx)
        while len(remaining):
            dx = remaining[xcol]-current[xcol]
            dy = remaining[ycol]-current[ycol]
            idx = (dx**2+dy**2).idxmin()
            current = remaining.loc[idx]
            visited.append(idx)
            remaining = remaining.drop(idx)
        return visited
    
    def process_field(
        self,
        image: np.ndarray = None,
        blob_dog_params: Dict = None,
        filter_params: Dict = None,
        fit_params: Dict = None
    ) -> pd.DataFrame:
        """
        Runs blob detection+filtering on given image. If None provided, snaps current PL image to use instead.
        Parameters
        ------------
            image: np.ndarry, Optional
                input PL image to process, snaps current if None
            blob_dog_params: dict)
                keys follow scikit-image `blob_dog()` arguments
            filter_params: dict
                keys follow `_apply_filters()` arguments
            fit_params: dict
                currently just {'roi_size': int} to define fitting ROI
        Returns
        ------------
        result: pd.DataFrame
            Pre-selected emitter IDs and fit info
        """
        self.home_position = self.stage.position
        self.imager.laser.off()
        # we use supplied image, or take current one if not provided
        if image is not None:
            self.home_image = image
        else:
            self.home_image = self.imager.snap_pl(preview=False, raw=True)

        # emitter detection+selection class configured with specified params
        detector = EmitterDetector(
            image=self.home_image,
            dog_params = blob_dog_params,
            filter_params = filter_params,
            fit_params = fit_params
        )
        
        all_blobs_df = detector.detect_candidates(image=self.home_image)
        emitters_df = detector.select_emitters(candidates_df=all_blobs_df)

        # assign visit order of selected emitters
        order = self._greedy_nn_order(emitters_df)
        df = emitters_df.iloc[order].copy().reset_index(drop=True)
        df['visit_idx'] = range(len(order))
        df = df.sort_values('visit_idx').reset_index(drop=True)
        self.emitters_df = df
        return df
    
    def _calculate_confidence(self, roi_requested:np.ndarray, roi_reached:np.ndarray, gamma:float=0.3, sigma1_scale:float=1.2, sigma2_scale:float=1.6) -> float:
        """ Matches reached ROI against Requested ROI and return max correlation after scaling to positive domain. """
        # intensity compression improved reliability
        roi_req = np.power(roi_requested, gamma)
        roi_reach = np.power(roi_reached, gamma)

        # hardcoded sigma scales for DoG, make parameters instead?
        psf_sigma = self._get_psf_sigma()
        sigma1 = psf_sigma*sigma1_scale
        sigma2 = sigma2_scale*sigma1
        roi_req_dog = dog(roi_req, sigma1, sigma2)
        roi_reach_dog = dog(roi_reach, sigma1, sigma2)

        # match reached ROI against requested ROI
        corr = match_template(roi_req_dog, roi_reach_dog, pad_input=True)
        max_corr = np.max(corr)
        confidence = (max_corr+1)/2
        return confidence

    def navigate_to_emitter(
        self,
        emitter_id: int = None,
        roi_template: np.ndarray = None,
        tolerance_px: float = 1,
        n_iters: int = 10,
        step_exposure: float = 50,
        laser_power: float = 0.5,
        debug: bool = False
    ) -> Dict:
        """
        Automatically navigate to specified emitter to within given pixel tolerance.
        Either provide:
            - emitter_id: extracts ROI from home_image, or
            - roi_template: precomputed ROI template (for saved emitters)
        Parameters
        ------------
        emitter_id: int
            ID number in emitters_df to visit
        roi_template: np.ndarray
            Existing emitter ROI to navigate to
        tolerance_px: float
            Acceptable navigation tolerance between fitted correlation peak and confocal position
        n_iters: int
            Maximum number of navigation iterations
        step_exposure: float
            Exposure time for PL image acquisition during navigation
        laser_power: float
            Power (in uW) to use for laser ROI acquisition (adjust for good SNR for PSF fitting)
        debug: bool
            Toggle plot and print outputs each iteration for navigation debugging

        Returns
        ------------
        result: {
            confidence: float
            roi_reached, roi_requested, roi_laser: np.ndarrays
            stage_x, stage_y, stage_z: floats
            dx, dy, distance_px: floats 
        }
        """
        # ensure laser if off before any cross correlation
        self.imager.laser.off()
        if roi_template is None:
            if emitter_id is None:
                raise ValueError('Either emitter_id or roi_template must be provided.')
            # extract ROI around target dot (ensure int) if no template provided
            row = self.emitters_df.loc[self.emitters_df.emitter_id == emitter_id].iloc[0]
            x, y = int(np.round(row.x)), int(np.round(row.y))
            roi_template = extract_roi(image=self.home_image, origin_xy=(x,y), roi_size=self._template_size)
        
        # initial correlation check to see if home position is required
        if self._current_image is None:
            self._current_image = self.imager.snap_pl(raw=True, preview=False, exposure_time=step_exposure)
        result = self._get_displacement(self._current_image, roi_template, self.origin, debug=False)
        max_corr = np.max(result['corr'])
        # print(max_corr)
        if max_corr < 0.75:
            if debug: print('Returning home')
            self.stage.position = self.home_position

        # Positions target ROI at the confocal spot
        result_dict = self._center_with_template(roi_template, tolerance_px, n_iters, exposure_time=step_exposure, debug=debug)

        # once positioned, acquire ROIs around confocal spot for validation
        pl_img = self.imager.snap_pl(raw=True, preview=False)
        laser_img = self.imager.snap_laser(raw=True, preview=False, power=laser_power)
        roi_reached = extract_roi(image=pl_img, roi_size=self._template_size, origin_xy=self.origin)
        roi_laser = extract_roi(image=laser_img, roi_size=self._template_size, origin_xy=self.origin)
        
        # Fit centered PSF (from weak laser) fit to calculate final alignment offset
        roi_size = 2*int(round(3*self._get_psf_sigma()*3))+1
        fit_roi = extract_roi(image=laser_img, origin_xy=self.origin, roi_size=roi_size)
        roi_origin = (self.origin[1]-roi_size//2, self.origin[0]-roi_size//2) # (y,x)
        fit_result = fit_gaussian2d_in_roi(fit_roi, use_weights=True, normalize_weights=False)
        new_x = fit_result.params['x0'].value+roi_origin[1]
        new_y = fit_result.params['y0'].value+roi_origin[0]
        dot_pos = (new_x, new_y)
        dx = dot_pos[0]-self.origin[0]
        dy = -(dot_pos[1]-self.origin[1]) # +y is downward in image

        # useful navigation info
        result_dict['confidence'] = self._calculate_confidence(roi_template, roi_reached, gamma=0.3)
        result_dict['roi_requested'] = roi_template
        result_dict['roi_reached'] = roi_reached
        result_dict['roi_laser'] = roi_laser
        result_dict['stage_x'] = self.stage.position[0]
        result_dict['stage_y'] = self.stage.position[1]
        result_dict['stage_z'] = self.stage.position[2]
        result_dict['dx'] = dx
        result_dict['dy'] = dy
        result_dict['distance_px'] = np.hypot(dx,dy)
        return result_dict
