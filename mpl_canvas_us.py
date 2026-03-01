import os
import numpy as np
from settings import handle_exceptions
from PyQt5.QtGui import QColor
import mahotas
from PyQt5.QtGui import *
from PyQt5 import QtWidgets, QtCore
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from enum import Enum
import copy
from util_widgets import AutocompleteCombobox
from modes import Mode


class MplCanvasUS(QtWidgets.QWidget):
    """
    Canvas Widget holding a single DICOM plot and label widgets (tickboxes, ComboBox etc)
    """

    def __init__(self, parent=None,  language=None, dicom_file=None, screen_size=None, width=3, height=2,
                 dpi=100):
        super(MplCanvasUS, self).__init__()
        self.parent = parent

        # plot
        self.fig = Figure(figsize=(width, height), dpi=dpi)
        self.canvas = FigureCanvas(self.fig)

        # handle screen sizes
        self.screensize = screen_size

        # language
        self.language = language

        # pydicom data
        self.data = None
        self.file_extension = None
        self.dicom_file = dicom_file


        # windowing
        self.val_min = None
        self.val_max = None
        self.val_min_orig = None
        self.val_max_orig = None



        # manage object detection mode
        self.mode = Mode.nothing
        self.label_task = None
        self.last_task = None
        self.last_mode = Mode.nothing

        # manage canvas locations / objects
        self.x = None
        self.y = None
        self.polygon_x = []
        self.polygon_y = []
        self.polygon = []
        self.point_location = None
        self.location_coords = None

        # matplotlib objects to remove them in case of a reset
        self.canvas_objects = {'lesion': []}

        # final annotations
        self.annotations = {}

        #  folds all attributes
        self.attribute_dict = {}

        # --- set attributes ---

        # --- set attributes ---
        if self.language == 'German':
            self.attributes = {'lesion': ['Homogen', 'Heterogen', 'Anechogen', 'Hypoechogen',
                                          'Scharf berandet', 'Unscharf berandet', 'Schallverstaerkung',
                                          'Schallschatten', 'Architekturstoerungen', 'Parallel',
                                          'Antiparallel', 'Oval', 'Rund']}

        elif self.language == 'English':

            self.attributes = {'lesion': ['homogeneous', 'heterogeneous', 'anechoic', 'hypoechoic',
                                    'circumscribed', 'uncircumscribed', 'enhancement',
                                    'shadowing', 'architectural disruptions', 'paralell',
                                    'not parallel', 'oval shape', 'round shape']}

        # --- add attribute categories to feature dictionary ---
        self.attribute_dict['lesion'] = dict(zip(self.attributes['lesion'],
                                               [False for i in range(len(self.attributes['lesion']))])
                                             )

        # --- annotations ---
        self.annotations['info'] = {'file_name': self.dicom_file, 'dicom_information': {}}
        self.annotations['lesion'] = []
        self.annotations['notes'] = None

        self.annotations_lesion = {'birads_class': 2, 'location': None,
         'attributes': self.attribute_dict['lesion']}

        self.color = "dimgray"
        self.canvas.axes = self.fig.add_subplot(111)
        self.selected = False
        self.selectable = True

        self.canvas_layout = QtWidgets.QHBoxLayout()
        self.canvas_layout.addWidget(self.canvas)
        self.setLayout(self.canvas_layout)

        self.setAutoFillBackground(True)
        p = self.palette()
        p.setColor(self.backgroundRole(), QColor.fromRgb(105, 105, 105))
        self.setPalette(p)
        self.fig.patch.set_facecolor(self.color)
        self.canvas.draw()
        self.canvas.update()

    @handle_exceptions
    def set_info(self):
        self.annotations['info']['file_size'] = (self.data.shape[1], self.data.shape[0])


    @handle_exceptions
    def draw_point(self, color, size=8, key=None):

        point = self.canvas.axes.scatter(self.x, self.y, c=color, s=size)

        if self.mode == Mode.point:
            if self.point_location is not None:
                self.point_location.remove()
                self.canvas_objects[self.label_task].pop()
                self.point_location = None
                self.text.remove()
                self.text = None

            self.point_location = point

        elif self.mode == Mode.polygon:
            self.polygon.append(point)
            if len(self.polygon) > 2:
                self.finish_lesion_button.setEnabled(True)
        self.canvas.draw()

    @handle_exceptions
    def display(self):
        self.canvas.axes.clear()
        try:
            self.canvas.axes.imshow(self.data, cmap='gray',
                                    vmin=self.val_min, vmax=self.val_max)
            self.canvas.axes.axis('off')
            self.canvas.draw()
        except ValueError:
            self.canvas.axes.imshow(self.data, cmap='gray',
                                    vmin=self.val_min_orig, vmax=self.val_max_orig)
            self.canvas.axes.axis('off')
            self.canvas.draw()

    @handle_exceptions
    def mouse_move(self, event):
        if event.button and self.selected:
            if type(event.button) == str:
                return

            if self.file_extension != 'dcm':
                return

            button_number = event.button if type(event.button) is int else event.button.value
            if (button_number == 2 and
                    event.xdata is not None and
                    event.ydata is not None):
                sensitivity = 2.5
                x = event.xdata
                y = event.ydata
                dx = x - self.x
                dy = y - self.y
                new_min = self.val_min + sensitivity * dx
                new_max = self.val_max + sensitivity * dy
                if new_min < new_max:
                    if new_min >= self.data.min():
                        self.val_min = new_min
                    if new_max <= self.data.max():
                        self.val_max = new_max
                    self.display()

                self.x = x
                self.y = y

                # --- reset canvas objects ---
                self.canvas_objects = {'calcification': [], 'lesion': [], 'nipple': [],
                                       'muscle_cc': [], 'muscle_mlo': [], 'parenchyma': [],
                                       'imf': [], 'fold': [], 'clip': [], 'surgery': []}

    @handle_exceptions
    def mouse_click(self, event):
        # --- extract click coord ---
        if event.xdata is not None and event.ydata is not None:
            self.x = event.xdata
            self.y = event.ydata
        button_number = event.button if type(event.button) is int else event.button.value

        # --- left mouse click ---
        if button_number == 1:

            if self.mode == Mode.nothing:
                if self.selectable:
                    self.selected = not self.selected

                    if self.selected:
                        #self.color = "#6495ED"
                        self.color = "#FC5A50"
                        self.add_label_widget_us()


                    else:
                        self.color = "dimgray"
                        self.label_widget.setParent(None)

                    # draw background color
                    self.fig.patch.set_visible(True)
                    self.fig.patch.set_facecolor(self.color)
                    self.canvas.draw()

            else:
                if event.xdata is not None and event.ydata is not None:
                    self.x = event.xdata
                    self.y = event.ydata

                    if self.mode == Mode.polygon:
                        self.polygon_x.append(int(self.x))
                        self.polygon_y.append(int(self.y))
                        self.draw_point('red', size=5)

    @handle_exceptions
    def redraw_point(self, x, y, c='red', size=5, text=None):
        point = self.canvas.axes.scatter(x * self.data.shape[1],
                                         y * self.data.shape[0], c=c, s=size)
        if text:
            text_object = self.canvas.axes.annotate(text, (x * self.data.shape[1],y * self.data.shape[0]))
            return (point, text_object)
        else:
            return point

    @handle_exceptions
    def redraw(self, value=None, x=None):

        self.canvas_objects = {'lesion': []}

        def get_birads_color(birads_class):
            if birads_class == 2:
                c = 'green'
            elif birads_class == 3:
                c = 'yellow'
            elif birads_class in [4, 5]:
                c = 'red'
            else:
                c = None
            return c

        # --- redraw stack ---
        if self.mode == Mode.point:
            point = self.canvas.axes.scatter(self.point_x, self.point_y, c='red', s=10)
            self.text = self.canvas.axes.annotate('IMF', (self.point_x, self.point_y))
            self.point_location = point
            self.canvas_objects[self.label_task].append((point, self.text))

        elif self.mode == Mode.polygon:
            self.polygon = []
            for (x, y) in zip(self.polygon_x, self.polygon_y):
                point = self.canvas.axes.scatter(x, y, c='red', s=8)
                self.polygon.append(point)

        elif self.mode == Mode.roi:
            point = self.canvas.axes.scatter(self.point_x, self.point_y, c='red', s=8)
            self.point_location = point
            self.roi = []
            self.roi.append(point)

        elif self.mode == Mode.line:
            self.line = []
            for (x, y) in zip(self.line_x, self.line_y):
                point = self.canvas.axes.scatter(x, y, c='red', s=8)
                self.line.append(point)

        # --- lesion ---
        for lesion in self.annotations['lesion']:
            polygon = lesion['location']
            birads_class = lesion['birads_class']
            polygon_object = []
            for x,y in polygon:
                polygon_object.append(self.redraw_point(x, y, c=get_birads_color(birads_class)))
            polygon_x, polygon_y = zip(*polygon)
            polygon_x = [x * self.data.shape[1] for x in polygon_x]
            polygon_y = [y * self.data.shape[0] for y in polygon_y]

            polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c=get_birads_color(birads_class), alpha=0.5)
            text = self.canvas.axes.annotate('lesion', (polygon_x[0],polygon_y[0]))
            self.canvas_objects['lesion'].append((polygon_object, polygon_filling, text))

        try:
            self.canvas.draw()
        except ValueError:
            self.val_min = self.val_min_orig
            self.val_max = self.val_max_orig
            self.display()

    @handle_exceptions
    def draw_polygon(self, color='red'):
        self.last_filling = self.canvas.axes.fill(self.polygon_x, self.polygon_y, c=color, alpha=0.5)


        region = self.get_polygon_coords(self.polygon_x, self.polygon_y)
        self.text = self.canvas.axes.annotate(self.label_task, (self.polygon_x[0], self.polygon_y[0]))
        self.canvas_objects[self.label_task].append([self.polygon, self.last_filling, self.text])

        self.last_polygon = self.polygon
        self.last_polygon_x, self.last_polygon_y = self.polygon_x, self.polygon_y


        self.polygon = []
        self.polygon_x = []
        self.polygon_y = []
        self.canvas.draw()
        return region

    @handle_exceptions
    def reset_polygon(self, polygon, filling, text):
        for a in polygon:
            a.remove()
        filling[0].remove()
        text.remove()
        self.canvas.draw()

    @handle_exceptions
    def reset_location(self, point, text):
        point.remove()
        text.remove()
        self.canvas.draw()

    @handle_exceptions
    def get_points_inside(self, xs, ys):
        poly = list(zip(xs, ys))
        grid = np.zeros((self.data.shape[1], self.data.shape[0]), dtype=np.int8)
        mahotas.polygon.fill_polygon(poly, grid)
        indices = np.where(grid > 0)
        indices = list(zip(indices[0].tolist(), indices[1].tolist()))
        return indices

    @handle_exceptions
    def get_polygon_coords(self, xs, ys):
        x_new = []
        y_new = []
        for x, y in zip(xs, ys):
            x_new.append(x / self.data.shape[1])
            y_new.append(y / self.data.shape[0])

        poly_rel = list(zip(x_new, y_new))
        poly = list(zip(xs, ys))
        return poly_rel

    @handle_exceptions
    def add_label_widget_us(self):
        if self.screensize == 'big':
            fontsize = 12
            max_height = 35
        else:
            fontsize = 8
            max_height = 25

        self.label_widget = QtWidgets.QWidget()
        self.main_label_layout = QtWidgets.QVBoxLayout()
        self.label_widget.setLayout(self.main_label_layout)

        # main group box, style and layout
        self.group_box_lesion = QtWidgets.QGroupBox('')
        self.lesion_layout = QtWidgets.QVBoxLayout()
        self.group_box_lesion.setLayout(self.lesion_layout)
        self.group_box_lesion.setMinimumHeight(500)

        self.group_box_lesion.setFont(QFont("Arial", fontsize))
        self.group_box_lesion.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_lesion.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.lesion_label = QtWidgets.QLabel('Lesion')
        self.lesion_label.setFont(QFont("Arial", fontsize, QFont.Bold))
        self.lesion_label.setMaximumHeight(max_height)
        self.lesion_layout.addWidget(self.lesion_label, alignment=QtCore.Qt.AlignHCenter)

        # button widget
        self.lesion_button_widget = QtWidgets.QWidget()
        self.lesion_button_layout = QtWidgets.QHBoxLayout()
        self.lesion_button_widget.setLayout(self.lesion_button_layout)

        # lesion button
        self.add_lesion_button = QtWidgets.QPushButton('+')
        self.add_lesion_button.clicked.connect(self.lesion_task)
        self.lesion_button_layout.addWidget(self.add_lesion_button, alignment=QtCore.Qt.AlignTop)

        # lesion reset button
        self.reset_lesion_button = QtWidgets.QPushButton('Reset')
        self.reset_lesion_button.clicked.connect(lambda: self.reset_task(label_modality='lesion'))

        # lesion BIRADS combobox
        self.birads_autocomplete = AutocompleteCombobox(
            ['2 - BIRADS 2', '3 - BIRADS 3', '4 - BIRADS 4', '5 - BIRADS 5 '],
            parent=self, i=True, allow_duplicates=False
        )
        self.birads_autocomplete.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        self.birads_autocomplete.currentTextChanged.connect(self.update_birads)

        # lesion attributes
        self.lesion_attributes = QtWidgets.QWidget()
        self.lesion_attributes_layout = QtWidgets.QGridLayout()
        self.lesion_attributes.setLayout(self.lesion_attributes_layout)

        # add to main lesion layout
        self.lesion_layout.addWidget(self.lesion_button_widget)
        self.main_label_layout.addWidget(self.group_box_lesion)

        # --- Text Field ---
        # widget
        self.text_widget = QtWidgets.QWidget()
        self.text_layout = QtWidgets.QVBoxLayout()
        self.text_widget.setLayout(self.text_layout)
        self.text_widget.setStyleSheet("background: rgb(105,105,105)")


        self.text_button = QtWidgets.QPushButton('Add Notes')
        self.text_button.clicked.connect(self.text_task)
        self.text_layout.addWidget(self.text_button)
        self.text_button.setStyleSheet("background-color: rgb(70,70,70)")

        self.text_field = QtWidgets.QPlainTextEdit(self)

        self.main_label_layout.addWidget(self.text_widget)

        if self.file_extension == "dcm":
            # --- windowing widget ---
            self.windowing_widget = QtWidgets.QWidget()
            self.windowing_layout = QtWidgets.QHBoxLayout()
            self.windowing_widget.setLayout(self.windowing_layout)

            # --- redraw button ---
            self.redraw_button = QtWidgets.QPushButton('Redraw Canvas')
            self.windowing_layout.addWidget(self.redraw_button)
            self.redraw_button.clicked.connect(self.redraw)

            # --- reset windowing button ---
            self.reset_windowing_button = QtWidgets.QPushButton('Reset Windowing')
            self.windowing_layout.addWidget(self.reset_windowing_button)
            self.reset_windowing_button.clicked.connect(self.reset_windowing)

            # --- add windowing ---
            self.main_label_layout.addWidget(self.windowing_widget)

        self.canvas_layout.addWidget(self.label_widget)

    @handle_exceptions
    def text_task(self, end=False, save=False):
        if not end and not save:
            self.group_box_lesion.setMinimumHeight(300)
            self.text_widget.setObjectName("WidgetText")
            self.text_widget.setStyleSheet("QWidget#WidgetText { border: 2px solid rgb(100,149,237);}")

            # remove add button
            self.text_layout.removeWidget(self.text_button)
            self.text_button = None

            # add end button
            self.end_text = QtWidgets.QPushButton('-')
            self.end_text.clicked.connect(lambda : self.text_task(end=True))
            self.text_layout.addWidget(self.end_text)

            # Text field
            self.text_field = QtWidgets.QPlainTextEdit(self)
            self.text_layout.addWidget(self.text_field)
            if self.annotations['notes']:
                self.text_field.setPlainText(self.annotations['notes'])

            self.save_text = QtWidgets.QPushButton('Save')
            self.save_text.setStyleSheet("background-color: blue")
            self.save_text.clicked.connect(lambda: self.text_task(save=True))
            self.text_layout.addWidget(self.save_text, alignment=QtCore.Qt.AlignRight)

        else:
            self.group_box_lesion.setMinimumHeight(500)
            self.text_widget.setStyleSheet("background: rgb(105,105,105)")

            if save:
                if self.text_field.toPlainText() and len(self.text_field.toPlainText()) > 0:
                    self.annotations['notes'] = self.text_field.toPlainText()
                else:
                    self.annotations['notes'] = None

            self.text_button = QtWidgets.QPushButton('Add Notes')
            self.text_button.clicked.connect(self.text_task)
            if save and len(self.text_field.toPlainText()) > 0:
                self.text_button.setText('Edit Notes')

            self.text_layout.removeWidget(self.end_text)
            self.text_layout.removeWidget(self.text_field)
            self.text_layout.removeWidget(self.save_text)

            self.end_text = None
            self.text_field = None
            self.save_text = None


            self.text_layout.addWidget(self.text_button)
            self.text_button.setStyleSheet("background-color: rgb(70,70,70)")



    @handle_exceptions
    def lesion_task(self, value=None, end=False):
        self.selectable = False

        if self.mode == Mode.nothing:
            self.mode = Mode.polygon
            self.label_task = 'lesion'
            # initialize birads class

            self.annotations_lesion['birads_class'] = 2

            # remove add button
            self.lesion_button_layout.removeWidget(self.add_lesion_button)
            self.add_lesion_button = None

            #  add end lesion button
            # self.end_lesion = QtWidgets.QPushButton('▲')
            self.end_lesion = QtWidgets.QPushButton('-')
            self.end_lesion.clicked.connect(lambda: self.lesion_task(end=True))
            self.lesion_button_layout.addWidget(self.end_lesion, alignment=QtCore.Qt.AlignTop)

            # if reset button, remove
            self.lesion_button_layout.removeWidget(self.reset_lesion_button)
            self.reset_lesion_button = QtWidgets.QPushButton('Reset')
            self.reset_lesion_button.clicked.connect(lambda: self.reset_task(label_modality='lesion'))

            # open checkboxes and birads class for this lesion
            self.lesion_layout.addWidget(self.lesion_attributes)
            self.lesion_layout.addWidget(self.birads_autocomplete)
            self.add_attributes('lesion')

            self.finish_lesion_button = QtWidgets.QPushButton('Save')
            self.finish_lesion_button.setStyleSheet("background-color: blue")
            self.finish_lesion_button.clicked.connect(self.lesion_task)
            self.finish_lesion_button.setEnabled(False)
            self.lesion_layout.addWidget(self.finish_lesion_button, alignment=QtCore.Qt.AlignRight)

            # change style
            self.group_box_lesion.setObjectName("GroupBoxLesion")
            self.group_box_lesion.setStyleSheet("QGroupBox#GroupBoxLesion { border: 2px solid rgb(100,149,237);}")
            self.group_box_lesion.setTitle('')

        elif self.mode == Mode.polygon:
            self.mode = Mode.nothing

            def get_color(birads_class):
                if birads_class == 2:
                    c = 'green'
                elif birads_class == 3:
                    c = 'yellow'
                elif birads_class in [4, 5]:
                    c = 'red'
                else:
                    c = None
                return c

            # --- extract data ---
            # get and draw polygon
            if not end:
                self.annotations_lesion['location'] = self.draw_polygon(color=get_color(self.annotations_lesion['birads_class']))
                self.annotations_lesion['attributes'] = self.attribute_dict['lesion']
                self.annotations['lesion'].append(copy.deepcopy(self.annotations_lesion))

                for point in self.canvas_objects['lesion'][-1][0]:
                    point.set_color(get_color(self.annotations_lesion['birads_class']))

                self.canvas.draw()

            else:
                for point in self.polygon:
                    point.remove()


            # delete attribute checkboxes, reset attribute feature dict
            for i in reversed(range(self.lesion_attributes_layout.count())):
                self.lesion_attributes_layout.itemAt(i).widget().setParent(None)

            # delete finish button
            self.lesion_layout.removeWidget(self.finish_lesion_button)
            self.finish_lesion_button = None

            # reset dictionaries
            self.attribute_dict['lesion'] = self.attribute_dict['lesion'].fromkeys(self.attribute_dict['lesion'],
                                                                                   False)
            self.annotations_lesion = self.annotations_lesion.fromkeys(self.annotations_lesion, False)

            self.polygon = []
            self.polygon_x = []
            self.polygon_y = []

            # delete BIRADS combobox and create new one
            self.lesion_layout.removeWidget(self.birads_autocomplete)
            self.birads_autocomplete = AutocompleteCombobox(
                ['2 - BIRADS 2', '3 - BIRADS 3', '4 - BIRADS 4', '5 - BIRADS 5 '],
                parent=self, i=True, allow_duplicates=False
            )
            self.birads_autocomplete.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
            self.birads_autocomplete.currentTextChanged.connect(self.update_birads)

            self.lesion_button_layout.removeWidget(self.end_lesion)
            self.end_lesion = None

            # add add button
            self.add_lesion_button = QtWidgets.QPushButton('+')
            self.add_lesion_button.clicked.connect(self.lesion_task)
            self.lesion_button_layout.addWidget(self.add_lesion_button, alignment=QtCore.Qt.AlignTop)

            if self.annotations['lesion']:
                self.lesion_button_layout.addWidget(self.reset_lesion_button, alignment=QtCore.Qt.AlignTop)

            # change groupbox style
            self.group_box_lesion.setStyleSheet("background: rgb(75,75,75)")

            self.label_task = None
            self.canvas.draw()

    @handle_exceptions
    def reset_task(self, value=None, label_modality=None, x=None):

        if label_modality == 'lesion':
            self.annotations['lesion'] = []
            self.lesion_button_layout.removeWidget(self.reset_lesion_button)
            self.reset_lesion_button = QtWidgets.QPushButton('Reset')
            self.reset_lesion_button.clicked.connect(lambda: self.reset_task(label_modality='lesion'))

            for polygon, filling, text in self.canvas_objects['lesion']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['lesion'] = []

            self.selectable = True


    @handle_exceptions
    def add_attributes(self, label_modality):

        row = 0
        column = 0
        for i, attribute in enumerate(self.attributes[str(label_modality)]):
            if column == 2:
                column = 0
                row += 1
            checkbox = QtWidgets.QCheckBox(attribute)
            checkbox.setObjectName(attribute)

            checkbox.clicked.connect(lambda _, cb=checkbox: self.state_changed(cb, label_modality))
            self.lesion_attributes_layout.addWidget(checkbox, row, column)

            column += 1


    @handle_exceptions
    def update_birads(self, value):
        if value[0].isdigit() and value[0] in ['2','3','4','5']:
            self.annotations_lesion['birads_class'] = int(value[0])


    @handle_exceptions
    def state_changed(self, tickbox, label_modality):
        self.selectable = False
        key = tickbox.text()
        if tickbox.isChecked():
            self.attribute_dict[str(label_modality)][key] = True
        else:
            self.attribute_dict[str(label_modality)][key] = False

    @handle_exceptions
    def reset_windowing(self, value=None):
        self.val_min, self.val_max = self.val_min_orig, self.val_max_orig
        self.display()
        self.redraw()
