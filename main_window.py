from PyQt5 import QtWidgets
from PyQt5.uic import loadUi
from PyQt5.QtGui import *
from PyQt5.Qt import *

import numpy as np
import os
import sys
import pandas as pd
import pydicom
import json
import subprocess
from PIL import Image
import shutil

from tutorial import Tutorial
from mpl_canvas import MplCanvas
from util_widgets import write_dict_2_json, ScrollLabel, write_dict_2_csv, winapi_path, translate_annotations
from mpl_canvas_us import MplCanvasUS
from settings import Settings, handle_exceptions
from utils import list_duplicates_of, get_modality, get_projection, get_left_right, get_SOPInstanceUID


class MainWindow(QtWidgets.QMainWindow):

    @handle_exceptions
    def __init__(self):
        super().__init__()

        self.folder = getattr(sys, '_MEIPASS', os.path.abspath('.'))

        self.settings = None

        self.selected_files = {'file_names': [], 'session_nb': []}
        self.session = 0
        self.report = None
        self.report_show = False
        self.text_label = None
        self.look_up_excel = None
        self.session_max = None
        self.session_plots = []


        self.init_gui()

        self.start_dialog = None

        self.show_start_dialog()

        self.expected_action = None

    @handle_exceptions
    def init_gui(self):
        self.setWindowTitle("Multimodal Labeling Tool")
        toolbar = QtWidgets.QToolBar()
        self.report_button = QtWidgets.QAction("", self)
        self.report_button.setEnabled(False)

        self.report_button.triggered.connect(self.show_hide_report)
        toolbar.addAction(self.report_button)

        self.session_label = QtWidgets.QLabel("")
        toolbar.addWidget(self.session_label)

        self.scrolllayout = QtWidgets.QVBoxLayout()
        self.scrollwidget = QtWidgets.QWidget()
        self.scrollwidget.setLayout(self.scrolllayout)

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.scrollwidget)

        self.button = QtWidgets.QPushButton('Start')
        self.button.clicked.connect(self.plot)


        self.main_widget = QtWidgets.QWidget()
        self.main_layout = QtWidgets.QHBoxLayout()
        self.layout = QtWidgets.QVBoxLayout()
        self.layout.addWidget(toolbar)
        self.layout.addWidget(self.scroll)
        self.layout.addWidget(self.button)

        self.main_layout.addLayout(self.layout)
        self.main_widget.setLayout(self.main_layout)
        self.setCentralWidget(self.main_widget)

        self.shortcut_enter = QtWidgets.QShortcut(QKeySequence('\n'), self)

    @handle_exceptions
    def show_start_dialog(self):
        self.start_dialog = loadUi(os.path.join(self.folder, 'start_dialog.ui'))

        self.start_dialog.setWindowTitle("Start Labeling")
        self.start_dialog.button_new.clicked.connect(self.new_project)
        self.start_dialog.button_continue.clicked.connect(self.continue_project)
        self.start_dialog.show()

    @pyqtSlot()
    @handle_exceptions
    def new_project(self):
        Tutorial(self)

    @handle_exceptions
    def start_project(self, settings):

        del self.start_dialog
        self.start_dialog = None
        self.settings = settings

        # matching file, matching dicoms to patients and their reports (optional)
        if os.path.exists(os.path.join(self.settings.data_folder, 'matching.xlsx')):
            self.look_up_excel = pd.read_excel(os.path.join(self.settings.data_folder, 'matching.xlsx'), header=None)
            new_header = self.look_up_excel.iloc[0]
            self.look_up_excel = self.look_up_excel[1:]
            self.look_up_excel.columns = new_header
            self.look_up_excel.columns = new_header
            self.session_max = self.look_up_excel['session_nb'].iloc[-1]
            self.patient_sorted_files = True

        # read single files
        else:
            self.patient_sorted_files = False
            self.session_max =len(os.listdir(self.settings.data_folder)) - 1
            self.all_files = os.listdir(self.settings.data_folder)            

            # FIX FOR NOW Changed computer different file version :
            if os.path.exists(os.path.join(self.settings.project_folder, 'file_order.npy')):
                self.all_files = np.load(os.path.join(self.settings.project_folder, 'file_order.npy')).tolist()
            else:
                self.all_files = os.listdir(self.settings.data_folder)
                self.all_files.sort()

        self.settings.save()

        self.setGeometry(100, 60, 1000, 600)
        self.show()

    @pyqtSlot()
    @handle_exceptions
    def continue_project(self):
        file_dialog = QtWidgets.QFileDialog()
        file_dialog.setFileMode(QtWidgets.QFileDialog.Directory)
        project_folder = str(file_dialog.getExistingDirectory(self))
        path = os.path.join(project_folder, 'settings.json')
        if os.path.exists(path):
            settings = Settings()
            settings.load(path)

            self.start_project(settings)

    @handle_exceptions
    def show_hide_report(self, s):
        if self.report and not self.report_show:

            self.text_label = ScrollLabel(self)
            self.text_label.setText(self.report)

            self.main_layout.addWidget(self.text_label)
            self.report_button.setText("Hide Report")
            self.report_show = True

            self.text_label.setMaximumWidth(500)
            self.resize(self.width() + 500, self.height())

        elif self.report and self.report_show:
            self.main_layout.removeWidget(self.text_label)
            self.text_label.deleteLater()
            self.text_label = None
            self.report_button.setText("Show Report")

            self.resize(self.width() - 500, self.height())
            self.report_show = False

    @handle_exceptions
    def save(self, value=None, exit=False):
        if exit:
            self.update_selected_files(exit=True)
        else:
            self.update_selected_files()

        write_dict_2_json(self.selected_files, 'selected_files', self.settings.project_folder, print_message=False)

    @handle_exceptions
    def match_dicom_files(self, settings):
        filepath = os.path.join(settings.data_folder, 'matching.xlsx')

        if not os.path.exists(filepath):


            file_name = []
            study_id = []
            study_date = []

            for file in [x for x in os.listdir(settings.data_folder) if x.endswith(".dcm")]:
                file_name.append(file)

                ds = pydicom.dcmread(os.path.join(settings.data_folder, file))
                study_id.append(ds.StudyInstanceUID)
                study_date.append(ds.StudyDate)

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


            df.to_excel(filepath, index=False)

        else:
            return
    

    @handle_exceptions
    def handle_utf_coding(self, report_file):
        with open(os.path.join(self.settings.data_folder, report_file), "rt", encoding='latin-1') as f:
            lines = f.read()
            self.report = ' '.join(lines)

    @handle_exceptions
    def get_windowing(self, dcm_file):
        if "WindowCenter" in dcm_file and "WindowWidth" in dcm_file:
            center = dcm_file.WindowCenter
            width = dcm_file.WindowWidth
            if isinstance(center, pydicom.multival.MultiValue):
                center = center[0]
                width = width[0]
            val_min = center - 0.5 * width
            val_max = center + 0.5 * width
        else:
            if self.settings.modality == 'Breast CT':
                center = 1100
                width = 1250
                val_min = center - 0.5 * width
                val_max = center + 0.5 * width
            else:
                val_min = None
                val_max = None

        print(val_min, val_max)
        return val_min, val_max

    @handle_exceptions
    def extract_dicom_tags(self, sc, filename):
        if self.settings.modality == 'Mammography':
            sc.projection_mlo, sc.projection_cc = get_projection(filename)
            sc.modality_mammo_tomo = get_modality(filename)
            sc.left_right = get_left_right(filename)
            sc.annotations['info']['dicom_information']['SOPInstanceUID'] = get_SOPInstanceUID(filename)

        elif self.settings.modality == 'Breast US':
            ds = pydicom.dcmread(filename)
            sc.left_right = 'L'
            try:
                sc.annotations['info']['dicom_information']['SOPInstanceUID'] = get_SOPInstanceUID(filename)
                sc.annotations['info']['dicom_information']['physical_delta_x'] = str(ds[0x0018, 0x6011][0][0x0018, 0x602C].value)
                sc.annotations['info']['dicom_information']['physical_delta_y'] = str(ds[0x0018, 0x6011][0][0x0018, 0x602E].value)
                sc.annotations['info']['dicom_information']['transducer_frequency'] = str(ds[0x0018, 0x6011][0][0x0018, 0x6030].value)
            except:
                pass

    @handle_exceptions
    def plot(self, value):
        # beginning

        report = None
        # start of project:
        if self.session < 0:
            self.session = 0

        if self.session == 0:

            if os.path.isfile(os.path.join(self.settings.project_folder, 'selected_files.json')):
                f = open(os.path.join(self.settings.project_folder, 'selected_files.json'), )
                data = json.load(f)
                
                self.session = data['session_nb'] + 1
                self.selected_files = data

        # no saved files (start of project)
        if self.session == 0:
            pass

        # end of project reached inside project
        elif self.session >= self.session_max + 1 :
            self.session += 1
            self.save()
            self.finished()
            return

        # continuing with project (save previous files)
        else:
            self.save()

        # delete old plots
        for i in reversed(range(self.scrolllayout.count())):
            self.scrolllayout.itemAt(i).widget().setParent(None)

        dicom_files = []
        if self.patient_sorted_files:

            img_list = self.look_up_excel['file'].where(self.look_up_excel['session_nb'] == self.session)

            # check if report files exist
            if 'report_file' in self.look_up_excel.keys():
                self.report_button.setText("Show Report")
                self.report_button.setEnabled(True)
                report = self.look_up_excel['report_file'].where(self.look_up_excel['session_nb'] == self.session)

            for index in img_list:
                if pd.isnull(index):
                    continue
                dicom_files.append(index)

            # if report files exist
            if report is not None:
                for index in report:
                    if pd.isnull(index):
                        continue
                    report_file = index

                # catch utf coding
                try:
                    with open(os.path.join(self.settings.data_folder, report_file)) as f:
                        lines = f.read()
                        self.report = ' '.join(lines)
                except:
                    self.handle_utf_coding(report_file)

                if self.report_show:
                    self.text_label.setText(self.report)

            self.session_label.setText('        Patient # ' + str(self.session) + '/' + str(self.session_max) + '                        ' +
                                     (self.settings.project_name))

        else:
            dicom_files.append(self.all_files[self.session])
            
            self.session_label.setText('        Image # ' + str(self.session) + '/' + str(self.session_max) + '                        ' +
                                       (self.settings.project_name))

        self.session_plots = []

        # create plots
        for i, pass_dicom in enumerate(dicom_files):

            if self.settings.modality == 'Mammography':
                sc = MplCanvas(self, self.settings.modality, self.settings.language, pass_dicom, screen_size=self.settings.screen_size,
                               width=12, height=15, dpi=100)
            elif self.settings.modality == 'Breast US':
                sc = MplCanvasUS(self, self.settings.language, pass_dicom, screen_size=self.settings.screen_size,
                                width=9, height=7, dpi=100)
            elif self.settings.modality == 'Breast CT':
                sc = MplCanvas(self, self.settings.modality, self.settings.language, pass_dicom, screen_size=self.settings.screen_size,
                                 width=13, height=13, dpi=100)


            sc.canvas.mpl_connect('button_press_event', sc.mouse_click)
            sc.canvas.mpl_connect('motion_notify_event', sc.mouse_move)

            sc.file_extension = self.settings.file_extension

            if self.settings.file_extension == 'dcm':
                filename = pydicom.data.data_manager.get_files(self.settings.data_folder, pass_dicom)[0]

                if self.settings.modality == 'Breast CT':
                    # show Anna whether Suspicious or Benign Patient
                    if 'HR' in os.path.basename(filename) or 'LR' in os.path.basename(filename):
                        self.session_label.setText('        Image # ' + str(self.session) + '/' + str(self.session_max) + '                ' + 'Suspicious' + '                        ' +
                                        (self.settings.project_name))
                    else: 
                        self.session_label.setText('        Image # ' + str(self.session) + '/' + str(self.session_max) + '                ' + 'Benign' + '                        ' +
                                        (self.settings.project_name))

                # check mlo cc tomo etc
                if self.settings.modality == 'Mammography':

                    # filter project settings
                    skip = self.filter_dicom(filename)
                    if skip:
                        continue

                    #  filter files bigger than 1.5 GB
                    if os.path.getsize(filename) > 1500000000:
                        if len(dicom_files) == 1:
                            self.session += 1
                            self.plot(value=None)
                            return
                        else:
                            continue
                    # check whether file is readable
                    try:
                        dcm = pydicom.read_file(filename)
                        pixel_array = dcm.pixel_array
                    except:
                        if len(dicom_files) == 1:
                            self.session += 1
                            self.plot(value=None)
                            return
                        else:
                            continue

                    # extract necessary dicom info
                    self.extract_dicom_tags(sc, filename)

                    # no modality skip
                    if sc.modality_mammo_tomo == '':
                        if len(dicom_files) == 1:
                            self.session += 1
                            self.plot(value=None)
                            return
                        else:
                            continue

                    if not sc.projection_cc and not sc.projection_mlo:
                        if len(dicom_files) == 1:
                            self.session += 1
                            self.plot(value=None)
                            return
                        else:
                            continue


                    try:
                        subprocess.call(("dcmdjpeg", filename, filename))
                    except:
                        print('Decoding not possible. Please install DCMTK.')


                try:
                    ds = pydicom.dcmread(filename)
                    data = ds.pixel_array

                    if "FieldOfViewHorizontalFlip" in ds and 'yes' in str(ds.FieldOfViewHorizontalFlip).lower():
                        data = np.fliplr(data)
                        sc.annotations['info']['dicom_information']['FieldOfViewHorizontalFlip'] = str(ds.FieldOfViewHorizontalFlip)
                    else:
                        sc.annotations['info']['dicom_information']['FieldOfViewHorizontalFlip'] = 'No'
                    # Inverse
                    if 'PresentationLUTShape' in ds and 'inverse' in str(ds.PresentationLUTShape).lower():
                        data = np.max(data) - data

                    sc.data = data
                except:
                    if len(dicom_files) == 1:
                        self.session += 1
                        self.plot(value=None)
                        return
                    else:
                        continue


                sc.val_min, sc.val_max = self.get_windowing(ds)
                sc.val_min_orig, sc.val_max_orig = sc.val_min, sc.val_max



                sc.set_info()



                # catch 3D data
                if len(sc.data.shape) > 2:
                    if len(dicom_files) == 1:
                        self.session += 1
                        self.plot(value=None)
                        return
                    else:
                        continue
            else:
                img = Image.open(os.path.join(self.settings.data_folder, pass_dicom))
                sc.data = np.array(img, dtype=float)

            self.session_plots.append(sc)
            sc.display()
            sc.canvas.setMinimumSize(sc.canvas.size())
            self.scrolllayout.addWidget(sc)

        self.session += 1
        if self.patient_sorted_files:
            button_update = "Next Patient"
            self.button.setText(button_update)
        else:
            self.button.setText('Next Image')


    @handle_exceptions
    def filter_dicom(self, filename):
        if self.settings.eval_cc and self.settings.eval_mlo and self.settings.eval_mammo and self.settings.eval_tomo:
            return False

        dcm = pydicom.read_file(filename)
        try:
            projection = dcm.ViewPosition
        except:
            projection = "cc mlo"
        try:
            study_description = dcm.StudyDescription
        except:
            study_description = "mammo"
        is_tomo = True if "recon" in study_description.lower() else False
        mlo = 'mlo' in projection.lower()
        cc = 'cc' in projection.lower()
        if ((self.settings.eval_mlo and mlo) or (self.settings.eval_cc and cc)) and \
                ((self.settings.eval_mammo and not is_tomo) or (self.settings.eval_tomo and is_tomo)):
            return False

        else:
            return True


    @handle_exceptions
    def get_selected_files(self):
        return self.selected_files

    @handle_exceptions
    def save_mask(self, polygons, filename, size, color=(255, 255, 255)):
        im = Image.new(mode="RGB", size=size)
        for polygon in polygons:
            for point in polygon:
                im.putpixel(point, color)

        try:
            im.save(filename)
        except:
            filename = winapi_path(filename)
            im.save(filename)

    @handle_exceptions
    def create_us_masks(self, plot):
        if not os.path.isdir(os.path.join(self.settings.project_folder, 'masks')):
            os.makedirs(os.path.join(self.settings.project_folder, 'masks'))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'lesion' ))

        annotations = plot.annotations
        size = (plot.data.shape[1], plot.data.shape[0])

        # --- lesions ---
        if not type(annotations['lesion']) == str:
            birads_polygon = {'2': [], '3': [], '4': [], '5': []}
            for lesion in annotations['lesion']:
                location = lesion['location']
                birads_class = lesion['birads_class']
                xs, ys = zip(*location)
                xs = [int(x * plot.data.shape[1]) for x in xs]
                ys = [int(y * plot.data.shape[0]) for y in ys]
                birads_polygon[str(birads_class)].append(plot.get_points_inside(xs, ys))

            for key, polygons in birads_polygon.items():
                if len(polygons) > 0:
                    lesion_path = os.path.join(
                        os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'lesion'), f'birads_{key}')
                    if not os.path.exists(lesion_path):
                        os.makedirs(lesion_path)
                    file_name = os.path.join(lesion_path,
                                             plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')

                    self.save_mask(polygons=polygons, filename=file_name, size=size)
        # lesions = plot.annotations['lesion']
        # polygons = []
        # for lesion in lesions:
        #     location = lesion['location']
        #     xs, ys = zip(*location)
        #     xs = [int(x * plot.data.shape[1]) for x in xs]
        #     ys = [int(y * plot.data.shape[0]) for y in ys]
        #     polygons.append(plot.get_points_inside(xs, ys))
        #
        # file_name = os.path.join(self.settings.project_folder,
        #                          plot.dicom_file[:plot.dicom_file.rfind('.')] + '_binary_lesions.png')
        # self.save_mask(polygons, file_name, plot)

    @handle_exceptions
    def create_mammo_masks(self, plot):

        if not os.path.isdir(os.path.join(self.settings.project_folder, 'masks')):
            os.makedirs(os.path.join(self.settings.project_folder, 'masks'))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'lesion' ))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'calcification'))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'lymphnode'))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'muscle_cc'))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'muscle_mlo'))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'parenchyma'))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'fold'))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'clip'))
            os.makedirs(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'surgery'))

        annotations = plot.annotations

        if not annotations['info']['projection']:
            annotations['info']['projection'] = 'cc'
        size = (plot.data.shape[1], plot.data.shape[0])


        # --- lesions ---
        if not type(annotations['diagnostics']['lesion']) == str:
            birads_polygon = {'2': [], '3': [], '4':[], '4a': [], '4b': [], '4c': [], '5': []}
            for lesion in annotations['diagnostics']['lesion']:
                location = lesion['location']
                birads_class = lesion['birads_class']
                xs, ys = zip(*location)
                xs = [int(x * plot.data.shape[1]) for x in xs]
                ys = [int(y * plot.data.shape[0]) for y in ys]
                birads_polygon[birads_class].append(plot.get_points_inside(xs, ys))

            for key, polygons in birads_polygon.items():
                if len(polygons) > 0:
                    lesion_path = os.path.join(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'lesion' ), f'birads_{key}')
                    if not os.path.exists(lesion_path):
                        os.makedirs(lesion_path)
                    file_name = os.path.join(lesion_path,
                                             plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')

                    self.save_mask(polygons=polygons, filename=file_name, size=size)

        # --- calcifications ---
        if not type(annotations['diagnostics']['calcification']) == str:
            birads_polygon = {'2': [], '3': [], '4': [],'4a': [], '4b': [], '4c': [], '5': []}
            for calc in annotations['diagnostics']['calcification']:
                if len(calc['location']) > 1:

                    location = calc['location']
                    birads_class = calc['birads_class']
                    xs, ys = zip(*location)
                    xs = [int(x * plot.data.shape[1]) for x in xs]
                    ys = [int(y * plot.data.shape[0]) for y in ys]
                    birads_polygon[birads_class].append(plot.get_points_inside(xs, ys))

            for key, polygons in birads_polygon.items():
                if len(polygons) > 0:
                    calc_path = os.path.join(
                        os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'calcification'), f'birads_{key}')
                    if not os.path.exists(calc_path):
                        os.makedirs(calc_path)
                    file_name = os.path.join(calc_path,
                                             plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')

                    self.save_mask(polygons=polygons, filename=file_name, size=size)


            if len(polygons) > 0:
                self.save_mask(polygons=polygons, filename=file_name, size=size)

        # --- lymphnodes ---
        if not type(annotations['diagnostics']['lymphnode']) == str:
            polygons = []
            for lymphnode in annotations['diagnostics']['lymphnode']:
                if len(lymphnode['location']) > 1:
                    location = lymphnode['location']
                    xs, ys = zip(*location)
                    xs = [int(x * plot.data.shape[1]) for x in xs]
                    ys = [int(y * plot.data.shape[0]) for y in ys]
                    polygons.append(plot.get_points_inside(xs, ys))

                lymph_path = os.path.join(os.path.join(self.settings.project_folder, 'masks'),
                                         'lymphnode')
                file_name = os.path.join(lymph_path,
                                         plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')

            if len(polygons) > 0:
                self.save_mask(polygons=polygons, filename=file_name, size=size)

        # --- muscle cc ---
        if annotations['quality']['cc']['muscle']['location']:
            if len(annotations['quality']['cc']['muscle']['location']) > 0:
                location = annotations['quality']['cc']['muscle']['location']
                xs, ys = zip(*location)
                xs = [int(x * plot.data.shape[1]) for x in xs]
                ys = [int(y * plot.data.shape[0]) for y in ys]
                polygons = [plot.get_points_inside(xs, ys)]
                muscle_path = os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'muscle_cc')
                file_name = os.path.join(muscle_path,
                                         plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')
                self.save_mask(polygons=polygons, filename=file_name, size=size)

        # --- muscle mlo ---
        if annotations['quality']['mlo']['muscle']['location']:
            if len(annotations['quality']['mlo']['muscle']['location']) > 0:
                location = annotations['quality']['mlo']['muscle']['location']
                xs, ys = zip(*location)
                xs = [int(x * plot.data.shape[1]) for x in xs]
                ys = [int(y * plot.data.shape[0]) for y in ys]
                polygons = [plot.get_points_inside(xs, ys)]
                muscle_path = os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'muscle_mlo')
                file_name = os.path.join(muscle_path,
                                         plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')
                self.save_mask(polygons=polygons, filename=file_name, size=size)

        # --- parenchyma ---
        if annotations['quality'][annotations['info']['projection']]['parenchyma']:
            if annotations['quality'][annotations['info']['projection']]['parenchyma']['location']:
                if len(annotations['quality'][annotations['info']['projection']]['parenchyma']['location']) > 0:
                    location = annotations['quality'][annotations['info']['projection']]['parenchyma']['location']
                    xs, ys = zip(*location)
                    xs = [int(x * plot.data.shape[1]) for x in xs]
                    ys = [int(y * plot.data.shape[0]) for y in ys]
                    polygons = [plot.get_points_inside(xs, ys)]
                    depicted = annotations['quality'][annotations['info']['projection']]['parenchyma']['depicted']
                    parenchyma_path = os.path.join(os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'parenchyma'),
                                              depicted)
                    if not os.path.exists(parenchyma_path):
                        os.makedirs(parenchyma_path)

                    file_name = os.path.join(parenchyma_path,
                                             plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')

                    self.save_mask(polygons=polygons, filename=file_name, size=size)

        # --- folds ---

        if not type(annotations['quality'][annotations['info']['projection']]['fold']) == str:
            state_polygon = {'small': [], 'medium': [], 'severe': []}
            for fold in annotations['quality'][annotations['info']['projection']]['fold']:
                location = fold['location']
                state = fold['state']
                xs, ys = zip(*location)
                xs = [int(x * plot.data.shape[1]) for x in xs]
                ys = [int(y * plot.data.shape[0]) for y in ys]
                state_polygon[str(state)].append(plot.get_points_inside(xs, ys))

            for key, polygons in state_polygon.items():
                if len(polygons) > 0:
                    fold_path = os.path.join(
                        os.path.join(os.path.join(self.settings.project_folder, 'masks'), 'fold'),
                        f'{key}')
                    if not os.path.exists(fold_path):
                        os.makedirs(fold_path)
                    file_name = os.path.join(fold_path,
                                             plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')

                    self.save_mask(polygons=polygons, filename=file_name, size=size)

        # --- clip ---
        if not type(annotations['post_op']['clip']) == str:
            polygons = []
            for clip in annotations['post_op']['clip']:
                if len(clip['location']) > 1:
                    location = clip['location']
                    xs, ys = zip(*location)
                    xs = [int(x * plot.data.shape[1]) for x in xs]
                    ys = [int(y * plot.data.shape[0]) for y in ys]
                    polygons.append(plot.get_points_inside(xs, ys))

                clip_path = os.path.join(os.path.join(self.settings.project_folder, 'masks'),
                                         'clip')
                file_name = os.path.join(clip_path,
                                         plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')

            if len(polygons) > 0:
                self.save_mask(polygons=polygons, filename=file_name, size=size)

        # --- surgery ---
        if not type(annotations['post_op']['surgery']) == str:
            polygons = []
            for sur in annotations['post_op']['surgery']:

                location = sur['location']
                xs, ys = zip(*location)
                xs = [int(x * plot.data.shape[1]) for x in xs]
                ys = [int(y * plot.data.shape[0]) for y in ys]
                polygons.append(plot.get_points_inside(xs, ys))

            surgery_path = os.path.join(os.path.join(self.settings.project_folder, 'masks'),
                                     'surgery')
            file_name = os.path.join(surgery_path,
                                     plot.dicom_file[:plot.dicom_file.rfind('.')] + '.png')

            if len(polygons) > 0:
                self.save_mask(polygons=polygons, filename=file_name, size=size)



    @handle_exceptions
    def update_selected_files(self, exit=False, final_end=False):
        if exit:
            self.selected_files['session_nb'] = self.session - 2
        else:
            self.selected_files['session_nb'] = self.session - 1

        for plot in self.session_plots:
            if plot.selected:
                if self.settings.language == "English":
                    plot.annotations = translate_annotations(plot.annotations)

                write_dict_2_json(plot.annotations, plot.dicom_file[:plot.dicom_file.rfind('.')],
                                  self.settings.project_folder, print_message=False)



                self.selected_files['file_names'].append(plot.dicom_file)

                if self.settings.modality == 'Breast US':
                    self.create_us_masks(plot)


                elif self.settings.modality == 'Mammography' or self.settings.modality == 'Breast CT':
                    write_dict_2_csv(plot.annotations, plot.dicom_file[:plot.dicom_file.rfind('.')],
                                     self.settings)
                    self.create_mammo_masks(plot)

                if plot.annotations['notes']:
                    if not os.path.exists(os.path.join(self.settings.project_folder, 'Files for Revision')):
                        os.makedirs(os.path.join(self.settings.project_folder, 'Files for Revision'))

                    shutil.copy(os.path.join(self.settings.data_folder, plot.dicom_file), os.path.join(self.settings.project_folder, 'Files for Revision', plot.dicom_file))
                    shutil.copy(os.path.join(self.settings.project_folder, plot.dicom_file[:-4] + '.json'),
                    os.path.join(self.settings.project_folder, 'Files for Revision', plot.dicom_file[:-4] + '.json') )

                    

    @handle_exceptions
    def finished(self):
        for i in reversed(range(self.layout.count())):
            self.layout.itemAt(i).widget().setParent(None)

        finished_label = QtWidgets.QLabel('Finally done! Thank you for your contribution!')
        finished_label.setFont(QFont("Arial", 10, QFont.Bold))
        finished_label.setAlignment(Qt.AlignCenter)
        self.layout.addWidget(finished_label)

    @handle_exceptions
    def closeEvent(self, event):
        self.save(exit=True)
        self.close()





##########################################################################################


if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)

    # Force the style to be the same on all OSs:
    app.setStyle("Fusion")

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(53, 53, 53))
    palette.setColor(QPalette.WindowText, Qt.white)
    palette.setColor(QPalette.Base, QColor(25, 25, 25))
    palette.setColor(QPalette.AlternateBase, QColor(53, 53, 53))
    palette.setColor(QPalette.ToolTipBase, Qt.black)
    palette.setColor(QPalette.ToolTipText, Qt.white)
    palette.setColor(QPalette.Text, Qt.white)
    palette.setColor(QPalette.Button, QColor(53, 53, 53))
    palette.setColor(QPalette.ButtonText, Qt.white)
    palette.setColor(QPalette.BrightText, Qt.red)
    palette.setColor(QPalette.Link, QColor(42, 130, 218))
    palette.setColor(QPalette.Highlight, QColor(42, 130, 218))
    palette.setColor(QPalette.HighlightedText, Qt.black)
    app.setPalette(palette)

    window = MainWindow()
    app.exec_()
