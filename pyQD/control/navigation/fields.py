import time
import numpy as np
from pathlib import Path
from matplotlib import pyplot as plt

from skimage.exposure import rescale_intensity
from skimage.filters import sobel, laplace
from skimage.feature import match_template, peak_local_max

from .image_utils import displacement_to_steps, infer_marker_locations, dog
from ..imaging import ImagingController
from ..coordinates import CoordinateTransformer, ImageOrientation, StageOrientation
from ...hardware import StickSlipStageBase

from typing import Dict, Tuple, Literal


class FieldNavigator:
    """ Handles constructing grid of fields of view and navigating between them. """
    VALID_MODES = ['fiducial', 'bulk', 'membrane']
    def __init__(
        self,
        stage: StickSlipStageBase = None,
        imager: ImagingController = None,
        focus_exposure: int = 100,
        field_origin: Tuple[int, int] = None,
        max_step: int = 200,
        image_orientation: ImageOrientation = None,
        stage_orientation: StageOrientation = None,
        navigation_mode: str = None,
    ):
        self.stage = stage
        self.imager = imager
        self.field_coords = None
        w, h = self.imager.cam._shape
        self.origin = field_origin or (w//2, h//2)
        self.max_step = max_step
        self.home_image = None

        self._field_bounds = (0,0,w,h)
        self._image_orientation = image_orientation
        self._focus_exposure = focus_exposure
        self._template = None
        self._current_image = None
        self._current_field = None
        self._home_position = None
        self._px_to_step = None

        # tells navigator how to perform the stepping
        self.mode = navigation_mode
        if stage_orientation is None or image_orientation is None:
            raise ValueError(
                "FieldNavigator requires image and stage orientation. Default transforms are avoided to prevent incorrect stage motion."
            )
        self.transformer = CoordinateTransformer.from_orientation(
            image=image_orientation,
            stage=stage_orientation
        )

    @property
    def mode(self):
        return self._mode
    @mode.setter
    def mode(self, mode:str):
        if mode not in self.VALID_MODES:
            raise ValueError(f"Invalid navigation mode: {mode}")
        self._mode = mode

    @property
    def template(self):
        return self._template
    @template.setter
    def template(self, template):
        self._template = template

    @property
    def field(self):
        """ Current field name """
        return self._current_field

    @property
    def position(self):
        """ Current stage position (x,y,z) """
        return self.stage.position

    @property
    def home_position(self):
        """ Field home position """
        return self._home_position
    @home_position.setter
    def home_position(self, position):
        self._home_position = position

    @property
    def field_bounds(self):
        """ Field boundaries (xmin, ymin, xmax, ymax)"""
        if self._field_bounds is not None:
            return self._field_bounds
        else:
            raise ValueError("Field bounds not set yet")
    @field_bounds.setter
    def field_bounds(self, bounds):
        self._field_bounds=bounds

    def set_step_scale(self, k=0.5):
        self._px_to_step = 0.5

    def bounds_from_fraction(self, margin_frac:float) -> Tuple[int, int, int, int]:
        """ Computes bounds based on fraction of image size. """
        h, w = self.imager.cam._shape
        mx = int(margin_frac*w)
        my = int(margin_frac*h)
        return (mx, my, w-mx, h-my)

    def _step_to_field(self, field:str):
        """ Performs coarse initial movement to specified field. Must have internal field coordinate dict set. """
        for ax in ['x', 'y']:
            self.stage.set_amplitude(ax, 60)
            self.stage.set_frequency(ax, 250)
        self.stage.position = self.field_coords[field]
        self._current_field = field

    def _update_field_bounds(self, peaks:np.ndarray, margin_px:int=0):
        """ Automatically updates field bounds using detected fiducials. """
        if self.mode == 'fiducial':
            ymin = peaks[:,0].min()+margin_px
            ymax = peaks[:,0].max()-margin_px
            xmin = peaks[:,1].min()+margin_px
            xmax = peaks[:,1].max()-margin_px
            self.field_bounds = (xmin, ymin, xmax, ymax)
        else:
            return

    def _center_with_template(self, tolerance_px:float=5, n_iters:int=5, exposure_time:float=100) -> Dict:
        """
        Performs fine centering of field via template matching.
        Can be used with ['fiducial', 'membrane'] modes

        Returns:
            {
                "distance_px": float,
                "iterations": int,
                "converged": bool
            }
        """
        if self._current_image is None:
            self._current_image = self.imager.snap_vis(raw=True, exposure_time=exposure_time)
        dist_px = np.inf
        for i in range(n_iters):
            self._current_image = self.imager.snap_vis(raw=True, exposure_time=exposure_time)
            results_dict = self._get_displacement(self._current_image, self.template, self.origin)
            dx, dy = results_dict['dx'], results_dict['dy']
            dx_stage, dy_stage = self.transformer.image_px_to_stage_delta(dx, dy)
            dist_px = np.hypot(dx, dy)
            # we update this iteratively to ensure "good" fiducial-defined field_bounds
            self._update_field_bounds(peaks=results_dict['peaks'])
            if dist_px <= tolerance_px:
                return {
                    "distance_px": dist_px,
                    "iterations": i + 1,
                    "converged": True,
                }
            V, f = self.stage.set_speed_by_pixel_displacement(dx=dx, dy=dy)
            nx, ny = displacement_to_steps(dx_stage, dy_stage, amp=V, max_step=self.max_step)
            if nx==0 and ny==0:
                break
            self.stage.step(axis="x", n=nx)
            self.stage.step(axis="y", n=ny)
        return {
            "distance_px": dist_px,
            "iterations": n_iters,
            "converged": False,
        }

    # TODO: we should compute weighted centroid(s) here instead of maxima (as changed in the emitter navigation)
    def _get_displacement(self, image:np.ndarray, template:np.ndarray, origin:Tuple[int,int]) -> Dict:
        """ Calculates displacment (in pixels) between field origin (x,y) and result of match_template. """
        self._current_image = image
        # image = rescale_intensity(image, out_range='uint16').astype('uint16')
        # applying dog filter here too helped with etch-region navigation
        sigma1 = 2.5*1.3
        sigma2 = 1.6*sigma1
        image = dog(image, sigma1=sigma1, sigma2=sigma2)
        template = dog(template, sigma1=sigma1, sigma2=sigma2)
        corr = match_template(
            image,
            template,
            pad_input=True,
        )
        # Look for 4 detected corners in 'fiducial' mode
        if self.mode == 'fiducial':
            peaks = peak_local_max(corr, min_distance=50, threshold_rel=0.75)
            all_found = len(peaks) == 4
            # print(len(peaks))
            
            if len(peaks) > 0 and not all_found:
                peaks = peaks
                inferred = infer_marker_locations(detected_markers=peaks, origin_xy=origin, dist_in_px=450)
                # inferred = self._infer_marker_locations(peaks)
                peaks = np.append(peaks, inferred, axis=0)
            elif len(peaks) == 0:
                return {"dx": 1024, "dy": 1024, "distance": 1024, "all_found": False}
            peaks = np.unique(peaks, axis=0)
            field_center = (np.mean(peaks[:,1]), np.mean(peaks[:,0]))
        
        # otherwise, some generic template (e.g., membrane/device to center) using single peak
        elif self.mode == 'membrane':
            peak = np.argmax(corr)
            peak_y, peak_x = np.unravel_index(peak, corr.shape)
            field_center = (peak_x, peak_y)
            all_found = False
            peaks = np.array([peak])

        # computed field center to field origin
        dx = field_center[0]-origin[0]
        dy = -(field_center[1]-origin[1]) # +y is upward in image
        distance = np.hypot(dx,dy)
        return {"dx": dx, "dy": dy, "distance": distance, "all_found": all_found, "peaks": peaks, "corr": corr}

    def autofocus(
        self,
        Dz: float = 4.0,
        step_size: float = 0.5,
        save_dir: Path|str = None,
        amplitude: int = 60,
        metric: str = 'sobel',
        lighting: str = 'vis',
        exposure_time: float = 100,
        plot: bool = False,
        delay_s: float = 0.0
    ) -> Tuple[float, np.array, np.array]:
        """
        Computes edge-detection-based focus score during z-stage scan and sets stage to near-best focus

        Parameters:
            Dz: float
                +/- range to scan across from current z position
            step_size: float
                step size (in microns) to take each iteration
            save_dir: Path|str, Optional
                if given, saves debug plots to directory
            amplitude: int
                z stage amplitude
            metric: str ['sobel', 'laplace']
                edge detection scheme to use in score calculation
            lighting: str ['pl', 'vis']
                illumination to use during scan
            exposure_time: float
                exposure time (in ms) to use each iteration
            plot: bool
                if True, displays final plot with scan results

        Returns:
            (best_z, score_history, z_history)
        """
        self.stage.set_amplitude('z', amplitude)
        z0 = self.position[-1]
        zmin, zmax = z0-Dz, z0+Dz
        scores = []
        images = []
        best_score = -np.inf
        best_z = z0
        nsteps = int((zmax-zmin)/step_size)+1
        z_vals = [zmin+i*step_size for i in range(nsteps)]

        # is a sleep delay required here for stage settle?
        for i,z in enumerate(z_vals):
            self.stage.z.go_to(z)
            time.sleep(delay_s)
            if lighting=='vis':
                img = self.imager.snap_vis(raw=True, exposure_time=exposure_time)
            elif lighting=='pl':
                img = self.imager.snap_pl(raw=True, exposure_time=exposure_time)
            images.append(img)
            if metric == 'sobel':
                edges = sobel(img)
                score = (np.sum(edges)**2)#/edges.size
            elif metric == 'laplace':
                score = laplace(img).var()
            else:
                raise NotImplementedError(f"Metric '{metric} not implemented")
            scores.append(score)
            if score > best_score:
                best_score = score
                best_z = z
        # after scan, move to zmin --> best_z to avoid hysteresis
        self.stage.z.go_to(zmin)
        self.stage.z.go_to(best_z)
        time.sleep(0.1)


        # TODO: implement saving results using existing save_img from automation?
        if save_dir is not None:
            from skimage import io
            save_dir = Path(save_dir)
            save_dir.mkdir(exist_ok=True, parents=True)
            for i,img in enumerate(images):
                io.imsave(save_dir/f"image_{i}.tif", img, check_contrast=False)

        if plot:
            fig, ax = plt.subplots(1,1,figsize=(6,4))
            l1, = ax.plot(scores, ls='-', marker='.', color='b', label='score')
            ax2 = ax.twinx()
            l2, = ax2.plot(z_vals, ls='-', marker='.', color='r', label='z')
            handles = [l1, l2]
            labels = [h.get_label() for h in handles]
            ax.set_xlabel('iteration')
            ax.set_ylabel('Focus Score')
            ax2.set_ylabel('Z position (um)')
            ax.grid(True, axis='x')
            ax2.grid(True, axis='both')
            ax.legend(handles, labels, loc='best')

            if save_dir is not None:
                plt.savefig(save_dir/'autofocus_scores.png', bbox_inches='tight')
        return best_z, np.array(scores), np.array(z_vals)

    # TODO: add debug option
    def navigate_to_field(
        self,
        field: str,
        center_kwargs: Dict = None,
        autofocus_kwargs: Dict = None,
        autofocus: bool = True,
        update_field: bool = False,
        mode: Literal['bulk', 'fiducial', 'membrane'] = None,
        bpf: str = None
    ) -> Dict:
        """
        Perform fully automatic motion to target field with optional auto-focus

        Parameters:
            field: str
                field name from internal coordinate dict to navigate to
            center_kwargs: dict
                keys follow `_center_with_template()` arguments
            autofocus_kwargs: dict
                keys follow `autofocus()` arguments
            autofocus: bool
                Wheter or not to perform autofocus
            update_field: bool
                Whethere or not to update field coordinate dict after navigation
            mode: str
                Navigation mode ['bulk', 'fiducial', 'membrane']
            bpf: str
                A specific BPF to use during navigation

        Returns:
            dict = {
                stage_x, stage_y, stage_z, distance_px: floats
                iterations: int
                converged: bool
            }
        """
        mode = mode or self.mode
        self._step_to_field(field)

        # allows template matching if certain bpfs have poor vis contrast
        if bpf is not None:
            self.imager.set_bandpass(bpf)
        # fine centering for supported modes
        if mode in ['fiducial', 'membrane']:
            final_result = self._center_with_template(**center_kwargs)

        # optional autofocus with appropriate illumination
        if autofocus:
            lighting = 'vis' if mode=='fiducial' else 'pl'
            self.autofocus(**autofocus_kwargs, lighting=lighting)
        
        # if focused, quick re-center in case x/y shifted
        if mode in ['fiducial', 'membrane'] and autofocus:
            final_result2 = self._center_with_template(**center_kwargs)
            final_result['iterations'] += final_result2['iterations']
        else:
            final_result = {'distance_px':None, 'iterations': 0, 'converged': False}
        
        if update_field:
            self.field_coords[field] = self.position

        self.home_position = self.position
        final_result['stage_x'] = self.stage.position[0]
        final_result['stage_y'] = self.stage.position[1]
        final_result['stage_z'] = self.stage.position[2]
        return final_result

    # TODO: make sure this considers stage/image orientation!!
    def create_grid_fields(
        self,
        corner1: Tuple,
        corner2: Tuple,
        corner3: Tuple,
        nx: int = None,
        ny: int = None,
        spacing_um: float = None,
        naming = 'rc'
    ) -> Dict:
        """
        Create a rectangular grid of stage coordinates from 3 corners.

        Parameters
            corner1, corner2, corner3 : tuple
                Stage positions (x,y,z) for the sample corners.
            nx, ny : int, optional
                Number of fields along row (x) and column (y) directions.
            spacing_um : float, optional
                Physical spacing between fields. If given, overrides nx, ny.

        Returns:
            dict: {<field_name>: (x,y,z)}
        """
        corner1, corner2, corner3 = map(np.array, (corner1, corner2, corner3))
        vec_row = corner2 - corner1
        vec_col = corner3 - corner1
        length_row = np.linalg.norm(vec_row[:2])
        length_col = np.linalg.norm(vec_col[:2])

        # Determine grid dimensions
        if spacing_um is not None:
            nx = int(np.round(length_row / spacing_um)) + 1
            ny = int(np.round(length_col / spacing_um)) + 1
        elif nx is None or ny is None:
            raise ValueError("Must provide either spacing_um or both nx and ny")

        # Unit vectors for each step
        step_row = vec_row / (nx - 1) if nx > 1 else np.zeros_like(vec_row)
        step_col = vec_col / (ny - 1) if ny > 1 else np.zeros_like(vec_col)

        # Compute plane coefficients z = a*x + b*y + c
        A = np.array([
            [corner1[0], corner1[1], 1],
            [corner2[0], corner2[1], 1],
            [corner3[0], corner3[1], 1],
        ])
        b_vec = np.array([corner1[2], corner2[2], corner3[2]])
        a, b_, c = np.linalg.solve(A, b_vec)
        # Compute tilt angles
        theta_x = np.rad2deg(np.arctan(a))
        theta_y = np.rad2deg(np.arctan(b_))
        theta_total = np.rad2deg(np.arctan(np.sqrt(a**2 + b_**2)))

        # assign labelling scheme
        if naming=='rc':
            label_fn = lambda i,j: f"R{i}C{j}"
        elif naming=='xy':
            label_fn = lambda i,j: f"X{i}Y{j}"
        elif naming=='excel':
            # excel format, letter=col, number=row
            label_fn = lambda i,j: f"{chr(ord('A')+j)}{i}" # start at 0

        # create coordinate dictionary
        field_coords = {}
        for i in range(nx):
            for j in range(ny):
                pos = corner1 + i*step_row + j*step_col
                field_coords[label_fn(i,j)] = tuple([float(val) for val in pos])
        return field_coords, (float(theta_x), float(theta_y), float(theta_total))
