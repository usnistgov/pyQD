# pyQD

## Description
A Python package for laboratory instrument control to perform automated localization and spectroscopy of quantum emitters. A complimentary data analysis package can be found here: https://github.com/usnistgov/QEPKit.

## Disclaimer
This software was developed at the National Institute of Standards and Technology by employees of the Federal Government in the course of their official duties. Pursuant to title 17 Section 105 of the United States Code this software is not subject to copyright protection and is in the public domain. 

NIST assumes no responsibility whatsoever for its use by other parties, and makes no guarantees, expressed or implied, about its quality, reliability, or any other characteristic. We would appreciate acknowledgement if the software is used.

The mention of specific commercial products or organizations does not imply endorsement by the National Institute of Standards and Technology (NIST).

## Status: Maintenance Mode
This repository is primarily a snapshot of the software used for the associated publication. It is in maintenance mode, meaning it is not under active development for new features, but occasional updates or critical bug fixes may be pushed intermittently.

## Installation & Usage

This repository is intended to serve as a template, reference, and guide for implementing and operating automated experiments. It is structured for users to integrate their own hardware backends rather than functioning as a "plug-and-play" Python package.

An example tutorial notebook is provided in `docs/` to demonstrate typical operation. Explicit installation instructions are intentionally omitted, as hardware-specific dependencies and instrument drivers vary by lab setup and may conflict across environments.

## Citation

If you use or modify this software in your research, please cite the following paper:

> Eshbaugh, W., Chanana, A., Perez, E., et al. Automated vector-scanning spectroscopy for large-scale characterization of single quantum emitters. *Optica*, 13(12), 2540–2548. (2026). https://doi.org/10.1364/OPTICA.609587

```bibtex
@article{eshbaugh_automated_2026,
  title   = {Automated vector-scanning spectroscopy for large-scale characterization of single quantum emitters},
  author  = {Eshbaugh, William and Chanana, Ashish and Perez, Edgar and Song, Junyeob and Copeland, Craig R. and Al Ghadani, Sulaiman and McBride, Daniel and Siwakoti, Prasiddha and Volpato, Maria Carolina and Rastelli, Armando and Covre da Silva, Saimon Filipe and Segovia-Dominguez, Ignacio and Addamane, Sadhvikas and Srinivasan, Kartik and Flagg, Edward B. and Davanco, Marcelo},
  journal = {Optica},
  volume  = {13},
  number  = {12},
  pages   = {2540--2548},
  year    = {2026},
  issn    = {2334-2536},
  doi     = {10.1364/OPTICA.609587}
}
```

## Contact
* **PI:** Kartik Srinivasan (kartik.srinivasan@nist.gov)
* **Primary Developer:** Will Eshbaugh (william.eshbaugh@nist.gov | wge00001@mix.wvu.edu)
