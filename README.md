# Multimodal Labeling Tool

Desktop labeling application for breast imaging datasets (Mammography, Breast CT, and Breast US), built with PyQt5.

The tool is designed for manual annotation and quality assessment of medical images, with export to JSON/CSV and optional mask generation for downstream model training.

## Features

- Interactive GUI for labeling DICOM and image datasets
- Supports multiple modalities:
  - Mammography
  - Breast CT
  - Breast US
- Annotation domains include:
  - Diagnostics (lesion, calcification, density)
  - Quality (nipple, pectoralis muscle, parenchyma, IMF, folds)
  - Post-operative findings (clip, implant, surgery)
- Project/session management:
  - Start new project with setup wizard
  - Continue existing project from `settings.json`
- Automatic exports:
  - Per-image annotation JSON files
  - `selected_files.json` session state
  - CSV exports (Mammography/Breast CT)
  - Binary masks in project `masks/` folders
  - "Files for Revision" bundle for cases with notes

## Project Structure

- `main_window.py` - Main GUI application and runtime entry point
- `tutorial.py` - New project setup wizard
- `settings.py` - Project settings model + exception wrapper
- `diagnostics.py`, `quality.py`, `postop.py` - Annotation UI sections
- `mpl_canvas.py`, `mpl_canvas_us.py` - Image canvas and drawing interactions
- `util_widgets.py`, `utils.py`, `modes.py` - Shared helpers
- `*.ui` - Qt Designer UI layout files
- `test_annotations.py`, `test_us_annotations.py` - Legacy validation/visualization scripts
- Utility scripts (examples): dataset prep, conversion, filtering, merging, post-processing

## Requirements

- Python 3.9+ recommended
- OS with GUI support (this repo has mainly been used on Windows/macOS)
- Python packages listed in `requirements.txt`:
  - `PyQt5`
  - `pydicom`
  - `numpy`
  - `pandas`
  - `matplotlib`
  - `Pillow`
  - `mahotas`
  - `opencv-python`
  - `cast`

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

On Windows PowerShell, activate with:

```powershell
.venv\Scripts\Activate.ps1
```

## Run the App

From the repository root:

```bash
python main_window.py
```

You will see a start dialog:

- **New Project**: opens the setup wizard
- **Continue**: select an existing project folder containing `settings.json`

## Typical Workflow

1. Create/select a **project folder** (output location)
2. Select the **data folder** (input images/DICOMs)
3. Choose modality and evaluation options in the wizard
4. Label each image and mark selected cases
5. Save/advance through sessions
6. Continue later by reopening the same project folder

If `matching.xlsx` exists in the data folder, sessions are loaded by that mapping; otherwise files are read from the folder directly.

## Output Artifacts

Project output is written to your chosen project folder.

- `settings.json` - project configuration and current state
- `selected_files.json` - selected file list and session index
- `<image_stem>.json` - per-image annotation payload
- `<image_stem>.csv` - structured row export (Mammography/Breast CT)
- `masks/` - generated segmentation masks
  - Modality-dependent subfolders (for example `lesion/`, `calcification/`, `muscle_cc/`, `parenchyma/`, `clip/`, `surgery/`)
- `Files for Revision/` - copied image + annotation files when notes are present
- `errors.log` - exception log written by the global exception wrapper

## Notes About Utility Scripts

The repository includes many standalone scripts for dataset conversion, cleanup, statistics, and post-processing (for example `convert_labeled_dicom_2_png.py`, `filter_data.py`, `merge_csv.py`).

Most of these scripts contain hard-coded paths and were used for internal workflows. Review and adapt paths/config before running them.

## Troubleshooting

- **App starts but no files are available**
  - Confirm the selected data folder contains the expected extension (`.dcm` or `.jpg`)
- **Cannot continue a project**
  - Ensure the selected folder contains `settings.json`
- **Missing/partial exports**
  - Check `errors.log` for exceptions
  - Verify write permissions for the project folder
- **Package install issues**
  - Use a clean virtual environment and update `pip`

## Development Notes

- No formal automated test suite is currently configured.
- Existing `test_*.py` files are utility/inspection scripts rather than CI tests.
- If you add new features, consider introducing:
  - Reproducible sample data fixtures
  - Unit tests for data transforms/export logic
  - A lightweight smoke test for app startup
