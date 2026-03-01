import numpy as np
import csv
import re
import mahotas
from PIL import Image, ImageDraw
import PIL
from os.path import abspath, exists, isdir, join, basename
from os import makedirs, listdir, rename, remove
import shutil
import cv2
import pydicom
import matplotlib.pyplot as plt
from typing import cast
import json
import pandas as pd
import math
from settings import handle_exceptions

def find_highest_lowest_point_indices(points, except_point):
    highest_index = None
    lowest_index = None

    for i, point in enumerate(points):
        if not point == except_point:
            if highest_index is None or point[1] < points[highest_index][1]:
                highest_index = i
            if lowest_index is None or point[1] > points[lowest_index][1]:
                lowest_index = i

    return highest_index, lowest_index


def binary_mask_from_contour(coords, width, height):

    polygon = [tuple(x) for x in coords]

    img = Image.new('L', (width, height), 0)
    ImageDraw.Draw(img).polygon(polygon, outline=1, fill=1)
    mask = np.array(img)
    return mask


def match_dicom_files(data_folder):
    file_name = []
    study_id = []

    for file in [x for x in listdir(data_folder) if x.endswith(".dcm")]:
        file_name.append(file)
        ds = pydicom.dcmread(join(data_folder, file))
        study_id.append(ds.StudyInstanceUID)

    session_nb = np.zeros(len(study_id))
    for i, elem in enumerate(set(study_id)):
        all_ind = (list_duplicates_of(study_id, elem))
        for ind in all_ind:
            session_nb[ind] = int(i)

    session_nb, file_name = zip(*sorted(zip(session_nb, file_name)))
    session_nb = np.array(session_nb)
    file_name = np.array(file_name)

    df = pd.DataFrame()
    df["file"] = file_name
    df["session_nb"] = session_nb

    filepath = join(data_folder, 'matching.xlsx')
    df.to_excel(filepath, index=False)


def apply_windowing(arr: "np.ndarray", ds: "np.ndarray", index: int = 0) -> "np.ndarray":
    """Apply a windowing operation to `arr`.
    .. versionadded:: 2.1
    Parameters
    ----------
    arr : numpy.ndarray
        The :class:`~numpy.ndarray` to apply the windowing operation to.
    ds : dataset.Dataset
        A dataset containing a :dcm:`VOI LUT Module<part03/sect_C.11.2.html>`.
        If (0028,1050) *Window Center* and (0028,1051) *Window Width* are
        present then returns an array of ``np.float64``, otherwise `arr` will
        be returned unchanged.
    index : int, optional
        When the VOI LUT Module contains multiple alternative views, this is
        the index of the view to return (default ``0``).
    Returns
    -------
    numpy.ndarray
        An array with applied windowing operation.
    Notes
    -----
    When the dataset requires a modality LUT or rescale operation as part of
    the Modality LUT module then that must be applied before any windowing
    operation.
    See Also
    --------
    :func:`~pydicom.pixel_data_handlers.util.apply_modality_lut`
    :func:`~pydicom.pixel_data_handlers.util.apply_voi`
    References
    ----------
    * DICOM Standard, Part 3, :dcm:`Annex C.11.2
      <part03/sect_C.11.html#sect_C.11.2>`
    * DICOM Standard, Part 3, :dcm:`Annex C.8.11.3.1.5
      <part03/sect_C.8.11.3.html#sect_C.8.11.3.1.5>`
    * DICOM Standard, Part 4, :dcm:`Annex N.2.1.1
      <part04/sect_N.2.html#sect_N.2.1.1>`
    """

    if "WindowCenter" in ds and "WindowWidth" in ds:
        windowCenter = ds['WindowCenter']
        windowWidth = ds['WindowWidth']
    else:
        try:
            windowCenter = ds.SharedFunctionalGroupsSequence[0].FrameVOILUTSequence[0]['WindowCenter']
            windowWidth = ds.SharedFunctionalGroupsSequence[0].FrameVOILUTSequence[0]['WindowWidth']
        except:
            return arr

    if ds.PhotometricInterpretation not in ['MONOCHROME1', 'MONOCHROME2']:
        raise ValueError(
            "When performing a windowing operation only 'MONOCHROME1' and "
            "'MONOCHROME2' are allowed for (0028,0004) Photometric "
            "Interpretation"
        )

    # May be LINEAR (default), LINEAR_EXACT, SIGMOID or not present, VM 1
    voi_func = cast(str, getattr(ds, 'VOILUTFunction', 'LINEAR')).upper()
    # VR DS, VM 1-n
    elem = windowCenter
    center = elem.value[index] if elem.VM > 1 else elem.value
    elem = windowWidth
    width = elem.value[index] if elem.VM > 1 else elem.value

    # The output range depends on whether or not a modality LUT or rescale
    #   operation has been applied
    if 'ModalityLUTSequence' in ds:
        # Unsigned - see PS3.3 C.11.1.1.1
        y_min = 0
        bit_depth = ds.ModalityLUTSequence[0].LUTDescriptor[2]
        y_max = 2**bit_depth - 1
    elif ds.PixelRepresentation == 0:
        # Unsigned
        y_min = 0
        y_max = 2**ds.BitsStored - 1
    else:
        # Signed
        y_min = -2**(ds.BitsStored - 1)
        y_max = 2**(ds.BitsStored - 1) - 1

    slope = ds.get('RescaleSlope', None)
    intercept = ds.get('RescaleIntercept', None)

    if slope is not None and intercept is not None:
        # Otherwise its the actual data range
        y_min = y_min * ds.RescaleSlope + ds.RescaleIntercept
        y_max = y_max * ds.RescaleSlope + ds.RescaleIntercept

    y_range = y_max - y_min
    arr = arr.astype('float64')

    if voi_func in ['LINEAR', 'LINEAR_EXACT']:
        # PS3.3 C.11.2.1.2.1 and C.11.2.1.3.2
        if voi_func == 'LINEAR':
            if width < 1:
                raise ValueError(
                    "The (0028,1051) Window Width must be greater than or "
                    "equal to 1 for a 'LINEAR' windowing operation"
                )
            center -= 0.5
            width -= 1
        elif width <= 0:
            raise ValueError(
                "The (0028,1051) Window Width must be greater than 0 "
                "for a 'LINEAR_EXACT' windowing operation"
            )

        below = arr <= (center - width / 2)
        above = arr > (center + width / 2)
        between = np.logical_and(~below, ~above)

        arr[below] = y_min
        arr[above] = y_max
        if between.any():
            arr[between] = (
                ((arr[between] - center) / width + 0.5) * y_range + y_min
            )
    elif voi_func == 'SIGMOID':
        # PS3.3 C.11.2.1.3.1
        if width <= 0:
            raise ValueError(
                "The (0028,1051) Window Width must be greater than 0 "
                "for a 'SIGMOID' windowing operation"
            )

        arr = y_range / (1 + np.exp(-4 * (arr - center) / width)) + y_min
    else:
        print("Unsupported (0028,1056) VOI LUT Function value ")

        # raise ValueError("Unsupported (0028,1056) VOI LUT Function value ")

    return arr

def get_modality(filename):
        dcm = pydicom.read_file(filename)
        try:
            study_description = dcm.StudyDescription
            print(study_description)
        except:
            study_description = ""
        try: 
            protocol_name = dcm.ProtocolName
        except:
            protocol_name = ''
        try:
            is_tomo = True if "recon" in study_description.lower() or 'tomo' in study_description.lower() or 'tomo' in protocol_name.lower() else False
        except:
            print(study_description)
            if study_description[0] == 'SCR Screening B':
                return ''
            else:
                return 'mammo'
        if is_tomo:
            return 'tomo'
        else:
            return 'mammo'

def normalize(img):
    if np.max(img) == 0:
        return img

    minval = np.min(img[np.nonzero(img)])
    maxval = np.max(img[np.nonzero(img)])
    
    img = (img - minval) / (maxval - minval)
    img[img < 0] = 0

    return img


def process_calc_masks(calc_annotations, clip_mask, ds, vessel=False, magnification=False):
    # load dicom
    # apply windowing
    #print(ds)
    pixel_array_numpy = ds.pixel_array
    dcm_windowed = apply_windowing(pixel_array_numpy, ds)
    dcm_windowed = dcm_windowed / np.max(dcm_windowed) * 255.0

    # create masks
    label_sus = np.zeros([dcm_windowed.shape[0], dcm_windowed.shape[1]])
    label_ben = np.zeros([dcm_windowed.shape[0], dcm_windowed.shape[1]])


    if vessel:
        label_vessel = np.zeros([dcm_windowed.shape[0], dcm_windowed.shape[1]])

    #loop over all calcs per image
    for i, calc in enumerate(calc_annotations):

        # extract class and location
        location = calc['location']
        birads_class = calc['birads_class']
        attributes = calc['attributes']
        if not location:
            print("location missing")
            if vessel:
                return label_ben * 255, label_sus * 255, label_vessel * 255
            else:
                return label_ben * 255, label_sus * 255

        mask = np.zeros([dcm_windowed.shape[0], dcm_windowed.shape[1]])
        if len(location) < 2:
            # --- point label ---

            # threshold for points must be smaller
            thresh = 0.1

            x = np.array(float(location[0][0])) * dcm_windowed.shape[1]
            y = np.array(float(location[0][1])) * dcm_windowed.shape[0]

            if magnification:
                scale = 0.02
            else:
                scale = 0.005
            y_min = int(y - dcm_windowed.shape[0] * scale)
            y_max = int(y + dcm_windowed.shape[0] * scale)
            x_min = int(x - dcm_windowed.shape[1] * scale)
            x_max = int(x + dcm_windowed.shape[1] * scale)


            if y_min < 0:
                y_min = 0
            if y_max > dcm_windowed.shape[0]:
                y_max = dcm_windowed.shape[0]

            if x_min < 0:
                x_min = 0
            if x_max > dcm_windowed.shape[1]:
                x_max = dcm_windowed.shape[1]


            mask[y_min:y_max, x_min:x_max] = 1.0


        else:
            # --- polygon label ---
            thresh = 0.3

            xs, ys = zip(*location)
            xs = [int(x * dcm_windowed.shape[1]) for x in xs]
            ys = [int(y * dcm_windowed.shape[0]) for y in ys]

            polygon = zip(xs, ys)

            mask_pol = binary_mask_from_contour(polygon, dcm_windowed.shape[1], dcm_windowed.shape[0])
            mask[mask_pol > 0] = 1

        # if clips in polygon area, remove clips from processed polygon
        if exists(clip_mask):
            clip_mask_img = np.asarray(PIL.Image.open(clip_mask).convert('L'))
            mask[clip_mask_img > 0] = 0

        a = normalize(((dcm_windowed / np.max(dcm_windowed)) * mask) ** 4)

        if np.max(a) == 0:
            a = mask

        super_threshold_indices = a > thresh
        super_threshold_indices2 = a <= thresh
        a[super_threshold_indices] = 1
        a[super_threshold_indices2] = 0

        if vessel:
            if attributes['Vaskulär']:
                label_vessel += a
            else:
                if birads_class in ['2', '3']:
                    label_ben += a
                elif birads_class in ['4', '4a', '4b', '4c', '5']:
                    label_sus += a
        else:
            if birads_class in ['2', '3']:
                    label_ben += a
            elif birads_class in ['4', '4a', '4b', '4c', '5']:
                    label_sus += a

    if vessel:
        return label_ben * 255, label_sus * 255, label_vessel * 255
    else:
        return label_ben * 255, label_sus * 255

def remove_sensitive_tags(data):
    keys = ["patient_name", "birth_date", "patient_ID","accession_number", "study_date", "study_description",
            "patient_sex", "modality", "manufacturer", "pregnancy_status", "additional_patient_history",
            "institution_name", "institution_address", "manufacturers_model_name", "device_serial_number", "distance_source_to_detector",
            "distance_source_to_patient", "exposure_time", "X_ray_tube_current", "exposure", "organ_dose", "pixel_spacing"]

    for key in keys:
        try:
            data['info']['dicom_information'].pop(key)
        except:
            pass

    return data


def process_clips(clip_annotations, ds, magnification=False):
    # load dicom
    # apply windowing
    pixel_array_numpy = ds.pixel_array
    dcm_windowed = apply_windowing(pixel_array_numpy, ds)
    dcm_windowed = dcm_windowed / np.max(dcm_windowed) * 255.0

    # create masks
    clip_mask = np.zeros([dcm_windowed.shape[0], dcm_windowed.shape[1]])

    #loop over all clips per image
    for clip in clip_annotations:

        # extract class and location
        location = clip['location']

        if magnification:
            scale = 0.05
        else:
            scale = 0.005

            x = np.array(float(location[0][0])) * dcm_windowed.shape[1]
            y = np.array(float(location[0][1])) * dcm_windowed.shape[0]
            mask = np.zeros([dcm_windowed.shape[0], dcm_windowed.shape[1]])



        y_min = int(y - dcm_windowed.shape[0] * scale)
        y_max = int(y + dcm_windowed.shape[0] * scale)
        x_min = int(x - dcm_windowed.shape[1] * scale)
        x_max = int(x + dcm_windowed.shape[1] * scale)


        if y_min < 0:
            y_min = 0
        if y_max > dcm_windowed.shape[0]:
            y_max = dcm_windowed.shape[0]

        if x_min < 0:
            x_min = 0
        if x_max > dcm_windowed.shape[1]:
            x_max = dcm_windowed.shape[1]


            mask[y_min:y_max, x_min:x_max] = 1.0

    return mask * 255

def find_nearest_point_index(points, target):
    min_distance = float('inf')  # Initialize with a large value
    nearest_index = -1  # Initialize with an invalid index

    for i, point in enumerate(points):
        distance = math.dist(point, target)
        if distance < min_distance:
            min_distance = distance
            nearest_index = i

    return nearest_index

def convert_file(dcm_file_path, jpg_file_path):
    try:
        ds = pydicom.read_file(dcm_file_path)
    except:
        return
    try:
        img = ds.pixel_array  # get image array
    except:
        return
    scaled_image = (np.maximum(img, 0) / img.max()) * 255.0

    scaled_image = np.uint8(scaled_image)

    final_image = Image.fromarray(scaled_image)
    try:
        if "inverse" in ds.PresentationLUTShape.lower():
            final_image = PIL.ImageOps.invert(final_image)
    except:
        pass

    final_image.save(jpg_file_path)

def apply_windowing(arr: "np.ndarray", ds: "Dataset", index: int = 0) -> "np.ndarray":
    """Apply a windowing operation to `arr`.
    .. versionadded:: 2.1
    Parameters
    ----------
    arr : numpy.ndarray
        The :class:`~numpy.ndarray` to apply the windowing operation to.
    ds : dataset.Dataset
        A dataset containing a :dcm:`VOI LUT Module<part03/sect_C.11.2.html>`.
        If (0028,1050) *Window Center* and (0028,1051) *Window Width* are
        present then returns an array of ``np.float64``, otherwise `arr` will
        be returned unchanged.
    index : int, optional
        When the VOI LUT Module contains multiple alternative views, this is
        the index of the view to return (default ``0``).
    Returns
    -------
    numpy.ndarray
        An array with applied windowing operation.
    Notes
    -----
    When the dataset requires a modality LUT or rescale operation as part of
    the Modality LUT module then that must be applied before any windowing
    operation.
    See Also
    --------
    :func:`~pydicom.pixel_data_handlers.util.apply_modality_lut`
    :func:`~pydicom.pixel_data_handlers.util.apply_voi`
    References
    ----------
    * DICOM Standard, Part 3, :dcm:`Annex C.11.2
    <part03/sect_C.11.html#sect_C.11.2>`
    * DICOM Standard, Part 3, :dcm:`Annex C.8.11.3.1.5
    <part03/sect_C.8.11.3.html#sect_C.8.11.3.1.5>`
    * DICOM Standard, Part 4, :dcm:`Annex N.2.1.1
    <part04/sect_N.2.html#sect_N.2.1.1>`
    """
    if "WindowCenter" in ds and "WindowWidth" in ds:
        windowCenter = ds['WindowCenter']
        windowWidth = ds['WindowWidth']
    else:
        try:
            windowCenter = ds.SharedFunctionalGroupsSequence[0].FrameVOILUTSequence[0]['WindowCenter']
            windowWidth = ds.SharedFunctionalGroupsSequence[0].FrameVOILUTSequence[0]['WindowWidth']
        except:
            return arr
    if ds.PhotometricInterpretation not in ['MONOCHROME1', 'MONOCHROME2']:
        raise ValueError(
            "When performing a windowing operation only 'MONOCHROME1' and "
            "'MONOCHROME2' are allowed for (0028,0004) Photometric "
            "Interpretation"
        )
    # May be LINEAR (default), LINEAR_EXACT, SIGMOID or not present, VM 1
    voi_func = cast(str, getattr(ds, 'VOILUTFunction', 'LINEAR')).upper()
    # VR DS, VM 1-n
    elem = windowCenter
    center = elem.value[index] if elem.VM > 1 else elem.value
    elem = windowWidth
    width = elem.value[index] if elem.VM > 1 else elem.value
    # The output range depends on whether or not a modality LUT or rescale
    #   operation has been applied
    if 'ModalityLUTSequence' in ds:
        # Unsigned - see PS3.3 C.11.1.1.1
        y_min = 0
        bit_depth = ds.ModalityLUTSequence[0].LUTDescriptor[2]
        y_max = 2 ** bit_depth - 1
    elif ds.PixelRepresentation == 0:
        # Unsigned
        y_min = 0
        y_max = 2 ** ds.BitsStored - 1
    else:
        # Signed
        y_min = -2 ** (ds.BitsStored - 1)
        y_max = 2 ** (ds.BitsStored - 1) - 1
    slope = ds.get('RescaleSlope', None)
    intercept = ds.get('RescaleIntercept', None)
    if slope is not None and intercept is not None:
        # Otherwise its the actual data range
        y_min = y_min * ds.RescaleSlope + ds.RescaleIntercept
        y_max = y_max * ds.RescaleSlope + ds.RescaleIntercept
    y_range = y_max - y_min
    arr = arr.astype('float64')
    if voi_func in ['LINEAR', 'LINEAR_EXACT', b'LINEAR']:
        # PS3.3 C.11.2.1.2.1 and C.11.2.1.3.2
        if voi_func in ['LINEAR', b'LINEAR']:
            if width < 1:
                raise ValueError(
                    "The (0028,1051) Window Width must be greater than or "
                    "equal to 1 for a 'LINEAR' windowing operation"
                )
            center -= 0.5
            width -= 1
        elif width <= 0:
            raise ValueError(
                "The (0028,1051) Window Width must be greater than 0 "
                "for a 'LINEAR_EXACT' windowing operation"
            )
        below = arr <= (center - width / 2)
        above = arr > (center + width / 2)
        between = np.logical_and(~below, ~above)
        arr[below] = y_min
        arr[above] = y_max
        if between.any():
            arr[between] = (
                    ((arr[between] - center) / width + 0.5) * y_range + y_min
            )
    elif voi_func == 'SIGMOID':
        # PS3.3 C.11.2.1.3.1
        if width <= 0:
            raise ValueError(
                "The (0028,1051) Window Width must be greater than 0 "
                "for a 'SIGMOID' windowing operation"
            )
        arr = y_range / (1 + np.exp(-4 * (arr - center) / width)) + y_min
    else:
        raise ValueError(
            f"Unsupported (0028,1056) VOI LUT Function value '{voi_func}'"
        )
    return arr
def save_image(ds, save_path):
    try:
        print(save_path)
        pixel_array = ds.pixel_array
        # flip if necessary
        if "FieldOfViewHorizontalFlip" in ds and 'yes' in str(ds.FieldOfViewHorizontalFlip).lower():
            pixel_array = np.fliplr(pixel_array)
        # apply windowing
        pixel_array = apply_windowing(pixel_array, ds)
        # Inverse
        if 'PresentationLUTShape' in ds and 'inverse' in str(ds.PresentationLUTShape).lower():
            pixel_array = np.max(pixel_array) - pixel_array
        # convert to image
        normalized = ((pixel_array.astype(float) - pixel_array.min()) * 255.0 /
                      (pixel_array.max() - pixel_array.min()))
        img = Image.fromarray(normalized.astype(np.uint8))
        img.save(save_path)
    except Exception as e:
        print(e)
        print('Saving png image failed.')


def extract_dicom_info(file_name):

    try:
        ds = pydicom.read_file(file_name)
    except:
        print("File not readable")
        return

    info_dict = {}

    info_dict['Original File Name'] = basename(file_name)
    info_dict['Original SOP Instance UID'] = ds.SOPInstanceUID
    info_dict['Anonymized SOP Instance UID'] = ''
    try:
        info_dict['Patient ID'] = ds.PatientID
    except AttributeError:

        info_dict['Patient ID'] = ''

    try:
        info_dict['Patient Birthdate'] = get_patient_birthdate(ds)
    except AttributeError:

        info_dict['Patient Birthdate'] = ''

    try:
        info_dict['Manufacturer'] = ds.Manufacturer
    except AttributeError:

        info_dict['Manufacturer'] = ''

    try:
        info_dict['Institution'] = ds.InstitutionName
    except AttributeError:
        
        info_dict['Institution'] = ''

    return info_dict



def get_patient_birthdate(ds):

    patient_birth_date = ds.PatientBirthDate
    if patient_birth_date == '':
        patient_birth_date_final = 'null'
    else:
        patient_birth_date_final = str(patient_birth_date[6:]) + '/' + str(patient_birth_date[4:6] + '/' + str(patient_birth_date[0:4]))

    return patient_birth_date_final

def rename_dcm(dcm_dir):

    print('renaming dicom files')
    # rename all dcm and remove old sop folders
    if exists(join(dcm_dir, "sop")):
        shutil.rmtree(join(dcm_dir, "sop"))
    if exists(join(dcm_dir, "matching.xlsx")):
        remove(join(dcm_dir, "matching.xlsx"))
    all_dcm = listdir(dcm_dir)

    for i, file in enumerate(all_dcm):
        if not file.endswith(".dcm"):
            print("Check File Extension!")
            print(file)
            continue
        try:
            dcm = pydicom.read_file(join(dcm_dir, file))
            sop = dcm.SOPInstanceUID
            rename(join(dcm_dir, file), join(dcm_dir, sop + ".dcm"))

        except:
            remove(join(dcm_dir, file))





def is_magnification(dicom_path):
    try:
        ds = pydicom.dcmread(dicom_path)
        if ds.ViewCodeSequence[0].ViewModifierCodeSequence[0].CodeMeaning == 'Magnification':
            magnification = True
        try:
            if ds.ViewCodeSequence[0].ViewModifierCodeSequence[1].CodeMeaning == 'Magnification':
                magnification = True
        except IndexError:
            pass

    except:
        magnification = False

    return magnification

def list_duplicates_of(seq, item):
    start_at = -1
    locs = []
    while True:
        try:
            loc = seq.index(item,start_at+1)
        except ValueError:
            break
        else:
            locs.append(loc)
            start_at = loc
    return locs
    
def flip_images_and_labels(data_base_dir, data_dir, annotation_dir):
    print("Starting to flip images and labels if necessary.")

    
    df = pd.read_csv(join(data_base_dir, "annotations.csv"), sep=';', index_col=False, keep_default_na=False)
    #print(df.columns)


    
    all_img_and_masks = listdir(data_base_dir)

    regression_purposes = []
    for column in df:
        
        if 'regression' in column.lower():
            if not 'caudal' in column.lower():
                regression_purposes.append(column)


    nb_flipped = 0
    for i, row in df.iterrows():
        sop = df['SOPInstanceUID'][i]

        with open(join(annotation_dir, sop + '.json'), encoding='UTF-8') as j:
            data = json.load(j)

        file_name = data["info"]["file_name"]
        try:
            ds = pydicom.dcmread(join(data_dir, sop + ".dcm"))
        except:
            pass
        # basically two versions --> Implemented flip
        try:
            flipped = data['info']['dicom_information']['FieldOfViewHorizontalFlip']
            coord_flipped = True
        except KeyError:
            if "FieldOfViewHorizontalFlip" in ds and 'yes' in str(ds.FieldOfViewHorizontalFlip).lower():
                    flipped = str(ds.FieldOfViewHorizontalFlip)
                    coord_flipped = False
            else:
                flipped = 'No'
                coord_flipped = False
        if 'yes' in flipped.lower():
            nb_flipped += 1

            # flip all images and segmentation masks
            for img in [x for x in all_img_and_masks if sop in x]:
               
                im = Image.open(join(data_base_dir, img))

                #flip image
                out = im.transpose(Image.FLIP_LEFT_RIGHT)
                out.save(join(data_base_dir, img))

            if not coord_flipped:
            # change annotations csv regression columns
                if df['Nipple_regression'][i] != 'null':
                    loc = df['Nipple_regression'][i]
                    loc = loc[1:-1]
                    
                    loc = loc.split(',')
                    df['Nipple_regression'][i] = '[' + str(1- float(loc[0])) + ',' +  loc[1] + ']'

            if df['IMF_regression'][i] != 'null':
                #print(df['IMF_regression'][i])
                loc = df['IMF_regression'][i]
                loc = loc[1:-1]

                loc = loc.split(',')
                df['IMF_regression'][i] = '[' + str(1- float(loc[0])) + ',' +  loc[1] + ']'
            
            if df['Pecto_muscle_cranial_regression'][i] != 'null' and df['Pecto_muscle_cranial_regression'][i] != '':
                loc = df['Pecto_muscle_cranial_regression'][i]          
                df['Pecto_muscle_cranial_regression'][i] =str(1- float(loc))
        

    df.to_csv(path_or_buf=join(data_base_dir, 'annotations.csv'), sep=';', na_rep='', float_format=None, columns=None, header=True, index=False, index_label=None, mode='w', encoding='utf-8', compression='infer', quoting=None, quotechar='"', chunksize=None, date_format=None, doublequote=True, escapechar=None, decimal='.', errors='strict', storage_options=None)
    return nb_flipped

def add_two_masks(mask_1_path, mask_2_path, save_path):
    mask_1 = cv2.imread(mask_1_path, 0)
    mask_2 = cv2.imread(mask_2_path, 0)
    m1 = np.ma.make_mask(mask_1)
    m2 = np.ma.make_mask(mask_2)
    mask_combined = np.array(np.ma.mask_or(m1, m2).astype(int))
    mask_combined = (mask_combined * 255).astype(np.uint8)
    im = Image.fromarray(mask_combined)
    im.save(save_path)


def get_points_inside(size, xs, ys):
    poly = list(zip(xs, ys))
    grid = np.zeros((size[0], size[1]), dtype=np.int8)
    mahotas.polygon.fill_polygon(poly, grid)
    indices = np.where(grid > 0)
    indices = list(zip(indices[0].tolist(), indices[1].tolist()))
    return indices

def winapi_path(dos_path, encoding=None):
    if (not isinstance(dos_path, str) and encoding is not None):
        dos_path = dos_path.decode(encoding)
    path = abspath(dos_path)
    if path.startswith(u"\\\\"):
        return u"\\\\?\\UNC\\" + path[2:]
    return u"\\\\?\\" + path


def save_mask(polygons, filename, size, color=(255, 255, 255)):
    # if filtered masks already exist
    if exists(filename):
        im_1 = Image.open(filename)
        im = Image.new("RGB", im_1.size)
        im.paste(im_1)
    else:
        im = Image.new(mode="RGB", size=size)
    for polygon in polygons:
        for point in polygon:
            im.putpixel(point, color)


    try:
        im.save(filename)
    except:
        filename = winapi_path(filename)
        im.save(filename)


def capitalize_index(s, ind):
    split_s = list(s)
    for i in ind:
        try:
            split_s[i] = split_s[i].upper()
        except IndexError:
            print(f"Sorry, index is not in range! ({i})")
    return "".join(split_s)

def write_dict_2_csv(mydict, name, dir, settings,  print_message=False):
    csv_path = join(dir, name + '.csv')

    # --- density ---
    if not (mydict['diagnostics']['density']):
        density = 'null'
    else:
        density = mydict['diagnostics']['density']

    # --- additional info ---
    try:
        patient_name = mydict['info']['dicom_information']['patient_name']
        patient_name = patient_name.replace('^', ' ')
        patient_name = patient_name.split()
        final_patient_name = ''
        for name in patient_name:
            name = name.lower()
            if '-' in name:
                indices = [i.start() + 1 for i in re.finditer('-', name)]
                name = capitalize_index(name, indices)

            final_patient_name += name[0].upper() + name[1:]
            final_patient_name += " "
    except KeyError:
        final_patient_name = 'null'

    try:
        patient_ID = mydict['info']['dicom_information']['patient_ID']
    except KeyError:
        patient_ID = 'null'

    try:
        patient_birth_date = mydict['info']['dicom_information']['birth_date']
        patient_birth_date_final = str(patient_birth_date[6:]) + '/' + str(
            patient_birth_date[4:6] + '/' + str(patient_birth_date[0:4]))
    except KeyError:
        patient_birth_date_final = 'null'

    try:
        studydate = mydict['info']['dicom_information']['study_date']
        study_date_final = str(studydate[6:]) + '/' + str(studydate[4:6] + '/' + str(studydate[0:4]))
    except KeyError:
        study_date_final = 'null'

    # --- nipple ---
    if mydict['quality'][mydict['info']['projection']]['nipple']:
        if mydict['quality'][mydict['info']['projection']]['nipple']['depicted']:
            nipple_ann = mydict['quality'][mydict['info']['projection']]['nipple']

            location = nipple_ann['location']
            if nipple_ann['depicted'] == 'depicted':
                nipple = 'correct'
            elif nipple_ann['depicted'] == 'partially depicted':
                nipple = 'moderate'
            else:
                nipple = 'insufficient'

            nipple_location = '[' + str(location[0]) + ',' + str(location[1]) + ']'
        else:
            nipple = 'null'
            nipple_location = 'null'
    else:
        nipple = 'null'
        nipple_location = 'null'

    # --- parenchyma ---
    par_ann = mydict['quality'][mydict['info']['projection']]['parenchyma']

    if not par_ann['depicted']:
        parenchyma = 'null'
    else:
        if par_ann['depicted'] == 'depicted':
            parenchyma = 'correct'
        elif par_ann['depicted'] == 'partially depicted':
            parenchyma = 'moderate'
        else:
            parenchyma = 'insufficient'

    # --- muscle ---
    muscle_ann = mydict['quality'][mydict['info']['projection']]['muscle']
    muscle_cc = 'null'
    muscle_mlo_u = 'null'
    muscle_mlo_l = 'null'
    if mydict['info']['projection'] == 'cc':
        if muscle_ann['depicted']:
            if muscle_ann['depicted'] == 'depicted':
                muscle_cc = 'correct'

            else:
                muscle_cc = 'insufficient'

    else:
        if muscle_ann['location']:
            location = muscle_ann['location']
            muscle_mlo_u = '[' + str(location[0][0]) + ',' + str(location[0][1]) + ']'
            muscle_mlo_l = '[' + str(location[1][0]) + ',' + str(location[1][1]) + ']'

    # --- imf ---
    imf = 'null'
    if mydict['info']['projection'] == 'mlo':
        imf_ann = mydict['quality'][mydict['info']['projection']]['imf']
        if imf_ann['depicted']:
            if imf_ann['depicted'] == 'depicted':
                imf = 'correct'
            else:
                imf = 'insufficient'

    # --- calcifications ---
    calcifications = 'null'
    if type(mydict['diagnostics']['calcification']) == str:
        calcifications = 'false'
    elif len(mydict['diagnostics']['calcification']) > 0:
        calcifications = 'true'

    # --- lesions ---
    lesions = 'null'
    if type(mydict['diagnostics']['lesion']) == str:
        lesions = 'false'
    elif len(mydict['diagnostics']['lesion']) > 0:
        lesions = 'true'

    # --- lymphnodes ---
    try:
        lymphnodes = 'null'
        if type(mydict['diagnostics']['lymphnode']) == str:
            lymphnodes = 'false'
        elif len(mydict['diagnostics']['lymphnode']) > 0:
            lymphnodes = 'true'
    except KeyError:
        lymphnodes = 'null'

    # --- folds ---
    folds = 'null'
    if type(mydict['quality'][mydict['info']['projection']]['fold']) == str:
        folds = 'false'
    elif len(mydict['quality'][mydict['info']['projection']]['fold']) > 0:
        folds = 'true'

    # --- mlo height ---
    mlo_height = 'null'
    if mydict['info']['projection'] == 'mlo':
        if not (mydict['quality'][mydict['info']['projection']]['height']):
            mlo_height = 'null'
        else:
            mlo_height = mydict['quality'][mydict['info']['projection']]['height']


    # --- clip ---
    clips = 'null'
    if type(mydict['post_op']['clip']) == str:
        clips = 'false'
    elif len(mydict['post_op']['clip']) > 0:
        clips = 'true'

    # --- implant ---
    if type(mydict['post_op']['implant']) == bool:
        if not mydict['post_op']['implant']:
            implant = 'false'
        else:
            implant = 'true'
    else:
        implant = 'null'

    # --- surgery ---
    surgery = 'null'
    if type(mydict['post_op']['surgery']) == str:
        surgery = 'false'
    elif len(mydict['post_op']['surgery']) > 0:
        surgery = 'true'

    # --- notes---
    notes = mydict['notes']
    if not notes or len(notes) == 0 :
        notes = 'null'

    header = ['SOPInstanceUID', 'Date', 'Projection', 'Modality', 'Patient Name', 'Birth Date', 'Patient ID',
              'Labeling Expert', 'Labeling Institution',
              'Density', 'Nipple', 'Nipple Location', 'Parenchyma', 'Pectoralis CC', 'IMF', 'MLO Height'
              'Pect. M. Location top', ' Pect. M. Location bottom',
              'Microcalc present', 'Lesion present', 'Lymphnode present', 'Fold present', 'Clip present',
              'Implant present', 'Surgery present', 'Notes'
              ]

    data = [mydict['info']['dicom_information']['SOPInstanceUID'], study_date_final,
            mydict['info']['left_right'] + mydict['info']['projection'].upper(),
            mydict['info']['modality'], final_patient_name, patient_birth_date_final, patient_ID,
            settings['author'], settings['institution'],
            density, nipple, nipple_location, parenchyma, muscle_cc, imf, mlo_height, muscle_mlo_u, muscle_mlo_l,
            calcifications, lesions, lymphnodes, folds,  clips, implant, surgery, notes
            ]

    with open(csv_path, 'w', encoding='UTF8') as f:
        writer = csv.writer(f, delimiter=";")

        # write the header
        writer.writerow(header)

        # write the data
        writer.writerow(data)

    if print_message:
        print(f'File successfully saved to {csv_path}.')

@handle_exceptions
def get_modality(filename):
    dcm = pydicom.read_file(filename)
    try:
        study_description = dcm.StudyDescription
        #print(study_description)
    except:
        study_description = ""
    try:
        protocol_name = dcm.ProtocolName
    except:
        protocol_name = ''
    try:
        is_tomo = True if "recon" in study_description.lower() or 'tomo' in study_description.lower() or 'tomo' in protocol_name.lower() else False
    except:

        if study_description[0] == 'SCR Screening B':
            return ''
        if "tomo" in study_description[0].lower():
            return 'tomo'
        else:
            return 'mammo'
    if is_tomo:
        modality = 'tomo'
    else:
        modality = 'mammo'
    if is_magnification(filename):
        modality = 'magnification'
    return modality

@handle_exceptions
def get_left_right(filename):
    try:
        ds = pydicom.dcmread(filename)
        l_r = str(ds[0x0020, 0x0062].value)
    except:
        try:
            series_description = ds.SeriesDescription
            if 'R' in series_description:
                l_r = 'R'
            elif 'L' in series_description:
                l_r = 'L'
            else:
                ds = pydicom.dcmread(filename)
                pixel_array = ds.pixel_array
                if np.sum(pixel_array[:, 0], axis=0) < np.sum(pixel_array[:, -1], axis=0):
                    l_r = 'R'
                else:
                    l_r = 'L'
        except:
            ds = pydicom.dcmread(filename)
            pixel_array = ds.pixel_array
            if np.sum(pixel_array[:, 0], axis=0) < np.sum(pixel_array[:, -1], axis=0):
                l_r = 'R'
            else:
                l_r = 'L'

    return l_r


@handle_exceptions
def get_SOPInstanceUID(filename):
    try:
        ds = pydicom.dcmread(filename)
        sop = ds.SOPInstanceUID
    except:
        pass
    return sop

@handle_exceptions
def is_magnification(filename):
    magnification = False
    try:
        ds = pydicom.dcmread(filename)
        if ds.ViewCodeSequence[0].ViewModifierCodeSequence[0].CodeMeaning == 'Magnification':
            magnification = True
        try:
            if ds.ViewCodeSequence[0].ViewModifierCodeSequence[1].CodeMeaning == 'Magnification':
                magnification = True
        except IndexError:
            pass
    except:
        pass
    return magnification

@handle_exceptions
def get_projection(filename):
    dcm = pydicom.read_file(filename)
    try:
        projection = dcm.ViewPosition
    except:
        try:
            projection = dcm.ViewCodeSequence[0].CodeMeaning
        except:
            return False, False
    try:
        if projection == "":
            pass
            # mlo = 'mlo' in filename.lower() or 'ml' in filename.lower() or 'medio-lateral' in filename or 'oblique' in filename
            # cc = 'cc' in filename.lower() or 'cranio-caudal' in filename or 'cran-caud' in filename
        else:
            mlo = 'mlo' in projection.lower() or 'ml' in projection.lower() or 'medio-lateral' in projection
            cc = 'cc' in projection.lower() or 'cranio-caudal' in projection
        return mlo, cc
    except:
        return False, False

def fix_missing_tags(data, dcm_dir, dicom_file, fixed_annotation_dir):
    # filter files w/o projection
    if not data['info']['projection']:

        # check whether projection was actually not given (old ML instead of MLO bug)
        cc, mlo = get_projection(join(dcm_dir, dicom_file))

        # tag was in fact not given
        if not cc and not mlo:
            return

        # correct projection in json data
        elif cc and not mlo:
            data['info']['projection'] = 'cc'

        elif not cc and mlo:
            data['info']['projection'] = 'mlo'

    # SOPInstanceUID
    try:
        sop_uid = data['info']['dicom_information']['SOPInstanceUID']
    except KeyError:
        try:
            ds = pydicom.dcmread(join(dcm_dir, dicom_file))
            data['info']['dicom_information']['SOPInstanceUID'] = str(ds[0x0008, 0x0018].value)
            sop_uid = str(ds[0x0008, 0x0018].value)
        except KeyError:
            return

    # projection left or right
    try:
        l_r = data['info']['left_right']
    # count pixels instead
    except KeyError:
        try:
            ds = pydicom.dcmread(join(dcm_dir, dicom_file))
            data['info']['left_right'] = str(ds[0x0020, 0x0062].value)
        except KeyError:
            ds = pydicom.dcmread(join(dcm_dir, dicom_file))
            pixel_array = ds.pixel_array
            if np.sum(pixel_array[:, 0], axis=0) < np.sum(pixel_array[:, -1], axis=0):
                data['info']['left_right'] = 'R'
            else:
                data['info']['left_right'] = 'L'

    # modality
    try:
        modality = data['info']['modality']
    except KeyError:
        data['info']['modality'] = get_modality(join(dcm_dir, dicom_file))

    # filter for no size given
    if not data['info']['file_size']:
        ds = pydicom.dcmread(join(dcm_dir, dicom_file))
        data_dicom = ds.pixel_array
        size = (data_dicom.data.shape[1], data_dicom.shape[0])
        data['info']['file_size'] = size

    with open(join(fixed_annotation_dir, str(sop_uid) + '.json'), 'w', encoding='UTF-8') as f:
        json.dump(data, f, ensure_ascii=False)