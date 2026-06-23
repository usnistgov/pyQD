""" Various image processing helpers used for navigation. """

import numpy as np
from lmfit import Parameters, Model
from lmfit.model import ModelResult
from skimage.filters import gaussian
from typing import Tuple

def fit_gaussian2d_in_roi(image_roi, use_weights=False, normalize_weights=False) -> ModelResult:
    """ Fits 2D gaussian model using ROI centered on target PSF. """
    ny, nx = image_roi.shape
    y, x = np.indices(image_roi.shape)
    x_flat, y_flat, z_flat = x.ravel(), y.ravel(), image_roi.ravel()
    if use_weights:
        eps=1.0
        if normalize_weights:
            weights = 1/np.sqrt(z_flat/np.max(z_flat)+eps)
        else:
            weights = 1/np.sqrt(z_flat+eps)
    else:
        weights = np.ones_like(z_flat)

    # a simple rotated gaussian model with constant offset
    def gaussian2d_with_offset(x, y, A=1.0, x0=0.0, y0=0.0, sigma_x=2.0, sigma_y=1.0, theta=0.0, C=0.0):
        x_shift = x - x0
        y_shift = y - y0
        x_rot = np.cos(theta) * x_shift + np.sin(theta) * y_shift
        y_rot = -np.sin(theta) * x_shift + np.cos(theta) * y_shift
        exponent = -((x_rot**2) / (2 * sigma_x**2) +
                    (y_rot**2) / (2 * sigma_y**2))
        return A * np.exp(exponent) + C
    model = Model(gaussian2d_with_offset, independent_vars=['x','y'])
    # for sigma_y constraint expression to actually work must add parameters independently for proper registration
    params = Parameters()
    params.add('A', value=image_roi.max()-image_roi.min(), min=1e-6, max=1e5)
    params.add('x0', value=nx/2)
    params.add('y0', value=ny/2)
    params.add('sigma_x', value=2.5, min=1, max=nx/2)   # we can change this upper bound maybe
    params.add('r', value=0.5, min=0.0, max=1)
    params.add('sigma_y', expr='r * sigma_x')  # depends on 'r' and 'sigma_x' defined above
    params.add('theta', value=1e-1, min=0, max=np.pi)
    params.add('C', value=np.mean(image_roi), min=1e-6, max=np.max(image_roi))
    params.update_constraints()  # explicitly update expressions
    result = model.fit(z_flat, params, x=x_flat, y=y_flat, weights=weights)
    return result

def dog(image:np.ndarray, sigma1:float, sigma2:float) -> np.ndarray:
    """ Apply Difference of Gaussian (DoG) filter to image. """
    return gaussian(image, sigma1) - gaussian(image, sigma2)

# TODO: safety check for larger ROIs, must ensure slicing within image bounds
def extract_roi(image, origin_xy:Tuple[int, int], roi_size:int=201) -> np.ndarray:
    """ Extracts (roi_size, roi_size) shape ROI from input image centered on origin_xy. Ideally use an ODD shape. """
    x, y = origin_xy
    x, y = int(np.round(x)), int(np.round(y))
    if roi_size%2 == 0:
        roi = image[y-roi_size//2:y+roi_size//2, x-roi_size//2:x+roi_size//2]
    else:
        roi = image[y-roi_size//2:y+roi_size//2+1, x-roi_size//2:x+roi_size//2+1]
    return roi

def displacement_to_steps(dx:float, dy:float, amp:float, max_step:int=200, k_nominal=0.5) -> Tuple[int, int]:
    """  Converts calculated pixel (dx,dy) to (nx, ny) stage steps. """
    # linear scaling: nominal at amp=45?
    # 0.4 worked well for E107
    k_nominal = 0.4     # empirically determined, tuned to arrive quick but avoid oscillating around target
    
    # 0.6 test for E102, 0.4 for E107
    # k_nominal = 0.6
    k = k_nominal * (45/amp)
    k = max(k, 0.2)
    nx, ny = dx*k, dy*k
    # safety clip to avoid huge incorrectly calculated steps
    nx = int(np.round(np.clip(nx, -max_step, max_step)))
    ny = int(np.round(np.clip(ny, -max_step, max_step)))
    return nx, ny

def infer_marker_locations(origin_xy:Tuple[int,int], detected_markers:np.ndarray, dist_in_px:float=450) -> np.ndarray:
    """ Infer missing fiducial markers based on detected markers. """
    all_markers = detected_markers.tolist()
    if len(detected_markers) >= 4:
        return all_markers
    center_x, center_y = origin_xy
    # Assign detected markers to quadrants
    quadrants = {}
    for y, x in detected_markers:
        if x <= center_x and y <= center_y:
            quadrants[1] = (y, x)
        elif x > center_x and y <= center_y:
            quadrants[2] = (y, x)
        elif x > center_x and y > center_y:
            quadrants[3] = (y, x)
        else:
            quadrants[4] = (y, x)

    # Infer missing quadrants
    for q in [1, 2, 3, 4]:
        if q not in quadrants:
            if q == 1:
                # top-left
                if 2 in quadrants:  # same row, right column
                    y, x2 = quadrants[2]
                    inferred = (y, x2 - dist_in_px)
                elif 4 in quadrants:  # same column, bottom row
                    y2, x = quadrants[4]
                    inferred = (y2 - dist_in_px, x)
                else:
                    y, x = next(iter(quadrants.values()))
                    inferred = (y - dist_in_px, x - dist_in_px)
            elif q == 2:
                # top-right
                if 1 in quadrants:
                    y, x1 = quadrants[1]
                    inferred = (y, x1 + dist_in_px)
                elif 3 in quadrants:
                    y3, x = quadrants[3]
                    inferred = (y3 - dist_in_px, x)
                else:
                    y, x = next(iter(quadrants.values()))
                    inferred = (y - dist_in_px, x + dist_in_px)
            elif q == 3:
                # bottom-right
                if 4 in quadrants:
                    y, x4 = quadrants[4]
                    inferred = (y, x4 + dist_in_px)
                elif 2 in quadrants:
                    y2, x = quadrants[2]
                    inferred = (y2 + dist_in_px, x)
                else:
                    y, x = next(iter(quadrants.values()))
                    inferred = (y + dist_in_px, x + dist_in_px)
            elif q == 4:
                # bottom-left
                if 3 in quadrants:
                    y, x3 = quadrants[3]
                    inferred = (y, x3 - dist_in_px)
                elif 1 in quadrants:
                    y1, x = quadrants[1]
                    inferred = (y1 + dist_in_px, x)
                else:
                    y, x = next(iter(quadrants.values()))
                    inferred = (y + dist_in_px, x - dist_in_px)
            all_markers.append(inferred)
    return all_markers