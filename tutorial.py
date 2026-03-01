from PyQt5.QtWidgets import QTableWidgetItem
from PyQt5.uic import loadUi
from glob import glob
from os.path import join, abspath
from PyQt5.QtCore import pyqtSlot
import sys
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFileDialog
from PyQt5.QtWidgets import *

from settings import Settings, handle_exceptions

class Tutorial:
    def __init__(self, parent):
        self.folder = getattr(sys, '_MEIPASS', abspath('.'))
        self.project_creator_dialog = None
        self.settings = Settings()
        self.start_project = lambda: parent.start_project(self.settings)
        self.match_dicom_files = lambda: parent.match_dicom_files(self.settings)

        self.step_1()
    
    @handle_exceptions
    def update_language(self, state, language=None):
        if state == 2:
            if language == 'German':
                self.project_creator_dialog.cb_english.setChecked(False)

            elif language == 'English':
                self.project_creator_dialog.cb_german.setChecked(False)

        
            if language in ['German', 'English']:
                self.settings.language = language
       

        elif state == 0:
            self.settings.language = None

        print(self.settings.language)
        
    @handle_exceptions
    def step_1(self):
        if self.settings.screen_size == 'big':
            self.project_creator_dialog = loadUi(join(self.folder, 'step_1_big_screen.ui'))
        else:
            self.project_creator_dialog = loadUi(join(self.folder, 'step_1.ui'))

        self.project_creator_dialog.setWindowFlags(
            self.project_creator_dialog.windowFlags() | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            | Qt.X11BypassWindowManagerHint)
        self.project_creator_dialog.show()
        self.project_creator_dialog.activateWindow()
        self.project_creator_dialog.cb_german.stateChanged.connect(lambda state, checkbox='German': self.update_language(state, checkbox))
        self.project_creator_dialog.cb_english.stateChanged.connect(lambda state, checkbox='English': self.update_language(state, checkbox))


        def on_next_click():
            self.settings.project_name = self.project_creator_dialog.line_proj_name.text()
            self.settings.author = self.project_creator_dialog.line_auth_name.text()
            self.settings.institution = self.project_creator_dialog.line_institution.text()

            self.settings.eval_cc = self.project_creator_dialog.checkbox_cc.isChecked()
            self.settings.eval_mlo = self.project_creator_dialog.checkbox_mlo.isChecked()
            self.settings.eval_mammo = self.project_creator_dialog.checkbox_mammo.isChecked()
            self.settings.eval_tomo = self.project_creator_dialog.checkbox_tomo.isChecked()

            self.settings.decode = self.project_creator_dialog.checkbox_decode.isChecked()

            self.finito()

        def set_extension(ext):
            self.settings.file_extension = ext

        self.project_creator_dialog.radio_dicom.toggled.connect(lambda: set_extension('dcm'))
        self.project_creator_dialog.radio_dicom.toggled.connect(lambda: set_extension('jpg'))

        self.project_creator_dialog.button_browse_project.clicked.connect(self.set_project_folder)
        self.project_creator_dialog.button_browse_data.clicked.connect(self.set_data_folder)

        self.project_creator_dialog.modality_combobox.currentTextChanged.connect(self.set_modality)

        self.project_creator_dialog.button_cancel.clicked.connect(self.project_creator_dialog.close)
        self.project_creator_dialog.button_next.clicked.connect(on_next_click)

    @handle_exceptions
    def set_modality(self, text):
        self.settings.modality = text
        if self.settings.modality == 'Breast US':
            self.settings.file_filter_enabled = False
        elif self.settings.modality == 'Mammography':
            self.settings.file_filter_enabled = True
        elif self.settings.modality == 'Breast CT':
            self.settings.file_filter_enabled = False

        self.project_creator_dialog.checkbox_cc.setEnabled(self.settings.file_filter_enabled)
        self.project_creator_dialog.checkbox_mlo.setEnabled(self.settings.file_filter_enabled)
        self.project_creator_dialog.checkbox_tomo.setEnabled(self.settings.file_filter_enabled)
        self.project_creator_dialog.checkbox_mammo.setEnabled(self.settings.file_filter_enabled)

        self.project_creator_dialog.checkbox_cc.setChecked(self.settings.file_filter_enabled)
        self.project_creator_dialog.checkbox_mlo.setChecked(self.settings.file_filter_enabled)
        self.project_creator_dialog.checkbox_tomo.setChecked(self.settings.file_filter_enabled)
        self.project_creator_dialog.checkbox_mammo.setChecked(self.settings.file_filter_enabled)

    @handle_exceptions
    def set_project_folder(self, _):
        self.project_creator_dialog.setVisible(False)
        file_dialog = QFileDialog()
        file_dialog.setFileMode(QFileDialog.Directory)
        self.settings.project_folder = str(file_dialog.getExistingDirectory(self.project_creator_dialog))
        self.project_creator_dialog.activateWindow()
        self.project_creator_dialog.setVisible(True)
        self.project_creator_dialog.line_proj_folder.setText(self.settings.project_folder)

        self.eval_step_1()

    @handle_exceptions
    def set_data_folder(self, _):
        self.project_creator_dialog.setVisible(False)
        file_dialog = QFileDialog()
        file_dialog.setFileMode(QFileDialog.Directory)
        self.settings.data_folder = str(file_dialog.getExistingDirectory(self.project_creator_dialog))
        self.project_creator_dialog.activateWindow()
        self.project_creator_dialog.setVisible(True)
        self.project_creator_dialog.line_data_folder.setText(self.settings.data_folder)

        self.eval_step_1()

    @handle_exceptions
    def eval_step_1(self):
        pattern = join('**', '*.' + self.settings.file_extension)
        path = join(self.settings.data_folder, pattern)
        image_list = glob(path, recursive=True)

        is_ready = bool(self.settings.project_folder)
        is_ready = is_ready and len(image_list)

        self.project_creator_dialog.button_next.setEnabled(is_ready)

    @handle_exceptions
    def finito(self):
        self.project_creator_dialog = None
        self.match_dicom_files()
        self.start_project()

