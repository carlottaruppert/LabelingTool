from settings import handle_exceptions
from PyQt5.QtGui import *
from PyQt5.QtCore import *
from PyQt5 import QtWidgets, QtCore
import os
import json
import csv
import re

@handle_exceptions
def winapi_path(dos_path, encoding=None):
    if (not isinstance(dos_path, str) and encoding is not None):
        dos_path = dos_path.decode(encoding)
    path = os.path.abspath(dos_path)
    if path.startswith(u"\\\\"):
        return u"\\\\?\\UNC\\" + path[2:]
    return u"\\\\?\\" + path

@handle_exceptions
def write_dict_2_json(mydict, name, results_path, print_message=True):
    json_path = os.path.join(results_path, name + '.json')
    with open(json_path, 'w') as fp:
        json.dump(mydict, fp, ensure_ascii=False)

    if print_message:
        print(f'File successfully saved to {json_path}.')

def translate_annotations(mydict):
    attributes_german = {'lesion': ['Ovale Form', 'Runde Form', 'Irrgeuläre Form',
                                        'Umschriebener Rand', 'Verdeckter Rand', 'Mikrobulierter Rand',
                                        'Unscharfer Rand', 'Spikulierter Rand', 'Vermehrte Dichte', 'Gleiche Dichte',
                                        'Niedrige Dichte', 'Fett enhaltend'],
                            'calcification': ['Haut', 'Vaskulär', 'Grob', 'Gross Stäbchenförmig',
                                                'Rund', 'Randverkalkungen', 'Dystroph', 'Kalkmilch', 'Nahtmaterial',
                                                'Amorph', 'Grob heterogene', 'Fein pleomorph', 'Fein linear',
                                                'Diffuse Verteilung', 'Regionale Verteilung', 'Gruppierte Verteilung',
                                                'Lineare Verteilung', 'Segmentale Verteilung', 'Monomorph', 'Punktförmig']
                            }
    
    attributes_english = {'lesion': ['oval shape', 'round shape', 'irregular shape',
                                        'circumscribed margin', 'obscured margin', 'microlobulated margin',
                                        'indistinct margin', 'spiculated margin', 'high density', 'equal density',
                                        'low density', 'fat-containing'],
                            'calcification': ['skin', 'vascular', 'coarse', 'large rod-like',
                                                'round', 'rim', 'dystrophic', 'milk of calcium', 'suture',
                                                'amorphous', 'coarse heterogeneous', 'fine pleomorphic', 'fine linear (branching)',
                                                'diffuse distribution', 'regional distribution', 'grouped distribution',
                                                'linear distribution', 'segmental distribution', 'monomorph', 'punctiform']
                            }

    for annotation_purpose in ["lesion", "calcification"]:
        if not isinstance(mydict["diagnostics"][annotation_purpose], str):
            for i, item in enumerate(mydict["diagnostics"][annotation_purpose]):
                for k_new, k_old in zip(attributes_german[annotation_purpose], attributes_english[annotation_purpose]):
                    mydict["diagnostics"][annotation_purpose][i]["attributes"][k_new] = mydict["diagnostics"][annotation_purpose][i]["attributes"][k_old]
                    del mydict["diagnostics"][annotation_purpose][i]["attributes"][k_old]
    
    return mydict

def capitalize_index(s, ind):
    split_s = list(s)
    for i in ind:
        try:
            split_s[i] = split_s[i].upper()
        except IndexError:
            print(f"Sorry, index is not in range! ({i})")
    return "".join(split_s)


@handle_exceptions
def write_dict_2_csv(mydict, name, settings, print_message=True):

    csv_path = os.path.join(settings.project_folder, name + '.csv')


    if not mydict['info']['projection']:
        mydict['info']['projection'] = 'cc'


    # --- density ---
    if not (mydict['diagnostics']['density']):
        density = 'null'
    else:
        density =  mydict['diagnostics']['density']

    # --- additional info ---
    try:
        patient_name = mydict['info']['dicom_information']['patient_name']
        if patient_name == '':
            final_patient_name = 'null'
        else:
            patient_name = patient_name.replace('^', ' ')
            patient_name = patient_name.split()
            final_patient_name = ''
            for name in patient_name:
                name = name.lower()
                if '-' in name:
                    indices = [i.start()+1 for i in re.finditer('-', name)]
                    name = capitalize_index(name,indices)

                final_patient_name += name[0].upper() + name[1:]
                final_patient_name += " "
    except KeyError:
        final_patient_name = 'null'

    try:
        patient_ID = mydict['info']['dicom_information']['patient_ID']
        if patient_ID == '':
            patient_ID = 'null'
    except KeyError:
        patient_ID = 'null'

    try:
        patient_birth_date = mydict['info']['dicom_information']['birth_date']
        if patient_birth_date == '':
            patient_birth_date_final = 'null'
        else:
            patient_birth_date_final = str(patient_birth_date[6:]) + '/' + str(patient_birth_date[4:6] + '/' + str(patient_birth_date[0:4]))
    except KeyError:
        patient_birth_date_final = 'null'

    try:
        studydate = mydict['info']['dicom_information']['study_date']
        if studydate == '':
            study_date_final = 'null'
        else:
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
    # if mydict['info']['projection'] == 'cc':
    if muscle_ann['depicted']:
        if muscle_ann['depicted'] == 'depicted':
            muscle_cc = 'correct'

        else:
            muscle_cc = 'insufficient'

    # else:
    #     if muscle_ann['location']:
    #         location = muscle_ann['location']
    #         muscle_mlo_u = '[' + str(location[0][0]) + ',' + str(location[0][1]) + ']'
    #         muscle_mlo_l = '['  + str(location[1][0]) + ',' + str(location[1][1]) +  ']'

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
    lymphnodes = 'null'
    if type(mydict['diagnostics']['lymphnode']) == str:
        lymphnodes = 'false'
    elif len(mydict['diagnostics']['lymphnode']) > 0:
        lymphnodes = 'true'

    # --- folds ---
    folds = 'null'
    if type(mydict['quality'][mydict['info']['projection']]['fold']) == str:
        folds = 'false'
    elif len(mydict['quality'][mydict['info']['projection']]['fold']) > 0:
        folds = 'true'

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
    if notes:
        if len(notes) == 0:
            notes = 'null'
    else:
        notes = 'null'

    try:
        projection = mydict['info']['left_right'] + mydict['info']['projection'].upper()
    except TypeError:
        projection = 'null'

    header = ['SOPInstanceUID', 'Date', 'Projection', 'Modality', 'Patient Name', 'Birth Date', 'Patient ID',
              'Labeling Expert', 'Labeling Institution',
              'Density', 'Nipple', 'Nipple Location', 'Parenchyma', 'Pectoralis CC', 'IMF',
              'Pect. M. Location top', ' Pect. M. Location bottom',
              'Microcalc present', 'Lesion present', 'Lymphnode present', 'Fold present', 'Clip present',
              'Implant present', 'Surgery present', 'Notes'
              ]

    data = [mydict['info']['dicom_information']['SOPInstanceUID'], study_date_final,
           projection,
            mydict['info']['modality'], final_patient_name, patient_birth_date_final, patient_ID,
            settings.author, settings.institution,
            density, nipple, nipple_location, parenchyma, muscle_cc, imf , muscle_mlo_u, muscle_mlo_l,
            calcifications, lesions, lymphnodes, folds, clips, implant, surgery, notes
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
def completion(word_list, widget, i=True):
    word_set = set(word_list)
    completer = QtWidgets.QCompleter(word_set)
    if i:
        completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
    else:
        completer.setCaseSensitivity(QtCore.Qt.CaseSensitive)
    widget.setCompleter(completer)


class AutocompleteCombobox(QtWidgets.QComboBox):
    """
    ComboBox supporting Autocompletion
    """

    def __init__(self, items, parent=None, i=False, allow_duplicates=True):
        super(AutocompleteCombobox, self).__init__(parent)
        self.items = items
        self.insensitivity = i
        self.allowDuplicates = allow_duplicates
        self.init()

    @handle_exceptions
    def init(self):
        self.setEditable(True)
        self.setDuplicatesEnabled(self.allowDuplicates)
        self.addItems(self.items)
        self.set_autocompletion(self.items, i=self.insensitivity)

    @handle_exceptions
    def set_autocompletion(self, items, i):
        completion(items, self, i)


class ScrollLabel(QtWidgets.QScrollArea):

    def __init__(self, *args, **kwargs):
        QtWidgets.QScrollArea.__init__(self, *args, **kwargs)

        # making widget resizable
        self.setWidgetResizable(True)

        # making qwidget object
        content = QtWidgets.QWidget(self)
        self.setWidget(content)

        # vertical box layout
        lay = QtWidgets.QVBoxLayout(content)

        # creating label
        self.label = QtWidgets.QLabel(content)

        # setting alignment to the text
        self.label.setAlignment(Qt.AlignLeft | Qt.AlignTop)

        # making label multi-line
        self.label.setWordWrap(True)

        # adding label to the layout
        lay.addWidget(self.label)

    @handle_exceptions
    def setText(self, text):
        self.label.setText(text)