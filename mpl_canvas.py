import numpy as np
from settings import handle_exceptions
from PyQt5.QtGui import QColor
import mahotas
from PyQt5.QtGui import *
from PyQt5.QtCore import *
from PyQt5 import QtWidgets, QtCore
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
import copy
from itertools import cycle

from util_widgets import AutocompleteCombobox
from modes import Mode


class MplCanvas(QtWidgets.QWidget):
    """
    Canvas Widget holding a single DICOM plot and label widgets (tickboxes, ComboBox etc)
    """

    def __init__(self, parent=None, modality=None, language=None, dicom_file=None, screen_size=None, width=3, height=2, dpi=100):
        super(MplCanvas, self).__init__()
        self.parent = parent

        # plot
        self.fig = Figure(figsize=(width, height), dpi=dpi)
        self.canvas = FigureCanvas(self.fig)

        # manage screensize
        self.screensize = screen_size

        # pydicom data
        self.data = None
        self.dicom_file = dicom_file
        self.file_extension = None
        self.projection_cc = None
        self.projection_mlo = None

        # language setting
        self.language = language


        # windowing
        self.val_min = None
        self.val_max = None
        self.val_min_orig = None
        self.val_max_orig = None

        # manage CT / Tomo / Mammography
        self.modality = modality
        self.left_right = None


        # manage object detection mode
        self.mode = Mode.nothing
        self.label_task = None
        self.last_task = None
        self.last_mode = Mode.nothing

        # manage canvas locations / objects
        self.x = None
        self.y = None
        self.point_x = None
        self.point_y = None
        self.polygon_x = []
        self.polygon_y = []
        self.polygon = []
        self.roi_x = []
        self.roi_y = []
        self.roi_coords = []
        self.roi = []
        self.line_x = []
        self.line_y = []
        self.line = []
        self.point_location = None
        self.location_coords = None

        # matplotlib objects to remove them in case of a reset
        self.canvas_objects = {'calcification': [], 'lesion': [], 'lymphnode': [], 'nipple': [],
                               'muscle_cc': [], 'muscle_mlo': [], 'parenchyma': [],
                               'imf': [], 'fold': [], 'clip': [], 'surgery': []}

        # handle depicted state for quality
        self.choose_depicted = False
        self.depicted = cycle(['depicted', 'partially depicted', 'not depicted'])
        self.depicted_state = 'not depicted'
        self.density_classification = False

        # groupboxes disable / enable
        self.groupboxes = []

        # holds attributes
        self.attribute_dict = {}

        # final annotations
        self.annotations = {}


         # --- annotations ---
        self.annotations['info'] = {'file_name': self.dicom_file, 'file_size': None, 'projection': None, 'mammo': None, 'tomo': None,
                                    'magnification': None,'dicom_information': {}}
        self.annotations['diagnostics'] = {'lesion': [], 'calcification': [], 'lymphnode':[], 'density': None}
        self.annotations['quality'] = {'cc': None, 'mlo': None}
        self.annotations['post_op'] = {'clip': [], 'implant': None, 'surgery': []}
        self.annotations['notes'] = None

        # --- dictionaries for sub annotations ---
        self.annotations_lesion = {'birads_class': None, 'location': None, 'attributes': None}
        self.annotations_calcification = {'birads_class': None, 'location': None, 'attributes': None}
        self.annotations_lymphnodes = {'location': None}

        self.annotations_nipple_cc = {'depicted': None, 'location': None}
        self.annotations_nipple_mlo = {'depicted': None, 'location': None}
        self.annotations_muscle_cc = {'depicted': None, 'location': None}
        self.annotations_muscle_mlo = {'depicted': None, 'location': None}
        # self.annotations_muscle_mlo = {'location': None}
        self.annotations_parenchyma_cc = {'depicted': None, 'location': None}
        self.annotations_parenchyma_mlo = {'depicted': None, 'location': None}
        self.annotations_imf = {'depicted': None, 'location': None}
        self.annotations_folds = {'location': None, 'state': None}
        self.annotations_clip = {'location': None}
        self.annotations_surgery = {'location': None}

        self.annotations_cc = {'nipple': self.annotations_nipple_cc, 'muscle': self.annotations_muscle_cc,
                               'parenchyma': self.annotations_parenchyma_cc, 'fold': []}
        self.annotations_mlo = {'nipple': self.annotations_nipple_mlo, 'muscle': self.annotations_muscle_mlo,
                                'parenchyma': self.annotations_parenchyma_mlo, 'imf': self.annotations_imf, 'fold': [], 'height': None}

        self.annotations['quality']['cc'] = self.annotations_cc
        self.annotations['quality']['mlo'] = self.annotations_mlo

        # --- set attributes ---
        if self.language == 'German':
            self.attributes = {'lesion': ['Ovale Form', 'Runde Form', 'Irrgeuläre Form',
                                        'Umschriebener Rand', 'Verdeckter Rand', 'Mikrobulierter Rand',
                                        'Unscharfer Rand', 'Spikulierter Rand', 'Vermehrte Dichte', 'Gleiche Dichte',
                                        'Niedrige Dichte', 'Fett enhaltend'],
                            'calcification': ['Haut', 'Vaskulär', 'Grob', 'Gross Stäbchenförmig',
                                                'Rund', 'Randverkalkungen', 'Dystroph', 'Kalkmilch', 'Nahtmaterial',
                                                'Amorph', 'Grob heterogene', 'Fein pleomorph', 'Fein linear',
                                                'Diffuse Verteilung', 'Regionale Verteilung', 'Gruppierte Verteilung',
                                                'Lineare Verteilung', 'Segmentale Verteilung', 'Monomorph', 'Punktförmig']
                            }
        elif self.language == 'English': 
            self.attributes = {'lesion': ['oval shape', 'round shape', 'irregular shape',
                                        'circumscribed margin', 'obscured margin', 'microlobulated margin',
                                        'indistinct margin', 'spiculated margin', 'high density', 'equal density',
                                        'low density', 'fat-containing'],
                            'calcification': ['skin', 'vascular', 'coarse', 'large rod-like',
                                                'round', 'rim', 'dystrophic', 'milk of calcium', 'suture',
                                                'amorphous', 'coarse heterogeneous', 'fine pleomorphic', 'fine linear (branching)',
                                                'diffuse distribution', 'regional distribution', 'grouped distribution',
                                                'linear distribution', 'segmental distribution', 'monomorph', 'punctiform']
                            }

        # --- add attribute categories to dictionary ---
        self.attribute_dict['calcification'] = dict(zip(self.attributes['calcification'],
                                        [False for i in range(len(self.attributes['calcification']))]))

        self.attribute_dict['lesion'] = dict(zip(self.attributes['lesion'],
                                            [False for i in range(len(self.attributes['lesion']))]))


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
        if self.projection_cc:
            self.annotations['info']['projection'] = 'cc'
        if self.projection_mlo:
            self.annotations['info']['projection'] = 'mlo'

        if self.modality == 'Mammography':
            self.annotations['info']['modality'] = self.modality_mammo_tomo
        elif self.modality == 'Breast CT':
            self.annotations['info']['modality'] = 'null'


        self.annotations['info']['left_right'] = self.left_right

            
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
            self.last_point = self.point_location
            self.point_x = self.x
            self.point_y = self.y

            if self.label_task == 'imf':
                self.finish_imf.setEnabled(True)
                self.text = self.canvas.axes.annotate('IMF', (self.x, self.y))
                self.canvas_objects[self.label_task].append((point, self.text))

        elif self.mode == Mode.polygon:
            self.polygon.append(point)

            if self.label_task == 'calcification':
                if self.calc_form == 'point':
                    self.finish_calc_button.setEnabled(True)
                else:
                    if len(self.polygon) > 2:
                        self.finish_calc_button.setEnabled(True)

            if self.label_task == 'clip':

                if len(self.polygon) > 2:
                    self.finish_clip_button.setEnabled(True)

            if len(self.polygon) > 2:
                if self.label_task == 'lesion':
                    self.finish_lesion_button.setEnabled(True)
                if self.label_task == 'lymphnode':
                    self.finish_lymphnode_button.setEnabled(True)
                if self.label_task == 'muscle_cc':
                    self.save_muscle.setEnabled(True)
                if self.label_task == 'muscle_mlo':
                    self.save_muscle.setEnabled(True)
                if self.label_task == 'parenchyma':
                    self.finish_location_parenchyma.setEnabled(True)
                if self.label_task == 'fold':
                    self.finish_folds_button.setEnabled(True)
                if self.label_task == 'clip':
                    self.finish_clip_button.setEnabled(True)
                if self.label_task == 'surgery':
                    self.finish_surgery_button.setEnabled(True)

        elif self.mode == Mode.roi:
            if self.point_location is not None:
                self.point_location.remove()
                self.point_location = None
                self.roi_coords = []
                self.roi = []

            self.point_location = point
            self.point_x = self.x
            self.point_y = self.y
            self.roi.append(point)

            if self.label_task == 'nipple':
                point_ul = (self.x - 0.1 * self.data.shape[1], self.y - 0.1 * self.data.shape[0])
                point_ur = (self.x + 0.1 * self.data.shape[1], self.y - 0.1 * self.data.shape[0])
                point_ll = (self.x - 0.1 * self.data.shape[1], self.y + 0.1 * self.data.shape[0])
                point_lr = (self.x + 0.1 * self.data.shape[1], self.y + 0.1 * self.data.shape[0])

                self.finish_location_nipple.setEnabled(True)

            self.roi_coords = [point_ul, point_ur, point_lr, point_ll]

        # elif self.mode == Mode.line:
        #     if len(self.line) > 1:
        #         self.line[0].remove()
        #         self.line.pop(0)
        #
        #     self.line.append(point)
        #     if len(self.line) > 1:
        #         self.save_muscle_mlo.setEnabled(True)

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
            self.val_min, self.val_max = self.val_min_orig, self.val_max_orig
            self.canvas.axes.imshow(self.data, cmap='gray',
                                    vmin=self.val_min, vmax=self.val_max)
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
                self.canvas_objects = {'calcification': [], 'lesion': [], 'lymphnode': [], 'nipple': [],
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
            if not self.choose_depicted:
                if self.mode == Mode.nothing:
                    if self.selectable:
                        self.selected = not self.selected

                        if self.selected:
                            #self.color = "#6495ED"
                            self.color = "#FC5A50"
                            self.add_label_widget_mammo()

                        else:
                            self.color = "dimgray"
                            self.annotation_widget.setParent(None)

                        # draw background color
                        self.fig.patch.set_visible(True)
                        self.fig.patch.set_facecolor(self.color)
                        self.canvas.draw()

                else:
                    if event.xdata is not None and event.ydata is not None:
                        self.x = event.xdata
                        self.y = event.ydata

                        if self.mode == Mode.point:
                            x = self.x / self.data.shape[1]
                            y = self.y / self.data.shape[0]
                            self.location_coords = (x, y)

                            self.draw_point('red', size=10)

                        if self.mode == Mode.roi:
                            self.draw_point('red')

                        elif self.mode == Mode.polygon:
                            self.polygon_x.append(int(self.x))
                            self.polygon_y.append(int(self.y))
                            self.draw_point('red', size=5)

                        elif self.mode == Mode.line:
                            if len(self.line_x) > 1:
                                self.line_x.pop(0)
                            if len(self.line_y) > 1:
                                self.line_y.pop(0)

                            self.line_x.append(int(self.x))
                            self.line_y.append(int(self.y))
                            self.draw_point('red', size=5)

            else:
                if self.last_mode == Mode.point:
                    self.depicted_state = next(self.depicted)

                    if self.depicted_state == 'depicted':
                        color = 'green'

                    elif self.depicted_state == 'partially depicted':
                        if self.last_task == 'imf':
                            color = 'red'
                        else:
                            color = 'yellow'
                    elif self.depicted_state == 'not depicted':
                        color = 'red'

                    self.last_point.set_color(c=color)


                if self.last_mode == Mode.polygon:
                    self.depicted_state = next(self.depicted)
                    if self.depicted_state == 'depicted' or self.depicted_state == 'small':
                        for point in self.last_polygon:
                            point.set_color('green')
                        self.last_filling[0].set_color(c='green')

                    elif self.depicted_state == 'partially depicted' or self.depicted_state == 'medium':
                        if self.last_task == 'parenchyma':
                            color = 'red'
                        else:
                            color = 'yellow'

                        for point in self.last_polygon:
                            point.set_color(color)
                        self.last_filling[0].set_color(c=color)

                    elif self.depicted_state == 'not depicted' or self.depicted_state == 'severe':
                        for point in self.last_polygon:
                            point.set_color('red')
                        self.last_filling[0].set_color(c='red')

                if self.last_mode == Mode.roi:
                    self.depicted_state = next(self.depicted)
                    if self.depicted_state == 'depicted':
                        for point in self.last_roi:
                            point.set_color('green')
                        self.last_roi_filling[0].set_color(c='green')

                    elif self.depicted_state == 'partially depicted':
                        for point in self.last_roi:
                            point.set_color('yellow')
                        self.last_roi_filling[0].set_color(c='yellow')

                    elif self.depicted_state == 'not depicted':
                        for point in self.last_roi:
                            point.set_color('red')
                        self.last_roi_filling[0].set_color(c='red')

                elif self.last_mode == Mode.line:
                    self.depicted_state = next(self.depicted)
                    if self.depicted_state == 'depicted':
                        for point in self.last_line:
                            point.set_color('green')
                        self.last_line_filling[0].set_color('green')

                    elif self.depicted_state == 'partially depicted':
                        for point in self.last_line:
                            point.set_color('yellow')
                        self.last_line_filling[0].set_color('yellow')

                    elif self.depicted_state == 'not depicted':
                        for point in self.last_line:
                            point.set_color('red')
                        self.last_line_filling[0].set_color('red')

                self.canvas.draw()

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

        self.canvas_objects = {'calcification': [], 'lesion': [], 'lymphnode': [], 'nipple': [],
                               'muscle_cc': [], 'muscle_mlo': [], 'parenchyma': [],
                               'imf': [], 'fold': [], 'clip': [], 'surgery': []}

        def get_birads_color(birads_class):
            if birads_class == 2:
                c = 'green'
            elif birads_class == 3:
                c = 'yellow'
            elif birads_class in [4, 5]:
                c = 'red'
            else:
                raise ValueError('Found no BIRADS label.')
            return c

        def get_birads_color_string(birads_class):
            if birads_class == '2':
                c = 'green'
            elif birads_class == '3':
                c = 'yellow'
            elif birads_class in ['4', '4a', '4b', '4c', '5']:
                c = 'red'
            else:
                raise ValueError('Found no BIRADS label.')
            return c

        def get_sus_color(s):
            if s:
                c = 'red'
            elif not s:
                c = 'green'
            else:
                raise ValueError('Found no suspicious label.')
            return c

        def depicted_color(d, parenchyma=False):
            if d == 'depicted' or d == 'small':
                c = 'green'
            elif d == 'partially depicted' or d == 'medium':
                if parenchyma:
                    c = 'red'
                else:
                    c = 'yellow'
            elif d == 'not depicted' or d == 'severe':
                c = 'red'
            else:
                c = 'red'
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


        # --- calcification ---
        if not type(self.annotations['diagnostics']['calcification']) == str:
            for calcification in self.annotations['diagnostics']['calcification']:
                polygon = calcification['location']
                birads_class = calcification['birads_class']

                polygon_object = []
                for x, y in polygon:
                    polygon_object.append(self.redraw_point(x, y, c=get_birads_color_string(birads_class)))
                polygon_x, polygon_y = zip(*polygon)
                polygon_x = [x * self.data.shape[1] for x in polygon_x]
                polygon_y = [y * self.data.shape[0] for y in polygon_y]

                polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c=get_birads_color_string(birads_class), alpha=0.5)
                text = self.canvas.axes.annotate('calcification', (polygon_x[0], polygon_y[0]))
                self.canvas_objects['calcification'].append((polygon_object, polygon_filling, text))

        # --- lesion ---
        if not type(self.annotations['diagnostics']['lesion']) == str:
            for lesion in self.annotations['diagnostics']['lesion']:
                polygon = lesion['location']
                birads_class = lesion['birads_class']
                polygon_object = []
                for x, y in polygon:
                    polygon_object.append(self.redraw_point(x, y, c=get_birads_color_string(birads_class)))
                polygon_x, polygon_y = zip(*polygon)
                polygon_x = [x * self.data.shape[1] for x in polygon_x]
                polygon_y = [y * self.data.shape[0] for y in polygon_y]

                polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c=get_birads_color_string(birads_class), alpha=0.5)
                text = self.canvas.axes.annotate('lesion', (polygon_x[0], polygon_y[0]))
                self.canvas_objects['lesion'].append((polygon_object, polygon_filling, text))

        # --- lesion ---
        if not type(self.annotations['diagnostics']['lymphnode']) == str:
            for lymphnode in self.annotations['diagnostics']['lymphnode']:
                polygon = lymphnode['location']

                polygon_object = []
                for x, y in polygon:
                    polygon_object.append(self.redraw_point(x, y, c='red'))
                polygon_x, polygon_y = zip(*polygon)
                polygon_x = [x * self.data.shape[1] for x in polygon_x]
                polygon_y = [y * self.data.shape[0] for y in polygon_y]

                polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y,
                                                        c='red', alpha=0.5)
                text = self.canvas.axes.annotate('lymphnode', (polygon_x[0], polygon_y[0]))
                self.canvas_objects['lymphnode'].append((polygon_object, polygon_filling, text))

        # --- nipple ---
        for projection in ['cc', 'mlo']:
            nipple = self.annotations['quality'][projection]['nipple']['location']
            depicted = self.annotations['quality'][projection]['nipple']['depicted']

            if self.choose_depicted:
                color = depicted_color(d=self.depicted_state)
            else:
                color = depicted_color(depicted)

            if nipple:
                x = nipple[0]
                y = nipple[1]
                ul = ((x * self.data.shape[1] - 0.1 * self.data.shape[1]) / self.data.shape[1], (y * self.data.shape[0] - 0.1 * self.data.shape[0])/ self.data.shape[0])
                ur = ((x * self.data.shape[1] + 0.1 * self.data.shape[1]) / self.data.shape[1], (y * self.data.shape[0] - 0.1 * self.data.shape[0])/ self.data.shape[0])
                ll = ((x * self.data.shape[1] - 0.1 * self.data.shape[1]) / self.data.shape[1], (y * self.data.shape[0] + 0.1 * self.data.shape[0])/ self.data.shape[0])
                lr = ((x * self.data.shape[1] + 0.1 * self.data.shape[1]) / self.data.shape[1], (y * self.data.shape[0] + 0.1 * self.data.shape[0])/ self.data.shape[0])
                roi_object = []
                roi_object.append(self.redraw_point(x, y, c=color))
                #self.canvas.draw()

                roi_coords = [ul, ur, lr, ll]

                for x, y in roi_coords:
                    roi_object.append(self.redraw_point(x, y, c=color))

                roi_x, roi_y = zip(*roi_coords)
                roi_x = [x * self.data.shape[1] for x in roi_x]
                roi_y = [y * self.data.shape[0] for y in roi_y]
                roi_filling = self.canvas.axes.fill(roi_x, roi_y, c=color, alpha=0.5)
                text = self.canvas.axes.annotate('nipple', (roi_x[1], roi_y[1]))
                self.canvas_objects['nipple'].append([roi_object, roi_filling, text])

        # --- muscle cc ---
        muscle = self.annotations['quality']['cc']['muscle']['location']
        depicted = self.annotations['quality']['cc']['muscle']['depicted']

        if muscle:
            polygon_object = []
            for x,y in muscle:
                polygon_object.append(self.redraw_point(x, y, c='red'))
            polygon_x, polygon_y = zip(*muscle)
            polygon_x = [x * self.data.shape[1] for x in polygon_x]
            polygon_y = [y * self.data.shape[0] for y in polygon_y]

            polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c='red', alpha=0.5)
            text = self.canvas.axes.annotate('muscle_cc', (polygon_x[0], polygon_y[0]))
            self.canvas_objects['muscle_cc'].append([polygon_object, polygon_filling, text])

        # --- muscle mlo ---
        if muscle:
            polygon_object = []
            for x,y in muscle:
                polygon_object.append(self.redraw_point(x, y, c='red'))
            polygon_x, polygon_y = zip(*muscle)
            polygon_x = [x * self.data.shape[1] for x in polygon_x]
            polygon_y = [y * self.data.shape[0] for y in polygon_y]

            polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c='red', alpha=0.5)
            text = self.canvas.axes.annotate('muscle_mlo', (polygon_x[0], polygon_y[0]))
            self.canvas_objects['muscle_cc'].append([polygon_object, polygon_filling, text])

        # muscle = self.annotations['quality']['mlo']['muscle']['location']
        #
        # if muscle:
        #     line_object = []
        #     for x,y in muscle:
        #         line_object.append(self.redraw_point(x, y, c='red'))
        #
        #     line_x, line_y = zip(*muscle)
        #     line_x = [x * self.data.shape[1] for x in line_x]
        #     line_y = [y * self.data.shape[0] for y in line_y]
        #     line_filling = self.canvas.axes.plot(line_x, line_y, c='red', alpha=0.5)
        #     text = self.canvas.axes.annotate('muscle_mlo', (line_x[0], line_y[0]))
        #     self.canvas_objects['muscle_mlo'].append([line_object, line_filling, text])

        # --- parenchyma ---
        for projection in ['cc', 'mlo']:
            parenchyma = self.annotations['quality'][projection]['parenchyma']['location']
            depicted = self.annotations['quality'][projection]['parenchyma']['depicted']
            if self.choose_depicted:
                color = depicted_color(d=self.depicted_state, parenchyma=True)
            else:
                color = depicted_color(depicted, parenchyma=True)


            if parenchyma:
                polygon_object = []
                for x, y in parenchyma:
                    polygon_object.append(self.redraw_point(x, y, c=color))
                polygon_x, polygon_y = zip(*parenchyma)
                polygon_x = [x * self.data.shape[1] for x in polygon_x]
                polygon_y = [y * self.data.shape[0] for y in polygon_y]

                polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c=color, alpha=0.5)
                text = self.canvas.axes.annotate('parenchyma', (polygon_x[0], polygon_y[0]))
                self.canvas_objects['parenchyma'].append([polygon_object, polygon_filling, text])

        # --- imf ---

        imf = self.annotations['quality']['mlo']['imf']['location']
        depicted = self.annotations['quality']['mlo']['imf']['depicted']
        if self.choose_depicted:
            color = depicted_color(d=self.depicted_state)
        else:
            color = depicted_color(depicted)

        if imf:
            point = self.redraw_point(imf[0], imf[1], c=color, size=10)
            text = self.canvas.axes.annotate('IMF', (imf[0] * self.data.shape[1], imf[1] * self.data.shape[0]))
            self.canvas_objects['imf'].append([point, text])

        # --- folds ---

        #stack
        if self.choose_depicted:
            polygon = self.annotations_folds['location']
            color = depicted_color(d=self.depicted_state)

            if polygon:
                polygon_object = []
                for x, y in polygon:
                    polygon_object.append(self.redraw_point(x, y, c=color))
                polygon_x, polygon_y = zip(*polygon)
                polygon_x = [x * self.data.shape[1] for x in polygon_x]
                polygon_y = [y * self.data.shape[0] for y in polygon_y]

                polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c=color, alpha=0.5)
                text = self.canvas.axes.annotate('fold', (polygon_x[0], polygon_y[0]))
                self.canvas_objects['fold'].append([polygon_object, polygon_filling, text])

        #annotations saved

        for projection in ['cc', 'mlo']:
            if not type(self.annotations['quality'][projection]['fold']) == str:
                for fold in self.annotations['quality'][projection]['fold']:
                    polygon = fold['location']
                    state = fold['state']
                    color = depicted_color(d=state)

                    polygon_object = []
                    for x, y in polygon:
                        polygon_object.append(self.redraw_point(x, y, c=color))
                    polygon_x, polygon_y = zip(*polygon)
                    polygon_x = [x * self.data.shape[1] for x in polygon_x]
                    polygon_y = [y * self.data.shape[0] for y in polygon_y]

                    polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c=color, alpha=0.5)
                    text = self.canvas.axes.annotate('fold', (polygon_x[0], polygon_y[0]))
                    self.canvas_objects['fold'].append([polygon_object, polygon_filling, text])

        # --- clips ---
        if not type(self.annotations['post_op']['clip']) == str:
            for clip in self.annotations['post_op']['clip']:
                polygon = clip['location']

                polygon_object = []
                for x, y in polygon:
                    polygon_object.append(self.redraw_point(x, y, c='red'))
                polygon_x, polygon_y = zip(*polygon)
                polygon_x = [x * self.data.shape[1] for x in polygon_x]
                polygon_y = [y * self.data.shape[0] for y in polygon_y]

                polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c='red', alpha=0.5)
                text = self.canvas.axes.annotate('clip', (polygon_x[0], polygon_y[0]))
                self.canvas_objects['clip'].append([polygon_object, polygon_filling, text])

        # --- surgery ---
        if not type(self.annotations['post_op']['surgery']) == str:
            for surgery in self.annotations['post_op']['surgery']:
                polygon = surgery['location']

                polygon_object = []
                for x, y in polygon:
                    polygon_object.append(self.redraw_point(x, y, c='red'))
                polygon_x, polygon_y = zip(*polygon)
                polygon_x = [x * self.data.shape[1] for x in polygon_x]
                polygon_y = [y * self.data.shape[0] for y in polygon_y]

                polygon_filling = self.canvas.axes.fill(polygon_x, polygon_y, c='red', alpha=0.5)
                text = self.canvas.axes.annotate('surgery', (polygon_x[0], polygon_y[0]))
                self.canvas_objects['surgery'].append([polygon_object, polygon_filling, text])

        try:
            self.canvas.draw()
        except ValueError:
            self.val_min = self.val_min_orig
            self.val_max = self.val_max_orig
            self.display()

    @handle_exceptions
    def reset_everything(self, value=None):

        self.groupboxes = []

        # --- reset annotations ---
        self.annotations['diagnostics'] = {'lesion': [], 'calcification': [], 'lymphnode': [], 'density': None}
        self.annotations['quality'] = {'cc': None, 'mlo': None}
        self.annotations['notes'] = None

        # --- dictionaries for sub annotations ---
        self.annotations_lesion = {'birads_class': None, 'location': None, 'attributes': None}
        self.annotations_calcification = {'birads_class': None, 'location': None, 'attributes': None}

        self.annotations_nipple_cc = {'depicted': None, 'location': None}
        self.annotations_nipple_mlo = {'depicted': None, 'location': None}
        self.annotations_muscle_cc = {'depicted': None, 'location': None}
        self.annotations_parenchyma_cc = {'depicted': None, 'location': None}
        self.annotations_parenchyma_mlo = {'depicted': None, 'location': None}
        # self.annotations_muscle_mlo = {'location': None}
        self.annotations_imf = {'depicted': None, 'location': None}

        self.annotations_cc = {'nipple': self.annotations_nipple_cc, 'muscle': self.annotations_muscle_cc,
                               'parenchyma': self.annotations_parenchyma_cc, 'fold': []}
        self.annotations_mlo = {'nipple': self.annotations_nipple_mlo, 'muscle': self.annotations_muscle_mlo,
                                'parenchyma': self.annotations_parenchyma_mlo, 'imf': self.annotations_imf, 'fold': [],
                                'height': None}

        self.annotations['quality']['cc'] = self.annotations_cc
        self.annotations['quality']['mlo'] = self.annotations_mlo


        # --- set attributes ---
        # if self.language == 'German':
        #     self.attributes = {'lesion': ['Ovale Form', 'Runde Form', 'Irrgeuläre Form',
        #                                 'Umschriebener Rand', 'Verdeckter Rand', 'Mikrobulierter Rand',
        #                                 'Unscharfer Rand', 'Spikulierter Rand', 'Vermehrte Dichte', 'Gleiche Dichte',
        #                                 'Niedrige Dichte', 'Fett enhaltend'],
        #                     'calcification': ['Haut', 'Vaskulär', 'Grob', 'Gross Stäbchenförmig',
        #                                         'Rund', 'Randverkalkungen', 'Dystroph', 'Kalkmilch', 'Nahtmaterial',
        #                                         'Amorph', 'Grob heterogene', 'Fein pleomorph', 'Fein linear',
        #                                         'Diffuse Verteilung', 'Regionale Verteilung', 'Gruppierte Verteilung',
        #                                         'Lineare Verteilung', 'Segmentale Verteilung', 'Monomorph', 'Punktförmig']
        #                     }
        # elif self.language == 'English': 
        #     self.attributes = {'lesion': ['oval shape', 'round shape', 'irregular shape',
        #                                 'circumscribed margin', 'obscured margin', 'microlobulated margin',
        #                                 'indistinct margin', 'spiculated margin', 'high density', 'equal density',
        #                                 'low density', 'fat-containing'],
        #                     'calcification': ['skin', 'vascular', 'coarse', 'large rod-like',
        #                                         'round', 'rim', 'dystrophic', 'milk of calcium', 'suture',
        #                                         'amorphous', 'coarse heterogeneous', 'fine pleomorphic', 'fine linear (branching)',
        #                                         'diffuse distribution', 'regional distribution', 'grouped distribution',
        #                                         'linear distribution', 'segmental distribution', 'monomorph', 'punctiform']
        #                     }

        # --- add attribute categories to dictionary ---
        self.attribute_dict['calcification'] = dict(zip(self.attributes['calcification'],
                                                        [False for i in range(len(self.attributes['calcification']))]))

        self.attribute_dict['lesion'] = dict(zip(self.attributes['lesion'],
                                                 [False for i in range(len(self.attributes['lesion']))]))

        # --- reset canvas objects ---
        self.canvas_objects = {'calcification': [], 'lesion': [], 'lymphnode': [], 'nipple': [],
                               'muscle_cc': [], 'muscle_mlo': [], 'parenchyma': [],
                               'imf': [], 'fold': [], 'clip': [], 'surgery': []}

        # --- redraw canvas ---
        self.display()

        # --- reset annotation widget ---
        self.canvas_layout.removeWidget(self.annotation_widget)
        self.add_label_widget_mammo()

        self.selectable = True

        self.mode = Mode.nothing
        self.label_task = None
        self.last_mode = Mode.nothing
        self.x = None
        self.y = None
        self.polygon_x = []
        self.polygon_y = []
        self.polygon = []
        self.line_x = []
        self.line_y = []
        self.line = []
        self.point_location = None
        self.location_coords = None

        self.choose_depicted = False


    @handle_exceptions
    def draw_polygon(self, color='red'):
        self.last_filling = self.canvas.axes.fill(self.polygon_x, self.polygon_y, c=color, alpha=0.5)

        region = self.get_polygon_coords(self.polygon_x, self.polygon_y)
        self.text = self.canvas.axes.annotate(self.label_task, (self.polygon_x[0], self.polygon_y[0]))
        self.canvas_objects[self.label_task].append([self.polygon, self.last_filling, self.text])

        self.last_polygon = self.polygon
        self.last_polygon_x, self.last_polygon_y = self.polygon_x, self.polygon_y
        return region

    @handle_exceptions
    def draw_line(self, color='red'):
        self.last_line_filling = self.canvas.axes.plot(self.line_x, self.line_y, c=color, alpha=0.5)
        region = self.get_polygon_coords(self.line_x, self.line_y)
        y0 = region[0][1]
        y1 = region[1][1]
        if y0 > y1:
            region = region[::-1]
            self.text = self.canvas.axes.annotate(self.label_task, (self.line_x[1], self.line_y[1]))
        else:
            self.text = self.canvas.axes.annotate(self.label_task, (self.line_x[0], self.line_y[0]))
        self.canvas_objects[self.label_task].append([self.line, self.last_line_filling, self.text])
        self.last_line = self.line
        self.last_line_x, self.last_line_y = self.line_x, self.line_y
        self.line = []
        self.line_x = []
        self.line_y = []

        self.canvas.draw()
        return region

    @handle_exceptions
    def draw_roi(self, color='red'):
        for x, y in self.roi_coords:
            point = self.canvas.axes.scatter(x, y, c=color, s=1)
            self.roi.append(point)

        self.roi_x, self.roi_y = zip(*self.roi_coords)
        self.last_roi_filling = self.canvas.axes.fill(self.roi_x, self.roi_y, c=color, alpha=0.5)

        # ul, lr point
        # region = [(self.roi_coords[0][0] / self.data.shape[1], self.roi_coords[0][1] / self.data.shape[0])
        #            , (self.roi_coords[2][0] / self.data.shape[1], self.roi_coords[2][1] / self.data.shape[0])]

        ul = (self.roi_coords[0][0] / self.data.shape[1], self.roi_coords[0][1] / self.data.shape[0])
        lr = (self.roi_coords[2][0] / self.data.shape[1], self.roi_coords[2][1] / self.data.shape[0])

        middle = (ul[0] + (lr[0] - ul[0] )/ 2 , ul[1] + (lr[1] - ul[1]) / 2)
        region = middle

        self.text = self.canvas.axes.annotate(self.label_task, (self.roi_x[1], self.roi_y[1]))
        self.canvas_objects[self.label_task].append([self.roi, self.last_roi_filling, self.text])
        self.last_roi = self.roi
        self.last_roi_x, self.last_roi_y = self.roi_x, self.roi_y
        self.roi = []
        self.roi_coords = []
        self.roi_x = []
        self.roi_y = []
        self.point_location = None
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
    def add_label_widget_mammo(self):
        self.groupboxes = []

        if self.screensize == 'big':
            fontsize_headline = 16
            fontsize_gb = 12
        else:
            fontsize_headline = 10
            fontsize_gb = 8

        # create label widget and layout
        self.annotation_widget = QtWidgets.QWidget()
        self.annotation_layout = QtWidgets.QVBoxLayout()
        self.annotation_widget.setLayout(self.annotation_layout)

        # add to main canvas layout
        self.canvas_layout.addWidget(self.annotation_widget)

        # Magnification Checkbox
        self.magnification_widget = QtWidgets.QWidget()
        self.magnification_widget_layout = QtWidgets.QVBoxLayout()
        self.magnification_widget.setLayout(self.magnification_widget_layout)
        self.magnification_widget.setStyleSheet("background: rgb(70, 70, 70)")

        # diagnostics label
        self.magnification_label = QtWidgets.QLabel("Image Information")
        self.magnification_label.setAlignment(Qt.AlignTop)
        self.magnification_label.setAlignment(Qt.AlignLeft)
        self.magnification_label.setFont(QFont("Arial", fontsize_headline, QFont.Bold))
        self.magnification_widget_layout.addWidget(self.magnification_label)

        magnification_checkbox = QtWidgets.QCheckBox('Magnification')
        magnification_checkbox.stateChanged.connect(self.update_magnification)
        self.magnification_widget_layout.addWidget(magnification_checkbox)

        # --- DIAGNOSTICS WIDGET ---
        self.diagnostic_widget = QtWidgets.QWidget()
        self.diagnostic_widget_layout = QtWidgets.QVBoxLayout()
        self.diagnostic_widget.setLayout(self.diagnostic_widget_layout)
        self.diagnostic_widget.setStyleSheet("background: rgb(70, 70, 70)")

        # diagnostics label
        self.diagnostics_label = QtWidgets.QLabel("Diagnostics")
        self.diagnostics_label.setAlignment(Qt.AlignTop)
        self.diagnostics_label.setAlignment(Qt.AlignLeft)
        self.diagnostics_label.setFont(QFont("Arial", fontsize_headline, QFont.Bold))

        # --- calcification ---

        # main group box, style and layout
        self.group_box_calc = QtWidgets.QGroupBox('')
        self.calc_layout = QtWidgets.QVBoxLayout()
        self.group_box_calc.setLayout(self.calc_layout)
        self.group_box_calc.setFont(QFont("Arial", fontsize_gb))
        self.group_box_calc.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_calc.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.calc_label = QtWidgets.QLabel('Calcification')
        self.calc_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.calc_layout.addWidget(self.calc_label, alignment=QtCore.Qt.AlignCenter)


        # button widget
        self.calcification_button_widget = QtWidgets.QWidget()
        self.calcification_button_layout = QtWidgets.QHBoxLayout()
        self.calcification_button_widget.setLayout(self.calcification_button_layout)

        # calcification button
        self.add_calc_button = QtWidgets.QPushButton('+')
        self.add_calc_button.clicked.connect(self.calcification_task)
        self.calcification_button_layout.addWidget(self.add_calc_button)  # , alignment=QtCore.Qt.AlignCenter)

        # calcification reset button
        self.reset_calc_button = QtWidgets.QPushButton('Reset')
        self.reset_calc_button.clicked.connect(lambda: self.reset_task(label_modality='calcification'))

        self.no_calc_cb = QtWidgets.QCheckBox('No Calcifications')
        self.no_calc_cb.stateChanged.connect(self.update_calcifications)


        # calcification attributes
        self.calc_attributes = QtWidgets.QWidget()
        self.calc_attributes_layout = QtWidgets.QGridLayout()
        self.calc_attributes.setLayout(self.calc_attributes_layout)

        # calcification suspicious autocomplete
        # lesion BIRADS combobox
        self.suspicious_autocomplete = AutocompleteCombobox(
            ['2 - BI-RADS 2', '3 - BI-RADS 3', '4a - BI-RADS 4a', '4b - BI-RADS 4b', '4c - BI-RADS 4c',
             '5 - BI-RADS 5'],
            parent=self, i=True, allow_duplicates=False
        )
        self.suspicious_autocomplete.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        self.suspicious_autocomplete.currentTextChanged.connect(self.update_birads_calc)

        # add to calc main layout
        self.calc_layout.addWidget(self.calcification_button_widget)
        self.calc_layout.addWidget(self.no_calc_cb)

        # --- lesion ---

        # main group box, style and layout
        self.group_box_lesion = QtWidgets.QGroupBox('')
        self.lesion_layout = QtWidgets.QVBoxLayout()
        self.group_box_lesion.setLayout(self.lesion_layout)
        self.group_box_lesion.setFont(QFont("Arial", fontsize_gb))
        self.group_box_lesion.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_lesion.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.lesion_label = QtWidgets.QLabel('Lesion')
        self.lesion_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.lesion_layout.addWidget(self.lesion_label, alignment=QtCore.Qt.AlignCenter)

        # button widget
        self.lesion_button_widget = QtWidgets.QWidget()
        self.lesion_button_layout = QtWidgets.QHBoxLayout()
        self.lesion_button_widget.setLayout(self.lesion_button_layout)

        # lesion button
        self.add_lesion_button = QtWidgets.QPushButton('+')
        self.add_lesion_button.clicked.connect(self.lesion_task)
        self.lesion_button_layout.addWidget(self.add_lesion_button)

        self.no_lesion_cb = QtWidgets.QCheckBox('No Lesions')
        self.no_lesion_cb.stateChanged.connect(self.update_lesions)

        # lesion reset button
        self.reset_lesion_button = QtWidgets.QPushButton('Reset')
        self.reset_lesion_button.clicked.connect(lambda: self.reset_task(label_modality='lesion'))

        # lesion BIRADS combobox
        self.birads_autocomplete = AutocompleteCombobox(
            ['2 - BI-RADS 2', '3 - BI-RADS 3', '4 - BI_RADS 4', '4a - BI-RADS 4a', '4b - BI-RADS 4b', '4c - BI-RADS 4c', '5 - BI-RADS 5'],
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
        self.lesion_layout.addWidget(self.no_lesion_cb)
        # self.lesion_layout.addWidget(self.lesion_attributes)

        # --- lymph nodes ---
        # main group box, style and layout
        self.group_box_lymphnodes = QtWidgets.QGroupBox('')
        self.lymphnodes_layout = QtWidgets.QVBoxLayout()
        self.group_box_lymphnodes.setLayout(self.lymphnodes_layout)
        self.group_box_lymphnodes.setFont(QFont("Arial", fontsize_gb))
        self.group_box_lymphnodes.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_lymphnodes.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.lymphnodes_label = QtWidgets.QLabel('Lymph Nodes')
        self.lymphnodes_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.lymphnodes_layout.addWidget(self.lymphnodes_label, alignment=QtCore.Qt.AlignCenter)

        # button widget
        self.lymphnodes_button_widget = QtWidgets.QWidget()
        self.lymphnodes_button_layout = QtWidgets.QHBoxLayout()
        self.lymphnodes_button_widget.setLayout(self.lymphnodes_button_layout)

        # lymph node button
        self.add_lymphnode_button = QtWidgets.QPushButton('+')
        self.add_lymphnode_button.clicked.connect(self.lymphnode_task)
        self.lymphnodes_button_layout.addWidget(self.add_lymphnode_button)

        self.no_lymphnodes_cb = QtWidgets.QCheckBox('No Lymph Nodes')
        self.no_lymphnodes_cb.stateChanged.connect(self.update_lymphnodes)

        # lymph reset button
        self.reset_lymphnodes_button = QtWidgets.QPushButton('Reset')
        self.reset_lymphnodes_button.clicked.connect(lambda: self.reset_task(label_modality='lymphnode'))


        # add to main lesion layout
        self.lymphnodes_layout.addWidget(self.lymphnodes_button_widget)
        self.lymphnodes_layout.addWidget(self.no_lymphnodes_cb)


        # --- density ---
        # main group box, style and layout
        self.group_box_density = QtWidgets.QGroupBox('')
        self.density_layout = QtWidgets.QVBoxLayout()
        self.group_box_density.setLayout(self.density_layout)
        self.group_box_density.setFont(QFont("Arial", fontsize_gb))
        self.group_box_density.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_density.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.density_label = QtWidgets.QLabel('Density')
        self.density_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.density_layout.addWidget(self.density_label, alignment=QtCore.Qt.AlignCenter)

        # density checkboxes
        self.density_cb_widget = QtWidgets.QWidget()
        self.density_cb_layout = QtWidgets.QHBoxLayout()
        self.density_cb_widget.setLayout(self.density_cb_layout)
        self.density_layout.addWidget(self.density_cb_widget)

        self.density_a = QtWidgets.QCheckBox('A')
        self.density_a.stateChanged.connect(
            lambda state, checkbox='A': self.update_density(state, checkbox)
        )
        self.density_b = QtWidgets.QCheckBox('B')
        self.density_b.stateChanged.connect(
            lambda state, checkbox='B': self.update_density(state, checkbox)
        )
        self.density_c = QtWidgets.QCheckBox('C')
        self.density_c.stateChanged.connect(
            lambda state, checkbox='C': self.update_density(state, checkbox)
        )
        self.density_d = QtWidgets.QCheckBox('D')
        self.density_d.stateChanged.connect(
            lambda state, checkbox='D': self.update_density(state, checkbox)
        )

        self.density_cb_layout.addWidget(self.density_a)
        self.density_cb_layout.addWidget(self.density_b)
        self.density_cb_layout.addWidget(self.density_c)
        self.density_cb_layout.addWidget(self.density_d)

        # add to main diagnostics layout
        self.diagnostic_widget_layout.addWidget(self.diagnostics_label)
        self.diagnostic_widget_layout.addWidget(self.group_box_calc)
        self.diagnostic_widget_layout.addWidget(self.group_box_lesion)
        self.diagnostic_widget_layout.addWidget(self.group_box_lymphnodes)
        self.diagnostic_widget_layout.addWidget(self.group_box_density)

        self.groupboxes.append(self.group_box_calc)
        self.groupboxes.append(self.group_box_lesion)
        self.groupboxes.append(self.group_box_lymphnodes)
        self.groupboxes.append(self.group_box_density)

        # --- QUALITY WIDGET ---
        self.quality_widget = QtWidgets.QWidget()
        self.quality_layout = QtWidgets.QVBoxLayout()
        self.quality_widget.setLayout(self.quality_layout)
        self.quality_widget.setStyleSheet("background: rgb(70, 70, 70)")

        # quality label
        self.quality_label = QtWidgets.QLabel('Quality')
        self.quality_label.setAlignment(Qt.AlignTop)
        self.quality_label.setAlignment(Qt.AlignLeft)
        self.quality_label.setFont(QFont("Arial", fontsize_headline, QFont.Bold))

        # --- CC ---
        self.quality_widget_cc = QtWidgets.QWidget()
        self.quality_layout_cc = QtWidgets.QVBoxLayout()
        self.quality_widget_cc.setLayout(self.quality_layout_cc)

        # --- MLO ---
        self.quality_widget_mlo = QtWidgets.QWidget()
        self.quality_layout_mlo = QtWidgets.QVBoxLayout()
        self.quality_widget_mlo.setLayout(self.quality_layout_mlo)

        # --- nipple ---
        # main group box, style and layout
        self.group_box_nipple = QtWidgets.QGroupBox('')
        self.nipple_layout = QtWidgets.QVBoxLayout()
        self.group_box_nipple.setLayout(self.nipple_layout)
        self.group_box_nipple.setFont(QFont("Arial", fontsize_gb))
        self.group_box_nipple.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_nipple.setStyleSheet("background: rgb(75,75,75)")

        self.nipple_label = QtWidgets.QLabel('Nipple')
        self.nipple_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.nipple_layout.addWidget(self.nipple_label, alignment=QtCore.Qt.AlignCenter)

        # nipple button
        self.add_nipple_button = QtWidgets.QPushButton('+')
        self.add_nipple_button.clicked.connect(self.nipple_task)
        self.nipple_layout.addWidget(self.add_nipple_button)

        # --- muscle cc ---
        # main group box, style and layout
        self.group_box_muscle_cc = QtWidgets.QGroupBox('')
        self.muscle_layout_cc = QtWidgets.QVBoxLayout()
        self.group_box_muscle_cc.setLayout(self.muscle_layout_cc)
        self.group_box_muscle_cc.setFont(QFont("Arial", fontsize_gb))
        self.group_box_muscle_cc.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_muscle_cc.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.muscle_label_cc = QtWidgets.QLabel('Pectoralis Muscle')
        self.muscle_label_cc.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.muscle_layout_cc.addWidget(self.muscle_label_cc, alignment=QtCore.Qt.AlignCenter)

        # muscle cc button
        self.muscle_cc_button = QtWidgets.QPushButton('+')
        self.muscle_cc_button.clicked.connect(lambda: self.muscle_task(label_modality='muscle_cc'))
        self.muscle_layout_cc.addWidget(self.muscle_cc_button)

        # --- muscle mlo ---
        # main group box, style and layout
        self.group_box_muscle_mlo = QtWidgets.QGroupBox('')
        self.muscle_layout_mlo = QtWidgets.QVBoxLayout()
        self.group_box_muscle_mlo.setLayout(self.muscle_layout_mlo)
        self.group_box_muscle_mlo.setFont(QFont("Arial", fontsize_gb))
        self.group_box_muscle_mlo.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_muscle_mlo.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.muscle_label_mlo = QtWidgets.QLabel('Pectoralis Muscle')
        self.muscle_label_mlo.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.muscle_layout_mlo.addWidget(self.muscle_label_mlo, alignment=QtCore.Qt.AlignCenter)

        # muscle mlo button
        self.muscle_mlo_button = QtWidgets.QPushButton('+')
        self.muscle_mlo_button.clicked.connect(lambda: self.muscle_task(label_modality='muscle_mlo'))
        self.muscle_layout_mlo.addWidget(self.muscle_mlo_button)

        # --- parenchyma ---
        # main group box, style and layout
        self.group_box_parenchyma = QtWidgets.QGroupBox('')
        self.parenchyma_layout = QtWidgets.QVBoxLayout()
        self.group_box_parenchyma.setLayout(self.parenchyma_layout)
        self.group_box_parenchyma.setFont(QFont("Arial", fontsize_gb))
        self.group_box_parenchyma.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_parenchyma.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.parenchyma_label = QtWidgets.QLabel('Parenchyma')
        self.parenchyma_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.parenchyma_layout.addWidget(self.parenchyma_label, alignment=QtCore.Qt.AlignCenter)

        # parenchyma button
        self.add_parenchyma_button = QtWidgets.QPushButton('+')
        self.add_parenchyma_button.clicked.connect(self.parenchyma_task)
        self.parenchyma_layout.addWidget(self.add_parenchyma_button)

        # --- IMF ---
        # main group box, style and layout
        self.group_box_imf = QtWidgets.QGroupBox('')
        self.imf_layout = QtWidgets.QVBoxLayout()
        self.group_box_imf.setLayout(self.imf_layout)
        self.group_box_imf.setFont(QFont("Arial", fontsize_gb))
        self.group_box_imf.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_imf.setStyleSheet("background: rgb(75,75,75)")

        # imf label
        self.imf_label = QtWidgets.QLabel('IMF')
        self.imf_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.imf_layout.addWidget(self.imf_label, alignment=QtCore.Qt.AlignCenter)

        # imf button
        self.add_imf_button = QtWidgets.QPushButton('+')
        self.add_imf_button.clicked.connect(self.imf_task)
        self.imf_layout.addWidget(self.add_imf_button)

        # --- Folds ---
        # main group box, style and layout
        self.group_box_folds = QtWidgets.QGroupBox('')
        self.folds_layout = QtWidgets.QVBoxLayout()
        self.group_box_folds.setLayout(self.folds_layout)
        self.group_box_folds.setFont(QFont("Arial", fontsize_gb))
        self.group_box_folds.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_folds.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.folds_label = QtWidgets.QLabel('Folds')
        self.folds_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.folds_layout.addWidget(self.folds_label, alignment=QtCore.Qt.AlignCenter)

        # button widget
        self.folds_button_widget = QtWidgets.QWidget()
        self.folds_button_layout = QtWidgets.QHBoxLayout()
        self.folds_button_widget.setLayout(self.folds_button_layout)

        # button
        self.add_folds_button = QtWidgets.QPushButton('+')
        self.add_folds_button.clicked.connect(self.folds_task)
        self.folds_button_layout.addWidget(self.add_folds_button)

        # reset button
        self.reset_folds_button = QtWidgets.QPushButton('Reset')
        self.reset_folds_button.clicked.connect(lambda: self.reset_task(label_modality='fold'))

        # no folds cb
        self.no_fold_cb = QtWidgets.QCheckBox('No Folds')
        self.no_fold_cb.stateChanged.connect(self.update_folds)

        # add to fold layout
        self.folds_layout.addWidget(self.folds_button_widget)
        self.folds_layout.addWidget(self.no_fold_cb)

        # add to main quality layout
        self.quality_layout.addWidget(self.quality_label)

        # --- mlo height ---
        # main group box, style and layout
        self.group_box_mlo_height = QtWidgets.QGroupBox('')
        self.mlo_height_layout = QtWidgets.QVBoxLayout()
        self.group_box_mlo_height.setLayout(self.mlo_height_layout)
        self.group_box_mlo_height.setFont(QFont("Arial", fontsize_gb))
        self.group_box_mlo_height.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_mlo_height.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.mlo_height_label = QtWidgets.QLabel('Breast Height')
        self.mlo_height_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.mlo_height_layout.addWidget(self.mlo_height_label, alignment=QtCore.Qt.AlignCenter)

        # density checkboxes
        self.mlo_height_cb_widget = QtWidgets.QWidget()
        self.mlo_height_cb_layout = QtWidgets.QHBoxLayout()
        self.mlo_height_cb_widget.setLayout(self.mlo_height_cb_layout)
        self.mlo_height_layout.addWidget(self.mlo_height_cb_widget)

        self.height_low = QtWidgets.QCheckBox('too low')
        self.height_low.stateChanged.connect(
            lambda state, checkbox='too low': self.update_mlo_height(state, checkbox)
        )
        self.height_correct = QtWidgets.QCheckBox('correct')
        self.height_correct.stateChanged.connect(
            lambda state, checkbox='correct': self.update_mlo_height(state, checkbox)
        )
        self.height_high = QtWidgets.QCheckBox('too high')
        self.height_high.stateChanged.connect(
            lambda state, checkbox='too high': self.update_mlo_height(state, checkbox)
        )

        self.mlo_height_cb_layout.addWidget(self.height_low)
        self.mlo_height_cb_layout.addWidget(self.height_correct)
        self.mlo_height_cb_layout.addWidget(self.height_high)


        if self.projection_cc:
            # add to cc layout
            self.quality_layout_cc.addWidget(self.group_box_nipple)
            self.quality_layout_cc.addWidget(self.group_box_muscle_cc)
            self.quality_layout_cc.addWidget(self.group_box_parenchyma)
            self.quality_layout_cc.addWidget(self.group_box_folds)
            self.quality_layout.addWidget(self.quality_widget_cc)

            self.groupboxes.append(self.group_box_nipple)
            self.groupboxes.append(self.group_box_muscle_cc)
            self.groupboxes.append(self.group_box_parenchyma)
            self.groupboxes.append(self.group_box_folds)


        elif self.projection_mlo:
            # add to mlo layout
            self.quality_layout_mlo.addWidget(self.group_box_nipple)
            self.quality_layout_mlo.addWidget(self.group_box_muscle_mlo)
            self.quality_layout_mlo.addWidget(self.group_box_parenchyma)
            self.quality_layout_mlo.addWidget(self.group_box_imf)
            self.quality_layout_mlo.addWidget(self.group_box_folds)
            self.quality_layout_mlo.addWidget(self.group_box_mlo_height)
            self.quality_layout.addWidget(self.quality_widget_mlo)

            self.groupboxes.append(self.group_box_nipple)
            self.groupboxes.append(self.group_box_muscle_mlo)
            self.groupboxes.append(self.group_box_parenchyma)
            self.groupboxes.append(self.group_box_imf)
            self.groupboxes.append(self.group_box_folds)

        # --- POST OP WIDGET ---
        self.postop_widget = QtWidgets.QWidget()
        self.postop_layout = QtWidgets.QVBoxLayout()
        self.postop_widget.setLayout(self.postop_layout)
        self.postop_widget.setStyleSheet("background: rgb(70, 70, 70)")

        # post op label
        self.postop_label = QtWidgets.QLabel('Post Operation')
        self.postop_label.setAlignment(Qt.AlignTop)
        self.postop_label.setAlignment(Qt.AlignLeft)
        self.postop_label.setFont(QFont("Arial", fontsize_headline, QFont.Bold))

        # main group box, style and layout
        self.group_box_clip = QtWidgets.QGroupBox('')
        self.clip_layout = QtWidgets.QVBoxLayout()
        self.group_box_clip.setLayout(self.clip_layout)
        self.group_box_clip.setFont(QFont("Arial", fontsize_gb))
        self.group_box_clip.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_clip.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.clip_label = QtWidgets.QLabel('Post Operative Clip')
        self.clip_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.clip_layout.addWidget(self.clip_label, alignment=QtCore.Qt.AlignCenter)

        # button widget
        self.clip_button_widget = QtWidgets.QWidget()
        self.clip_button_layout = QtWidgets.QHBoxLayout()
        self.clip_button_widget.setLayout(self.clip_button_layout)

        # add clip button
        self.add_clip_button = QtWidgets.QPushButton('+')
        self.add_clip_button.clicked.connect(self.clip_task)
        self.clip_button_layout.addWidget(self.add_clip_button)

        # reset button
        self.reset_clip_button = QtWidgets.QPushButton('Reset')
        self.reset_clip_button.clicked.connect(lambda: self.reset_task(label_modality='clip'))

        self.no_clip_cb = QtWidgets.QCheckBox('No Clips')
        self.no_clip_cb.stateChanged.connect(self.update_clips)

        self.clip_layout.addWidget(self.clip_button_widget)
        self.clip_layout.addWidget(self.no_clip_cb)

        # --- implant ---
        # main group box, style and layout
        self.group_box_implant = QtWidgets.QGroupBox('')
        self.implant_layout = QtWidgets.QVBoxLayout()
        self.group_box_implant.setLayout(self.implant_layout)
        self.group_box_implant.setFont(QFont("Arial", fontsize_gb))
        self.group_box_implant.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')

        # label
        self.implant_label = QtWidgets.QLabel('Implant')
        self.implant_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.implant_layout.addWidget(self.implant_label, alignment=QtCore.Qt.AlignCenter)

        # checkbox widget
        self.implant_cb_widget = QtWidgets.QWidget()
        self.implant_cb_layout = QtWidgets.QHBoxLayout()
        self.implant_cb_widget.setLayout(self.implant_cb_layout)
        self.implant_layout.addWidget(self.implant_cb_widget)

        # checkbox 1
        self.implant_cb = QtWidgets.QCheckBox('Implant')
        self.implant_cb.stateChanged.connect(lambda state, checkbox='Implant': self.update_implant(state, checkbox))
        self.implant_cb_layout.addWidget(self.implant_cb)

        # checkbox 2
        self.no_implant_cb = QtWidgets.QCheckBox('No Implant')
        self.no_implant_cb.stateChanged.connect(
            lambda state, checkbox='No Implant': self.update_implant(state, checkbox))
        self.implant_cb_layout.addWidget(self.no_implant_cb)

        # --- Surgery ---
        # main group box, style and layout
        self.group_box_surgery = QtWidgets.QGroupBox('')
        self.surgery_layout = QtWidgets.QVBoxLayout()
        self.group_box_surgery.setLayout(self.surgery_layout)
        self.group_box_surgery.setFont(QFont("Arial", fontsize_gb))
        self.group_box_surgery.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
        self.group_box_surgery.setStyleSheet("background: rgb(75,75,75)")

        # label
        self.surgery_label = QtWidgets.QLabel('Surgery')
        self.surgery_label.setFont(QFont("Arial", fontsize_gb, QFont.Bold))
        self.surgery_layout.addWidget(self.surgery_label, alignment=QtCore.Qt.AlignCenter)

        # button widget
        self.surgery_button_widget = QtWidgets.QWidget()
        self.surgery_button_layout = QtWidgets.QHBoxLayout()
        self.surgery_button_widget.setLayout(self.surgery_button_layout)

        # add surgery button
        self.add_surgery_button = QtWidgets.QPushButton('+')
        self.add_surgery_button.clicked.connect(self.surgery_task)
        self.surgery_button_layout.addWidget(self.add_surgery_button)

        # reset button
        self.reset_surgery_button = QtWidgets.QPushButton('Reset')
        self.reset_surgery_button.clicked.connect(lambda: self.reset_task(label_modality='surgery'))

        self.no_surgery_cb = QtWidgets.QCheckBox('No Surgery')
        self.no_surgery_cb.stateChanged.connect(self.update_surgery)

        self.surgery_layout.addWidget(self.surgery_button_widget)
        self.surgery_layout.addWidget(self.no_surgery_cb)

        # add to postop layout
        self.postop_layout.addWidget(self.postop_label)
        self.postop_layout.addWidget(self.group_box_clip)
        self.postop_layout.addWidget(self.group_box_implant)
        self.postop_layout.addWidget(self.group_box_surgery)

        self.groupboxes.append(self.group_box_clip)
        self.groupboxes.append(self.group_box_implant)
        self.groupboxes.append(self.group_box_surgery)

        # add to main annotation layout

        # scroll area widget content
        self.scroll_layout = QtWidgets.QVBoxLayout()
        self.scroll_widget = QtWidgets.QWidget()
        self.scroll_widget.setLayout(self.scroll_layout)

        self.annotation_scroll = QtWidgets.QScrollArea()
        self.annotation_scroll.setWidgetResizable(True)
        self.annotation_scroll.setWidget(self.scroll_widget)

        self.scroll_layout.addWidget(self.magnification_widget)
        self.scroll_layout.addWidget(self.diagnostic_widget)
        self.scroll_layout.addWidget(self.quality_widget)
        self.scroll_layout.addWidget(self.postop_widget)

        self.annotation_layout.addWidget(self.annotation_scroll)
        # self.annotation_layout.addWidget(self.diagnostic_widget)
        # self.annotation_layout.addWidget(self.quality_widget)
        # self.annotation_layout.addWidget(self.postop_widget)

        # --- Text Field ---
        # widget
        self.text_widget = QtWidgets.QWidget()
        self.text_layout = QtWidgets.QVBoxLayout()
        self.text_widget.setLayout(self.text_layout)
        self.text_widget.setStyleSheet("background: rgb(75,75,75)")

        self.text_button = QtWidgets.QPushButton('Add Notes')
        self.text_button.clicked.connect(self.text_task)
        self.text_layout.addWidget(self.text_button)

        self.text_field = QtWidgets.QPlainTextEdit(self)

        self.annotation_layout.addWidget(self.text_widget)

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
        self.annotation_layout.addWidget(self.windowing_widget)

        # --- delete all annotations ---
        self.reset_all = QtWidgets.QPushButton('RESET')
        self.annotation_layout.addWidget(self.reset_all)
        self.reset_all.clicked.connect(self.reset_everything)
        self.reset_all.setStyleSheet("background-color: red")

        # dictionary for attribute layouts and buttons
        self.attribute_layouts_dict = {
            'lesion': self.lesion_attributes_layout,
            'calcification': self.calc_attributes_layout
        }

    @handle_exceptions
    def add_label_widget_us(self):

        label_modality = 'lesion'
        # create label widget and layout
        self.annotation_widget = QtWidgets.QWidget()
        self.annotation_layout = QtWidgets.QVBoxLayout()
        self.annotation_widget.setLayout(self.annotation_layout)

        # create segmentation button
        self.segment_button = QtWidgets.QPushButton('Segment Lesion')
        self.annotation_layout.addWidget(self.segment_button)
        self.segment_button.clicked.connect(self.lesion_task)

        # create BIRADS Combobox
        self.birads_autocomplete = AutocompleteCombobox(
            ['2 - BI-RADS 2', '3 - BI-RADS 3', '4 - BI-RADS 4', '4a - BI-RADS 4a', '4b - BI-RADS 4b',
             '4c - BI-RADS 4c', '5 - BI-RADS 5'],
            parent=self, i=True, allow_duplicates=False
        )
        self.birads_autocomplete.setInsertPolicy(QtWidgets.QComboBox.NoInsert)

        self.annotation_layout.addWidget(self.birads_autocomplete, alignment=QtCore.Qt.AlignCenter)
        self.birads_autocomplete.currentTextChanged.connect(self.update_birads)

        # create checkboxes & add them to widget layout

        for i, attribute in enumerate(self.attributes[str(label_modality)]):
            checkbox = QtWidgets.QCheckBox(attribute)
            checkbox.setObjectName(attribute)
            checkbox.setChecked(self.attribute_dict[label_modality][checkbox.text()])
            checkbox.clicked.connect(lambda _, cb=checkbox: self.state_changed(cb, label_modality))
            self.annotation_layout.addWidget(checkbox)

        # --- delete all annotations ---
        self.reset_all = QtWidgets.QPushButton('RESET')
        self.annotation_layout.addWidget(self.reset_all)
        self.reset_all.clicked.connect(self.reset_everything)
        self.reset_all.setStyleSheet("background-color: red")

        # add to main canvas layout
        self.canvas_layout.addWidget(self.annotation_widget)


    @handle_exceptions
    def calcification_task(self, value=None, end=False):
        self.selectable = False
        if self.mode == Mode.nothing:
            self.mode = Mode.polygon
            self.label_task = 'calcification'

            # initialize suspicious
            self.annotations_calcification['birads_class'] = '2'
            self.calc_form = 'point'

            # remove add button
            self.calcification_button_layout.removeWidget(self.add_calc_button)
            self.add_calc_button = None

            # remove cb
            self.calc_layout.removeWidget(self.no_calc_cb)
            self.no_calc_cb = None

            #  add end calc button
            # self.end_calcification = QtWidgets.QPushButton('▲')
            self.end_calcification = QtWidgets.QPushButton('-')
            self.end_calcification.clicked.connect(lambda: self.calcification_task(end=True))
            self.calcification_button_layout.addWidget(self.end_calcification)

            # if reset button, remove
            self.calcification_button_layout.removeWidget(self.reset_calc_button)
            self.reset_calc_button = QtWidgets.QPushButton('Reset')
            self.reset_calc_button.clicked.connect(lambda: self.reset_task(label_modality='calcification'))

            # open checkboxes for calcification
            self.calc_layout.addWidget(self.calc_attributes)
            self.add_attributes('calcification')

            # calcification suspicious autocomplete
            # combobox
            self.suspicious_autocomplete = AutocompleteCombobox(
                ['2 - BI-RADS 2', '3 - BI-RADS 3', '4a - BI-RADS 4a', '4b - BI-RADS 4b','4c - BI-RADS 4c','5 - BI-RADS 5'],
                parent=self, i=True, allow_duplicates=False
            )
            self.suspicious_autocomplete.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
            self.suspicious_autocomplete.currentTextChanged.connect(self.update_birads_calc)
            self.calc_layout.addWidget(self.suspicious_autocomplete)

            self.polygon_cb = QtWidgets.QCheckBox('Polygon')
            self.polygon_cb.stateChanged.connect(self.update_calc_form)
            self.calc_layout.addWidget(self.polygon_cb)

            self.finish_calc_button = QtWidgets.QPushButton('Save')
            self.finish_calc_button.setStyleSheet("background-color: blue")
            self.finish_calc_button.clicked.connect(self.calcification_task)
            self.finish_calc_button.setEnabled(False)
            self.calc_layout.addWidget(self.finish_calc_button, alignment=QtCore.Qt.AlignRight)

            # change style
            self.group_box_calc.setObjectName("GroupBoxCalc")
            self.group_box_calc.setStyleSheet("QGroupBox#GroupBoxCalc { border: 2px solid rgb(100,149,237);}")
            self.group_box_calc.setTitle('')

            # disable all other groupboxes
            self.disable_groupboxes(except_gb=self.group_box_calc)



        elif self.mode == Mode.polygon:
            self.mode = Mode.nothing



            def get_color(birads_class):
                if birads_class == '2':
                    c = 'green'
                elif birads_class == '3':
                    c = 'yellow'
                else:
                    c = 'red'
                return c

            if not end:
                # --- extract information ---
                # extract dictionary
                self.annotations_calcification['attributes'] = self.attribute_dict['calcification']
                # extract multiple point calcifications
                if self.calc_form == 'point' and len(self.polygon) > 0:
                    for (x,y), point  in zip(zip(self.polygon_x, self.polygon_y), self.polygon):
                        polygon = []
                        polygon.append(point)
                        text = self.canvas.axes.annotate('calcification', (x, y))
                        filling = self.canvas.axes.fill([x],[y], c='red', alpha=0.5)
                        self.canvas_objects['calcification'].append([polygon, filling, text])
                        point.set_color(get_color(self.annotations_calcification['birads_class']))
                        x_new = (x / self.data.shape[1])
                        y_new = (y / self.data.shape[0])
                        self.annotations_calcification['location'] = [(x_new, y_new)]
                        self.annotations_calcification['attributes'] = self.attribute_dict['calcification']
                        self.annotations['diagnostics']['calcification'].append(
                            copy.deepcopy(self.annotations_calcification))

                else:
                    self.annotations_calcification['location'] = self.draw_polygon(
                        color=get_color(self.annotations_calcification['birads_class'])
                    )
                    self.annotations['diagnostics']['calcification'].append(
                        copy.deepcopy(self.annotations_calcification))

                    for point in self.canvas_objects['calcification'][-1][0]:
                        point.set_color(get_color(self.annotations_calcification['birads_class']))

                self.canvas.draw()

            else:
                for point in self.polygon:
                    point.remove()

                self.canvas.draw()

                if not self.annotations['diagnostics']['calcification']:
                    self.no_calc_cb = QtWidgets.QCheckBox('No Califications')
                    self.no_calc_cb.stateChanged.connect(self.update_calcifications)
                    self.calc_layout.addWidget(self.no_calc_cb)

            self.annotations_calcification = {'birads_class': None, 'location': None, 'attributes': None}
            self.polygon = []
            self.polygon_x = []
            self.polygon_y = []

            # delete attribute checkboxes
            self.calc_layout.removeWidget(self.calc_attributes)
            for i in reversed(range(self.attribute_layouts_dict['calcification'].count())):
                self.attribute_layouts_dict['calcification'].itemAt(i).widget().setParent(None)

            # reset feature dict
            self.attribute_dict['calcification'] = self.attribute_dict['calcification'].fromkeys(
                self.attribute_dict['calcification'], False)

            # delete suspicious combobox and create new one
            self.calc_layout.removeWidget(self.suspicious_autocomplete)
            self.suspicious_autocomplete = AutocompleteCombobox(
                ['2 - BI-RADS 2', '3 - BI-RADS 3', '4a - BI-RADS 4a', '4b - BI-RADS 4b', '4c - BI-RADS 4c',
                 '5 - BI-RADS 5'],
                parent=self, i=True, allow_duplicates=False
            )
            self.suspicious_autocomplete.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
            self.suspicious_autocomplete.currentTextChanged.connect(self.update_birads_calc)

            self.calc_layout.removeWidget(self.polygon_cb)
            self.polygon_cb = None

            # remove end button
            self.calcification_button_layout.removeWidget(self.end_calcification)
            self.end_calcification = None

            # remove end button
            self.calcification_button_layout.removeWidget(self.finish_calc_button)
            self.finish_calc_button = None

            # add add button
            self.add_calc_button = QtWidgets.QPushButton('+')
            self.add_calc_button.clicked.connect(self.calcification_task)
            self.calcification_button_layout.addWidget(self.add_calc_button)

            if self.annotations['diagnostics']['calcification']:
                self.add_calc_button.setText('+')
                self.calcification_button_layout.addWidget(self.reset_calc_button)

            # self.group_box_calc.setTitle('Calcification')
            self.group_box_calc.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
            self.group_box_calc.setStyleSheet("background: rgb(75,75,75)")

            # enable groupboxes
            self.enable_groupboxes()

            self.label_task = None

    @handle_exceptions
    def lesion_task(self, value=None, end=False):
        self.selectable = False

        if self.mode == Mode.nothing:
            self.mode = Mode.polygon
            self.label_task = 'lesion'
            # initialize birads class
            self.annotations_lesion['birads_class'] = '2'

            # remove add button
            self.lesion_button_layout.removeWidget(self.add_lesion_button)
            self.add_lesion_button = None

            # remove cb
            self.lesion_layout.removeWidget(self.no_lesion_cb)
            self.no_lesion_cb = None

            #  add end lesion button
            # self.end_lesion = QtWidgets.QPushButton('▲')
            self.end_lesion = QtWidgets.QPushButton('-')
            self.end_lesion.clicked.connect(lambda: self.lesion_task(end=True))
            self.lesion_button_layout.addWidget(self.end_lesion)

            # if reset button, remove
            self.lesion_button_layout.removeWidget(self.reset_lesion_button)
            self.reset_lesion_button = QtWidgets.QPushButton('Reset')
            self.reset_lesion_button.clicked.connect(lambda: self.reset_task(label_modality='lesion'))

            # open checkboxes and birads class for this lesion
            self.lesion_layout.addWidget(self.lesion_attributes)

            self.birads_autocomplete = AutocompleteCombobox(
                ['2 - BI-RADS 2', '3 - BI-RADS 3', '4 - BI-RADS 4','4a - BI-RADS 4a', '4b - BI-RADS 4b',
                 '4c - BI-RADS 4c', '5 - BI-RADS 5'],
                parent=self, i=True, allow_duplicates=False
            )
            self.birads_autocomplete.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
            self.birads_autocomplete.currentTextChanged.connect(self.update_birads)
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

            # disable all other groupboxes
            self.disable_groupboxes(except_gb=self.group_box_lesion)

        elif self.mode == Mode.polygon:
            self.mode = Mode.nothing

            def get_color(birads_class):
                if birads_class == '2':
                    c = 'green'
                elif birads_class == '3':
                    c = 'yellow'
                elif birads_class in ['4','4a', '4b', '4c', '5']:
                    c = 'red'
                else:
                    c = None
                return c

            # --- extract data ---
            # get and draw polygon
            if not end:
                self.annotations_lesion['location'] = self.draw_polygon(
                    color=get_color(self.annotations_lesion['birads_class']))
                self.annotations_lesion['attributes'] = self.attribute_dict['lesion']
                self.annotations['diagnostics']['lesion'].append(copy.deepcopy(self.annotations_lesion))

                for point in self.canvas_objects['lesion'][-1][0]:
                    point.set_color(get_color(self.annotations_lesion['birads_class']))

                self.canvas.draw()

            else:
                for point in self.polygon:
                    point.remove()

            # delete attribute checkboxes, reset attribute feature dict
            self.lesion_layout.removeWidget(self.lesion_attributes)
            for i in reversed(range(self.attribute_layouts_dict['lesion'].count())):
                self.attribute_layouts_dict['lesion'].itemAt(i).widget().setParent(None)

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
                ['2 - BI-RADS 2', '3 - BI-RADS 3', '4 - BI-RADS 4','4a - BI-RADS 4a', '4b - BI-RADS 4b',
                 '4c - BI-RADS 4c', '5 - BI-RADS 5'],
                parent=self, i=True, allow_duplicates=False
            )
            self.birads_autocomplete.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
            self.birads_autocomplete.currentTextChanged.connect(self.update_birads)

            self.lesion_button_layout.removeWidget(self.end_lesion)
            self.end_lesion = None

            # add add button
            self.add_lesion_button = QtWidgets.QPushButton('+')
            self.add_lesion_button.clicked.connect(self.lesion_task)
            self.lesion_button_layout.addWidget(self.add_lesion_button)

            if self.annotations['diagnostics']['lesion']:
                self.lesion_button_layout.addWidget(self.reset_lesion_button)

            if not self.annotations['diagnostics']['lesion']:
                self.no_lesion_cb = QtWidgets.QCheckBox('No Lesions')
                self.no_lesion_cb.stateChanged.connect(self.update_lesions)
                self.lesion_layout.addWidget(self.no_lesion_cb)

            # change groupbox style
            self.group_box_lesion.setStyleSheet("background: rgb(75,75,75)")

            # enable groupboxes
            self.enable_groupboxes()

            self.label_task = None
            self.canvas.draw()

    @handle_exceptions
    def lymphnode_task(self, value=None, end=False):
        self.selectable = False

        if self.mode == Mode.nothing:
            self.mode = Mode.polygon
            self.label_task = 'lymphnode'

            # remove add button
            self.lymphnodes_button_layout.removeWidget(self.add_lymphnode_button)
            self.add_lymphnode_button = None

            # remove cb
            self.lymphnodes_layout.removeWidget(self.no_lymphnodes_cb)
            self.no_lymphnodes_cb = None

            #  add end lesion button
            # self.end_lesion = QtWidgets.QPushButton('▲')
            self.end_lymphnode = QtWidgets.QPushButton('-')
            self.end_lymphnode.clicked.connect(lambda: self.lymphnode_task(end=True))
            self.lymphnodes_button_layout.addWidget(self.end_lymphnode)

            # if reset button, remove
            self.lymphnodes_button_layout.removeWidget(self.reset_lymphnodes_button)
            self.reset_lymphnodes_button = QtWidgets.QPushButton('Reset')
            self.reset_lymphnodes_button.clicked.connect(lambda: self.reset_task(label_modality='lymphnode'))


            self.finish_lymphnode_button = QtWidgets.QPushButton('Save')
            self.finish_lymphnode_button.setStyleSheet("background-color: blue")
            self.finish_lymphnode_button.clicked.connect(self.lymphnode_task)
            self.finish_lymphnode_button.setEnabled(False)
            self.lymphnodes_layout.addWidget(self.finish_lymphnode_button, alignment=QtCore.Qt.AlignRight)

            # change style
            self.group_box_lymphnodes.setObjectName("GroupBoxLymphnodes")
            self.group_box_lymphnodes.setStyleSheet("QGroupBox#GroupBoxLymphnodes { border: 2px solid rgb(100,149,237);}")
            self.group_box_lymphnodes.setTitle('')

            # disable all other groupboxes
            self.disable_groupboxes(except_gb=self.group_box_lymphnodes)

        elif self.mode == Mode.polygon:
            self.mode = Mode.nothing


            # --- extract data ---
            # get and draw polygon
            if not end:
                self.annotations_lymphnodes['location'] = self.draw_polygon(
                    color='red')

                self.annotations['diagnostics']['lymphnode'].append(copy.deepcopy(self.annotations_lymphnodes))
                self.canvas.draw()

            else:
                for point in self.polygon:
                    point.remove()

            # delete finish button
            self.lymphnodes_layout.removeWidget(self.finish_lymphnode_button)
            self.finish_lymphnode_button = None

            self.polygon = []
            self.polygon_x = []
            self.polygon_y = []


            self.lymphnodes_button_layout.removeWidget(self.end_lymphnode)
            self.end_lymphnode = None

            # add add button
            self.add_lymphnode_button = QtWidgets.QPushButton('+')
            self.add_lymphnode_button.clicked.connect(self.lymphnode_task)
            self.lymphnodes_button_layout.addWidget(self.add_lymphnode_button)

            if self.annotations['diagnostics']['lymphnode']:
                self.lymphnodes_button_layout.addWidget(self.reset_lymphnodes_button)

            if not self.annotations['diagnostics']['lymphnode']:
                self.no_lymphnodes_cb = QtWidgets.QCheckBox('No Lymph Nodes')
                self.no_lymphnodes_cb.stateChanged.connect(self.update_lymphnodes)
                self.lymphnodes_layout.addWidget(self.no_lymphnodes_cb)

            # change groupbox style
            self.group_box_lymphnodes.setStyleSheet("background: rgb(75,75,75)")

            # enable groupboxes
            self.enable_groupboxes()

            self.label_task = None
            self.canvas.draw()

    @handle_exceptions
    def update_density(self, state, label=None):
        if state == 2:
            if label == 'A':
                self.density_b.setChecked(False)
                self.density_c.setChecked(False)
                self.density_d.setChecked(False)

            elif label == 'B':
                self.density_a.setChecked(False)
                self.density_c.setChecked(False)
                self.density_d.setChecked(False)

            elif label == 'C':
                self.density_a.setChecked(False)
                self.density_b.setChecked(False)
                self.density_d.setChecked(False)

            elif label == 'D':
                self.density_a.setChecked(False)
                self.density_b.setChecked(False)
                self.density_c.setChecked(False)

            if label in ['A', 'B', 'C', 'D']:
                self.annotations['diagnostics']['density'] = label

        elif state == 0:
            self.annotations['diagnostics']['density'] = None

    @handle_exceptions
    def update_mlo_height(self, state, label=None):
        if state == 2:
            if label == 'too low':
                self.height_correct.setChecked(False)
                self.height_high.setChecked(False)

            elif label == 'correct':
                self.height_low.setChecked(False)
                self.height_high.setChecked(False)

            elif label == 'too high':
                self.height_low.setChecked(False)
                self.height_correct.setChecked(False)


            if label in ['too low', 'correct', 'too high']:
                self.annotations['quality']['mlo']['height'] = label


        elif state == 0:
           self.annotations['quality']['mlo']['height'] = None

    @handle_exceptions
    def update_birads(self, value):
        if value[0].isdigit() and value[0] in ['2', '3', '4', '5']:
            if value[1] in ('a', 'b', 'c'):
                self.annotations_lesion['birads_class'] = value[:2]
            else:
                self.annotations_lesion['birads_class'] = value[0]

    @handle_exceptions
    def update_birads_calc(self, value):
        if value[0].isdigit() and value[0] in ['2', '3', '4', '5']:
            if value[1] in ('a', 'b', 'c'):
                self.annotations_calcification['birads_class'] = value[:2]
            else:
                self.annotations_calcification['birads_class'] = value[0]


    @handle_exceptions
    def text_task(self, end=False, save=False):
        if not end and not save:
            self.text_widget.setObjectName("WidgetText")
            self.text_widget.setStyleSheet("QWidget#WidgetText { border: 2px solid rgb(100,149,237);}")

            # remove add button
            self.text_layout.removeWidget(self.text_button)
            self.text_button = None

            # add end button
            self.end_text = QtWidgets.QPushButton('-')
            self.end_text.clicked.connect(lambda: self.text_task(end=True))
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
    def nipple_task(self, value=None, end=False):
        self.selectable = False
        if not end:
            if not self.choose_depicted:
                if self.mode == Mode.nothing:
                    self.mode = Mode.roi
                    self.label_task = 'nipple'

                    # change style
                    self.group_box_nipple.setObjectName("GroupBoxNipple")
                    self.group_box_nipple.setStyleSheet("QGroupBox#GroupBoxNipple { border: 2px solid rgb(100,149,237);}")

                    # disable all other groupboxes
                    self.disable_groupboxes(except_gb=self.group_box_nipple)

                    # remove add button
                    self.nipple_layout.removeWidget(self.add_nipple_button)
                    self.add_nipple_button = None
                    self.finish_nipple = None

                    #  add end calc button
                    # self.end_calcification = QtWidgets.QPushButton('▲')
                    self.end_nipple = QtWidgets.QPushButton('-')
                    self.end_nipple.clicked.connect(lambda: self.nipple_task(end=True))
                    self.nipple_layout.addWidget(self.end_nipple)

                    self.finish_location_nipple = QtWidgets.QPushButton('Finish Location')
                    self.finish_location_nipple.clicked.connect(self.nipple_task)
                    self.finish_location_nipple.setStyleSheet("background-color: blue")
                    self.finish_location_nipple.clicked.connect(self.nipple_task)
                    self.nipple_layout.addWidget(self.finish_location_nipple, alignment=QtCore.Qt.AlignRight)

                elif self.mode == Mode.roi:
                    self.mode = Mode.nothing
                    self.last_mode = Mode.roi
                    self.choose_depicted = True
                    self.depicted = cycle(['depicted', 'partially depicted', 'not depicted'])

                    if self.projection_cc:
                        self.annotations['quality']['cc']['nipple']['location'] = self.draw_roi()
                    else:
                        self.annotations['quality']['mlo']['nipple']['location'] = self.draw_roi()

                    # change button
                    self.nipple_layout.removeWidget(self.finish_location_nipple)
                    self.finish_location_nipple = None

                    self.finish_nipple = QtWidgets.QPushButton('Save')
                    self.finish_nipple.clicked.connect(self.nipple_task)
                    self.finish_nipple.setStyleSheet("background-color: blue")
                    self.finish_nipple.clicked.connect(self.nipple_task)
                    self.nipple_layout.addWidget(self.finish_nipple, alignment=QtCore.Qt.AlignRight)

                    self.label_task = None

            else:
                self.choose_depicted = False
                if self.projection_cc:
                    self.annotations['quality']['cc']['nipple']['depicted'] = self.depicted_state
                else:
                    self.annotations['quality']['mlo']['nipple']['depicted'] = self.depicted_state

                self.nipple_layout.removeWidget(self.finish_nipple)
                self.nipple_layout.removeWidget(self.end_nipple)
                self.finish_nipple = None
                self.end_nipple = None
                self.add_nipple_button = QtWidgets.QPushButton('Reset')
                self.add_nipple_button.clicked.connect(lambda: self.reset_task(label_modality='nipple'))
                self.nipple_layout.addWidget(self.add_nipple_button)

                # change groupbox style
                self.group_box_nipple.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
                self.group_box_nipple.setStyleSheet("background: rgb(75,75,75)")

                # enable groupboxes
                self.enable_groupboxes()

                self.depicted_state = 'not depicted'
                self.depicted = cycle(['depicted', 'partially depicted', 'not depicted'])
        else:
            # remove buttons
            self.nipple_layout.removeWidget(self.finish_location_nipple)
            self.nipple_layout.removeWidget(self.finish_nipple)
            self.nipple_layout.removeWidget(self.end_nipple)
            self.end_nipple = None
            self.finish_nipple = None
            self.finish_location_nipple = None

            # add button
            self.add_nipple_button = QtWidgets.QPushButton('+')
            self.add_nipple_button.clicked.connect(self.nipple_task)
            self.nipple_layout.addWidget(self.add_nipple_button)

            # change groupbox style
            self.group_box_nipple.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
            self.group_box_nipple.setStyleSheet("background: rgb(75,75,75)")

            # enable groupboxes
            self.enable_groupboxes()

            if self.canvas_objects['nipple']:
                for polygon, filling, text in self.canvas_objects['nipple']:
                    self.reset_polygon(polygon, filling, text)
                if self.projection_cc:
                    self.annotations['quality']['cc']['nipple']['location'] = []
            else:
                for point in self.roi:
                    point.remove()

            self.roi = []
            self.canvas_objects['nipple'] = []
            self.point_location = None
            self.roi_coords = []
            self.choose_depicted = False
            self.depicted_state = 'not depicted'
            self.mode = Mode.nothing
            self.canvas.draw()

    @handle_exceptions
    def imf_task(self, value=None, end=False, save=False):
        self.selectable = False
        if not end:
            if not self.choose_depicted and not save:
                if self.mode == Mode.nothing:
                    self.mode = Mode.point
                    self.label_task = 'imf'

                    # change style
                    self.group_box_imf.setObjectName("GroupBoxIMF")
                    self.group_box_imf.setStyleSheet(
                        "QGroupBox#GroupBoxIMF { border: 2px solid rgb(100,149,237);}")

                    # disable all other groupboxes
                    self.disable_groupboxes(except_gb=self.group_box_imf)

                    self.imf_layout.removeWidget(self.add_imf_button)
                    self.add_imf_button = None

                    self.end_imf = QtWidgets.QPushButton('-')
                    self.end_imf.clicked.connect(lambda: self.imf_task(end=True))
                    self.imf_layout.addWidget(self.end_imf)

                    self.finish_imf = QtWidgets.QPushButton('Finish Location')
                    self.finish_imf.clicked.connect(self.imf_task)
                    self.finish_imf.setStyleSheet("background-color: blue")
                    self.imf_layout.addWidget(self.finish_imf, alignment=QtCore.Qt.AlignRight)

                    self.finish_imf.setEnabled(False)

                elif self.mode == Mode.point:

                    self.mode = Mode.nothing
                    self.last_mode = Mode.point
                    self.choose_depicted = True
                    self.depicted_state = 'not depicted'
                    self.depicted = cycle(['depicted', 'not depicted'])

                    # extract coordinates
                    self.annotations['quality']['mlo']['imf']['location'] = self.location_coords

                    self.point_location = None
                    self.text = None
                    self.location_coords = None

                    # remove finish button
                    self.imf_layout.removeWidget(self.finish_imf)
                    self.finish_imf = None

                    self.save_imf = QtWidgets.QPushButton('Save')
                    self.save_imf.clicked.connect(lambda: self.imf_task(save=True))
                    self.save_imf.setStyleSheet("background-color: blue")
                    self.imf_layout.addWidget(self.save_imf, alignment=QtCore.Qt.AlignRight)

                    self.label_task = None
                    self.last_task = 'imf'
                    self.canvas.draw()

            else:
                self.choose_depicted = False

                # extract depicted state
                self.annotations['quality']['mlo']['imf']['depicted'] = self.depicted_state

                # change button
                self.imf_layout.removeWidget(self.save_imf)
                self.imf_layout.removeWidget(self.end_imf)
                self.save_imf = None
                self.end_imf = None

                self.add_imf_button = QtWidgets.QPushButton('Reset')
                self.add_imf_button.clicked.connect(lambda: self.reset_task(label_modality='imf'))
                self.imf_layout.addWidget(self.add_imf_button)

                # change groupbox style
                self.group_box_imf.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
                self.group_box_imf.setStyleSheet("background: rgb(75,75,75)")

                # enable groupboxes
                self.enable_groupboxes()

                self.depicted_state = 'not depicted'
                self.last_task = None

        else:
            # remove buttons
            if self.choose_depicted:
                self.imf_layout.removeWidget(self.save_imf)
            else:
                self.imf_layout.removeWidget(self.finish_imf)

            self.imf_layout.removeWidget(self.end_imf)
            self.save_imf = None
            self.finish_imf = None
            self.end_imf = None


            # add button
            self.add_imf_button = QtWidgets.QPushButton('+')
            self.add_imf_button.clicked.connect(self.imf_task)
            self.imf_layout.addWidget(self.add_imf_button)

            if self.canvas_objects['imf']:
                point = self.canvas_objects['imf'][0][0]
                text = self.canvas_objects['imf'][0][1]
                point.remove()
                text.remove()
                self.point_location = None
                self.location_coords = None
                self.canvas_objects['imf'] = []

            self.last_task = None

            self.canvas_objects['imf'] = []
            self.annotations['quality']['mlo']['imf']['location'] = None
            self.choose_depicted = False
            self.depicted_state = 'not depicted'
            self.mode = Mode.nothing
            self.canvas.draw()

            self.label_task = None

            # change groupbox style
            self.group_box_imf.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
            self.group_box_imf.setStyleSheet("background: rgb(75,75,75)")

            # enable groupboxes
            self.enable_groupboxes()

            self.canvas.draw()

    @handle_exceptions
    def muscle_task(self, value=None, label_modality=None, end=False, save=False):
        self.selectable = False
        if label_modality == 'muscle_cc':

            if self.mode == Mode.nothing and not end and not save:
                self.mode = Mode.polygon
                self.label_task = 'muscle_cc'
                self.annotations['quality']['cc']['muscle']['depicted'] = 'depicted'
                # change style
                self.group_box_muscle_cc.setObjectName("GroupBoxMuscleCC")
                self.group_box_muscle_cc.setStyleSheet("QGroupBox#GroupBoxMuscleCC { border: 2px solid rgb(100,149,237);}")

                # disable all other groupboxes
                self.disable_groupboxes(except_gb=self.group_box_muscle_cc)

                # remove add button
                self.muscle_layout_cc.removeWidget(self.muscle_cc_button)
                self.muscle_cc_button = None

                #  add end button
                # self.end_calcification = QtWidgets.QPushButton('▲')
                self.end_muscle = QtWidgets.QPushButton('-')
                self.end_muscle.clicked.connect(lambda: self.muscle_task(label_modality='muscle_cc', end=True))
                self.muscle_layout_cc.addWidget(self.end_muscle)

                self.muscle_cb = QtWidgets.QCheckBox('not depicted')
                self.muscle_cb.stateChanged.connect(self.update_depicted)
                self.muscle_layout_cc.addWidget(self.muscle_cb)

                self.save_muscle = QtWidgets.QPushButton('Save')
                self.save_muscle.clicked.connect(lambda: self.muscle_task(label_modality='muscle_cc', save=True))
                self.save_muscle.setStyleSheet("background-color: blue")
                self.muscle_layout_cc.addWidget(self.save_muscle, alignment=QtCore.Qt.AlignRight)

                self.save_muscle.setEnabled(False)

            elif self.mode == Mode.polygon or save or end:
                self.mode = Mode.nothing

                if not end and self.annotations['quality']['cc']['muscle']['depicted'] == 'depicted':
                    self.annotations['quality']['cc']['muscle']['location'] = self.draw_polygon()

                else:
                    for point in self.polygon:
                        point.remove()

                self.polygon = []
                self.polygon_x = []
                self.polygon_y = []

                self.canvas.draw()

                # change button
                self.muscle_layout_cc.removeWidget(self.end_muscle)
                self.muscle_layout_cc.removeWidget(self.muscle_cb)
                self.muscle_layout_cc.removeWidget(self.save_muscle)

                self.end_muscle = None
                self.muscle_cb = None
                self.save_muscle = None

                self.label_task = None

                if not end:
                    self.muscle_cc_button = QtWidgets.QPushButton('Reset')
                    self.muscle_cc_button.clicked.connect(lambda: self.reset_task(label_modality='muscle_cc'))
                else:
                    self.muscle_cc_button = QtWidgets.QPushButton('+')
                    self.muscle_cc_button.clicked.connect(lambda: self.muscle_task(label_modality='muscle_cc'))

                self.muscle_layout_cc.addWidget(self.muscle_cc_button)

                # change groupbox style
                self.group_box_muscle_cc.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
                self.group_box_muscle_cc.setStyleSheet("background: rgb(75,75,75)")

                # enable groupboxes
                self.enable_groupboxes()

                self.canvas.draw()

        elif label_modality == 'muscle_mlo':

            if self.mode == Mode.nothing and not end and not save:
                self.mode = Mode.polygon
                self.label_task = 'muscle_mlo'
                self.annotations['quality']['mlo']['muscle']['depicted'] = 'depicted'
                # change style
                self.group_box_muscle_mlo.setObjectName("GroupBoxMuscleMLO")
                self.group_box_muscle_mlo.setStyleSheet("QGroupBox#GroupBoxMuscleMLO { border: 2px solid rgb(100,149,237);}")

                # disable all other groupboxes
                self.disable_groupboxes(except_gb=self.group_box_muscle_mlo)

                # remove add button
                self.muscle_layout_mlo.removeWidget(self.muscle_mlo_button)
                self.muscle_mlo_button = None

                #  add end button
                # self.end_calcification = QtWidgets.QPushButton('▲')
                self.end_muscle = QtWidgets.QPushButton('-')
                self.end_muscle.clicked.connect(lambda: self.muscle_task(label_modality='muscle_mlo', end=True))
                self.muscle_layout_mlo.addWidget(self.end_muscle)

                self.muscle_cb = QtWidgets.QCheckBox('not depicted')
                self.muscle_cb.stateChanged.connect(self.update_depicted)
                self.muscle_layout_mlo.addWidget(self.muscle_cb)

                self.save_muscle = QtWidgets.QPushButton('Save')
                self.save_muscle.clicked.connect(lambda: self.muscle_task(label_modality='muscle_mlo', save=True))
                self.save_muscle.setStyleSheet("background-color: blue")
                self.muscle_layout_mlo.addWidget(self.save_muscle, alignment=QtCore.Qt.AlignRight)

                self.save_muscle.setEnabled(False)

            elif self.mode == Mode.polygon or save or end:
                self.mode = Mode.nothing

                if not end and self.annotations['quality']['mlo']['muscle']['depicted'] == 'depicted':
                    self.annotations['quality']['mlo']['muscle']['location'] = self.draw_polygon()

                else:
                    for point in self.polygon:
                        point.remove()

                self.polygon = []
                self.polygon_x = []
                self.polygon_y = []

                self.canvas.draw()

                # change button
                self.muscle_layout_mlo.removeWidget(self.end_muscle)
                self.muscle_layout_mlo.removeWidget(self.muscle_cb)
                self.muscle_layout_mlo.removeWidget(self.save_muscle)

                self.end_muscle = None
                self.muscle_cb = None
                self.save_muscle = None

                self.label_task = None

                if not end:
                    self.muscle_mlo_button = QtWidgets.QPushButton('Reset')
                    self.muscle_mlo_button.clicked.connect(lambda: self.reset_task(label_modality='muscle_mlo'))
                else:
                    self.muscle_mlo_button = QtWidgets.QPushButton('+')
                    self.muscle_mlo_button.clicked.connect(lambda: self.muscle_task(label_modality='muscle_mlo'))

                self.muscle_layout_mlo.addWidget(self.muscle_mlo_button)

                # change groupbox style
                self.group_box_muscle_mlo.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
                self.group_box_muscle_mlo.setStyleSheet("background: rgb(75,75,75)")

                # enable groupboxes
                self.enable_groupboxes()

                self.canvas.draw()



            # if self.mode == Mode.nothing:
            #     self.mode = Mode.line
            #     self.label_task = 'muscle_mlo'
            #
            #     # change style
            #     self.group_box_muscle_mlo.setObjectName("GroupBoxMuscleMLO")
            #     self.group_box_muscle_mlo.setStyleSheet("QGroupBox#GroupBoxMuscleMLO { border: 2px solid rgb(100,149,237);}")
            #     self.group_box_muscle_mlo.setTitle('')
            #
            #     # disable all other groupboxes
            #     self.disable_groupboxes(except_gb=self.group_box_muscle_mlo)
            #
            #     self.muscle_layout_mlo.removeWidget(self.muscle_mlo_button)
            #     self.muscle_mlo_button = None
            #
            #     self.end_muscle_mlo = QtWidgets.QPushButton('-')
            #     self.end_muscle_mlo.clicked.connect(lambda: self.muscle_task(label_modality='muscle_mlo', end=True))
            #     self.muscle_layout_mlo.addWidget(self.end_muscle_mlo)
            #
            #     self.save_muscle_mlo = QtWidgets.QPushButton('Save')
            #     self.save_muscle_mlo.clicked.connect(lambda: self.muscle_task(label_modality='muscle_mlo', save=True))
            #     self.save_muscle_mlo.setStyleSheet("background-color: blue")
            #     self.muscle_layout_mlo.addWidget(self.save_muscle_mlo, alignment=QtCore.Qt.AlignRight)
            #
            #     self.save_muscle_mlo.setEnabled(False)
            #
            # elif self.mode == Mode.line:
            #     self.mode = Mode.nothing
            #     self.last_mode = Mode.line
            #
            #     if not end:
            #         self.annotations['quality']['mlo']['muscle']['location'] = self.draw_line()
            #     else:
            #         for point in self.line:
            #             point.remove()
            #         self.line = []
            #         self.line_x = []
            #         self.line_y = []
            #
            #     # change button
            #     self.muscle_layout_mlo.removeWidget(self.save_muscle_mlo)
            #     self.muscle_layout_mlo.removeWidget(self.end_muscle_mlo)
            #     self.save_muscle_mlo = None
            #     self.end_muscle_mlo = None
            #
            #     if not end:
            #         self.muscle_mlo_button = QtWidgets.QPushButton('Reset')
            #         self.muscle_mlo_button.clicked.connect(lambda: self.reset_task(label_modality='muscle_mlo'))
            #     else:
            #         self.muscle_mlo_button = QtWidgets.QPushButton('+')
            #         self.muscle_mlo_button.clicked.connect(lambda: self.muscle_task(label_modality='muscle_mlo'))
            #     self.muscle_layout_mlo.addWidget(self.muscle_mlo_button)
            #
            #
            #     self.label_task = None
            #
            #     # change groupbox style
            #     self.group_box_muscle_mlo.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
            #     self.group_box_muscle_mlo.setStyleSheet("background: rgb(75,75,75)")
            #
            #     # enable groupboxes
            #     self.enable_groupboxes()
            #
            #     self.canvas.draw()

    @handle_exceptions
    def parenchyma_task(self, value=None, end=False, save=False):

        self.selectable = False
        if not end:
            if not self.choose_depicted and not save:
                if self.mode == Mode.nothing:
                    self.mode = Mode.polygon
                    self.label_task = 'parenchyma'

                    # change style
                    self.group_box_parenchyma.setObjectName("GroupBoxParenchyma")
                    self.group_box_parenchyma.setStyleSheet(
                        "QGroupBox#GroupBoxParenchyma { border: 2px solid rgb(100,149,237);}")

                    # disable all other groupboxes
                    self.disable_groupboxes(except_gb=self.group_box_parenchyma)

                    # remove add button
                    self.parenchyma_layout.removeWidget(self.add_parenchyma_button)
                    self.add_parenchyma_button = None
                    self.finish_parenchyma = None

                    #  add end calc button
                    # self.end_calcification = QtWidgets.QPushButton('▲')
                    self.end_parenchyma = QtWidgets.QPushButton('-')
                    self.end_parenchyma.clicked.connect(lambda: self.parenchyma_task(end=True))
                    self.parenchyma_layout.addWidget(self.end_parenchyma)

                    # checkbox not depicted
                    self.parenchyma_cb = QtWidgets.QCheckBox('not depicted')
                    self.parenchyma_cb.stateChanged.connect(self.update_depicted)
                    self.parenchyma_layout.addWidget(self.parenchyma_cb)

                    self.finish_location_parenchyma = QtWidgets.QPushButton('Finish Location')
                    self.finish_location_parenchyma.clicked.connect(self.parenchyma_task)
                    self.finish_location_parenchyma.setStyleSheet("background-color: blue")
                    self.parenchyma_layout.addWidget(self.finish_location_parenchyma, alignment=QtCore.Qt.AlignRight)

                elif self.mode == Mode.polygon:
                    self.mode = Mode.nothing
                    self.last_mode = Mode.polygon
                    self.choose_depicted = True
                    self.depicted = cycle(['depicted', 'partially depicted'])
                    self.depicted_state = 'partially depicted'
                    if self.projection_cc:
                        self.annotations['quality']['cc']['parenchyma']['location'] = self.draw_polygon()
                    else:
                        self.annotations['quality']['mlo']['parenchyma']['location'] = self.draw_polygon()

                    self.polygon = []
                    self.polygon_x = []
                    self.polygon_y = []
                    # change button
                    self.parenchyma_layout.removeWidget(self.finish_location_parenchyma)
                    self.parenchyma_layout.removeWidget(self.parenchyma_cb)
                    self.parenchyma_cb= None
                    self.finish_location_parenchyma = None

                    self.finish_parenchyma = QtWidgets.QPushButton('Save')
                    self.finish_parenchyma.clicked.connect(self.parenchyma_task)
                    self.finish_parenchyma.setStyleSheet("background-color: blue")
                    self.parenchyma_layout.addWidget(self.finish_parenchyma, alignment=QtCore.Qt.AlignRight)

                    self.label_task = None
                    self.last_task = 'parenchyma'
                    self.canvas.draw()

            else:
                self.choose_depicted = False
                if self.projection_cc:
                    self.annotations['quality']['cc']['parenchyma']['depicted'] = self.depicted_state
                else:
                    self.annotations['quality']['mlo']['parenchyma']['depicted'] = self.depicted_state

                self.parenchyma_layout.removeWidget(self.parenchyma_cb)
                self.parenchyma_layout.removeWidget(self.finish_parenchyma)
                self.parenchyma_layout.removeWidget(self.end_parenchyma)
                self.finish_parenchyma = None
                self.end_parenchyma = None
                self.parenchyma_cb = None
                self.add_parenchyma_button = QtWidgets.QPushButton('Reset')
                self.add_parenchyma_button.clicked.connect(lambda: self.reset_task(label_modality='parenchyma'))
                self.parenchyma_layout.addWidget(self.add_parenchyma_button)

                # change groupbox style
                self.group_box_parenchyma.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
                self.group_box_parenchyma.setStyleSheet("background: rgb(75,75,75)")

                # enable groupboxes
                self.enable_groupboxes()

                self.depicted_state = 'not depicted'
                self.last_task = None
        else:
            # remove buttons
            self.parenchyma_layout.removeWidget(self.finish_location_parenchyma)
            self.parenchyma_layout.removeWidget(self.parenchyma_cb)
            self.parenchyma_layout.removeWidget(self.finish_parenchyma)
            self.parenchyma_layout.removeWidget(self.end_parenchyma)
            self.end_parenchyma = None
            self.finish_parenchyma = None
            self.parenchyma_cb = None
            self.finish_location_parenchyma = None

            # add button
            self.add_parenchyma_button = QtWidgets.QPushButton('+')
            self.add_parenchyma_button.clicked.connect(self.parenchyma_task)
            self.parenchyma_layout.addWidget(self.add_parenchyma_button)

            # change groupbox style
            self.group_box_parenchyma.setStyleSheet('QGroupBox:title {color: rgb(252, 90, 80);}')
            self.group_box_parenchyma.setStyleSheet("background: rgb(75,75,75)")

            # enable groupboxes
            self.enable_groupboxes()

            if self.canvas_objects['parenchyma']:
                for polygon, filling, text in self.canvas_objects['parenchyma']:
                    self.reset_polygon(polygon, filling, text)
            else:
                for point in self.polygon:
                    point.remove()

            self.polygon = []
            self.polygon_x = []
            self.polygon_y = []

            self.last_task = None

            self.canvas_objects['parenchyma'] = []
            self.choose_depicted = False
            self.depicted_state = 'not depicted'
            self.mode = Mode.nothing
            self.canvas.draw()


    @handle_exceptions
    def folds_task(self, value=None, save=False, end=False):
        self.selectable = False
        if not end:
            if not self.choose_depicted and not save:
                if self.mode == Mode.nothing:

                    self.mode = Mode.polygon
                    self.label_task = 'fold'
                    self.depicted_state = 'severe'

                    # change style
                    self.group_box_folds.setObjectName("GroupBoxFolds")
                    self.group_box_folds.setStyleSheet("QGroupBox#GroupBoxFolds { border: 2px solid rgb(100,149,237);}")

                    # disable all other groupboxes
                    self.disable_groupboxes(except_gb=self.group_box_folds)

                    # remove cb
                    self.folds_layout.removeWidget(self.no_fold_cb)
                    self.no_fold_cb = None

                    # remove add button
                    self.folds_button_layout.removeWidget(self.add_folds_button)
                    self.add_folds_button = None

                    #  add end lesion button
                    self.end_folds = QtWidgets.QPushButton('-')
                    self.end_folds.clicked.connect(lambda: self.folds_task(end=True))
                    self.folds_button_layout.addWidget(self.end_folds)

                    # if reset button, remove
                    self.folds_button_layout.removeWidget(self.reset_folds_button)
                    self.reset_folds_button = QtWidgets.QPushButton('Reset')
                    self.reset_folds_button.clicked.connect(lambda: self.reset_task(label_modality='fold'))

                    self.finish_folds_button = QtWidgets.QPushButton('Finish Location')
                    self.finish_folds_button.setStyleSheet("background-color: blue")
                    self.finish_folds_button.clicked.connect(self.folds_task)
                    self.finish_folds_button.setEnabled(False)
                    self.folds_layout.addWidget(self.finish_folds_button, alignment=QtCore.Qt.AlignRight)

                elif self.mode == Mode.polygon:
                    self.mode = Mode.nothing
                    self.last_mode = Mode.polygon
                    self.choose_depicted = True
                    self.depicted = cycle(['small', 'medium', 'severe'])

                    # extract coordinates
                    self.annotations_folds['location'] = self.draw_polygon()

                    self.polygon = []
                    self.polygon_x = []
                    self.polygon_y = []
                    self.text = None

                    # remove finish button
                    self.folds_layout.removeWidget(self.finish_folds_button)
                    self.finish_folds_button = None

                    self.save_folds = QtWidgets.QPushButton('Save')
                    self.save_folds.clicked.connect(lambda: self.folds_task(save=True))
                    self.save_folds.setStyleSheet("background-color: blue")
                    self.folds_layout.addWidget(self.save_folds, alignment=QtCore.Qt.AlignRight)

                    self.label_task = None
                    self.last_task = 'fold'
                    self.canvas.draw()

            else:
                self.choose_depicted = False

                # extract depicted state
                self.annotations_folds['state'] = self.depicted_state

                if self.projection_cc:
                    self.annotations['quality']['cc']['fold'].append(copy.deepcopy(self.annotations_folds))
                else:
                    self.annotations['quality']['mlo']['fold'].append(copy.deepcopy(self.annotations_folds))

                self.annotations_folds = {'location': None, 'state': None}
                # change button
                self.folds_layout.removeWidget(self.save_folds)
                self.folds_layout.removeWidget(self.end_folds)
                self.save_folds = None
                self.end_folds = None

                # add add button
                self.add_folds_button = QtWidgets.QPushButton('+')
                self.add_folds_button.clicked.connect(self.folds_task)
                self.folds_button_layout.addWidget(self.add_folds_button)
                self.folds_button_layout.addWidget(self.reset_folds_button)




                # change groupbox style
                self.group_box_folds.setStyleSheet("background: rgb(75,75,75)")

                # enable groupboxes
                self.enable_groupboxes()

        else:
            # remove buttons
            if self.choose_depicted:
                self.folds_layout.removeWidget(self.save_folds)
            else:
                self.folds_layout.removeWidget(self.finish_folds_button)

            self.folds_button_layout.removeWidget(self.end_folds)
            self.save_folds = None
            self.finish_folds_button = None
            self.end_folds = None

            # add add button
            self.add_folds_button = QtWidgets.QPushButton('+')
            self.add_folds_button.clicked.connect(self.folds_task)
            self.folds_button_layout.addWidget(self.add_folds_button)

            if len(self.annotations['quality']['cc']['fold']) > 0 or len(
                    self.annotations['quality']['mlo']['fold']) > 0:
                self.folds_button_layout.addWidget(self.reset_folds_button)
            else:
                # no folds cb
                self.no_fold_cb = QtWidgets.QCheckBox('No Folds')
                self.no_fold_cb.stateChanged.connect(self.update_folds)

                # add to fold layout
                self.folds_layout.addWidget(self.folds_button_widget)
                self.folds_layout.addWidget(self.no_fold_cb)

            if self.choose_depicted:
                polygon, filling, text = self.canvas_objects['fold'][-1]
                self.reset_polygon(polygon, filling, text)
                self.canvas_objects['fold'].pop()

            else:
                for point in self.polygon:
                    point.remove()


            self.polygon = []
            self.text = None
            self.polygon_x = []
            self.polygon_y = []
            self.annotations_folds = {'location': None, 'state': None}

            self.last_task = None
            self.choose_depicted = False
            self.mode = Mode.nothing
            self.canvas.draw()

            self.label_task = None

            # change groupbox style
            self.group_box_folds.setStyleSheet("background: rgb(75,75,75)")

            # enable groupboxes
            self.enable_groupboxes()

            self.label_task = None
            self.canvas.draw()


    @handle_exceptions
    def clip_task(self, value=None, end=False):
        self.selectable = False
        if self.mode == Mode.nothing:
            self.mode = Mode.polygon
            self.label_task = 'clip'

            # remove add button
            self.clip_button_layout.removeWidget(self.add_clip_button)
            self.add_clip_button = None

            #  add end lesion button
            self.end_clip = QtWidgets.QPushButton('-')
            self.end_clip.clicked.connect(lambda: self.clip_task(end=True))
            self.clip_layout.addWidget(self.end_clip)

            # if reset button, remove
            self.clip_button_layout.removeWidget(self.reset_clip_button)
            self.reset_clip_button = QtWidgets.QPushButton('Reset')
            self.reset_clip_button.clicked.connect(lambda: self.reset_task(label_modality='clip'))


            self.clip_layout.removeWidget(self.no_clip_cb)
            self.no_clip_cb = None


            self.finish_clip_button = QtWidgets.QPushButton('Save')
            self.finish_clip_button.setStyleSheet("background-color: blue")
            self.finish_clip_button.clicked.connect(self.clip_task)
            self.finish_clip_button.setEnabled(False)
            self.clip_layout.addWidget(self.finish_clip_button, alignment=QtCore.Qt.AlignRight)

            # change style
            self.group_box_clip.setObjectName("GroupBoxClip")
            self.group_box_clip.setStyleSheet("QGroupBox#GroupBoxClip { border: 2px solid rgb(100,149,237);}")

            # disable all other groupboxes
            self.disable_groupboxes(except_gb=self.group_box_clip)

        elif self.mode == Mode.polygon:
            self.mode = Mode.nothing
            # --- extract data ---
            # get and draw polygon
            if not end:
                self.annotations_clip['location'] = self.draw_polygon()
                self.annotations['post_op']['clip'].append(copy.deepcopy(self.annotations_clip))
            else:
                for point in self.polygon:
                    point.remove()
            self.canvas.draw()
            # delete finish button
            self.clip_layout.removeWidget(self.finish_clip_button)
            self.finish_clip_button = None

            self.annotations_clip = {'location': None}

            self.polygon = []
            self.polygon_x = []
            self.polygon_y = []

            self.clip_button_layout.removeWidget(self.end_clip)
            self.end_clip = None

            # add add button
            self.add_clip_button = QtWidgets.QPushButton('+')
            self.add_clip_button.clicked.connect(self.clip_task)
            self.clip_button_layout.addWidget(self.add_clip_button)

            if self.annotations['post_op']['clip']:
                self.clip_button_layout.addWidget(self.reset_clip_button)
            else:
                self.no_clip_cb = QtWidgets.QCheckBox('No Clips')
                self.no_clip_cb.stateChanged.connect(self.update_clips)
                self.clip_layout.addWidget(self.no_clip_cb)

            # change groupbox style
            self.group_box_clip.setStyleSheet("background: rgb(75,75,75)")

            # enable groupboxes
            self.enable_groupboxes()

            self.label_task = None

    @handle_exceptions
    def surgery_task(self, value=None, end=False):
        self.selectable = False
        if self.mode == Mode.nothing:
            self.mode = Mode.polygon
            self.label_task = 'surgery'

            # remove add button
            self.surgery_button_layout.removeWidget(self.add_surgery_button)
            self.add_surgery_button = None

            #  add end lesion button
            self.end_surgery = QtWidgets.QPushButton('-')
            self.end_surgery.clicked.connect(lambda: self.surgery_task(end=True))
            self.surgery_layout.addWidget(self.end_surgery)

            # if reset button, remove
            self.surgery_button_layout.removeWidget(self.reset_surgery_button)
            self.reset_surgery_button = QtWidgets.QPushButton('Reset')
            self.reset_surgery_button.clicked.connect(lambda: self.reset_task(label_modality='surgery'))

            self.surgery_layout.removeWidget(self.no_surgery_cb)
            self.no_surgery_cb = None

            self.finish_surgery_button = QtWidgets.QPushButton('Save')
            self.finish_surgery_button.setStyleSheet("background-color: blue")
            self.finish_surgery_button.clicked.connect(self.surgery_task)
            self.finish_surgery_button.setEnabled(False)
            self.surgery_layout.addWidget(self.finish_surgery_button, alignment=QtCore.Qt.AlignRight)

            # change style
            self.group_box_surgery.setObjectName("GroupBoxSurgery")
            self.group_box_surgery.setStyleSheet("QGroupBox#GroupBoxSurgery { border: 2px solid rgb(100,149,237);}")

            # disable all other groupboxes
            self.disable_groupboxes(except_gb=self.group_box_surgery)


        elif self.mode == Mode.polygon:
            self.mode = Mode.nothing
            # --- extract data ---
            # get and draw polygon
            if not end:
                self.annotations_surgery['location'] = self.draw_polygon()
                self.annotations['post_op']['surgery'].append(copy.deepcopy(self.annotations_surgery))
            else:
                for point in self.polygon:
                    point.remove()
            self.canvas.draw()
            # delete finish button
            self.surgery_layout.removeWidget(self.finish_surgery_button)
            self.finish_surgery_button = None

            self.annotations_surgery = {'location': None}

            self.polygon = []
            self.polygon_x = []
            self.polygon_y = []

            self.surgery_button_layout.removeWidget(self.end_surgery)
            self.end_surgery = None

            # add add button
            self.add_surgery_button = QtWidgets.QPushButton('+')
            self.add_surgery_button.clicked.connect(self.surgery_task)
            self.surgery_button_layout.addWidget(self.add_surgery_button)

            if self.annotations['post_op']['surgery']:
                self.surgery_button_layout.addWidget(self.reset_surgery_button)
            else:
                self.no_surgery_cb = QtWidgets.QCheckBox('No Surgery')
                self.no_surgery_cb.stateChanged.connect(self.update_surgery)
                self.surgery_layout.addWidget(self.no_surgery_cb)

            # change groupbox style
            self.group_box_surgery.setStyleSheet("background: rgb(75,75,75)")

            # enable groupboxes
            self.enable_groupboxes()

            self.label_task = None

    @handle_exceptions
    def reset_task(self, value=None, label_modality=None, x=None):

        if label_modality == 'lesion':
            self.annotations['diagnostics']['lesion'] = []
            self.lesion_button_layout.removeWidget(self.reset_lesion_button)
            self.reset_lesion_button = QtWidgets.QPushButton('Reset')
            self.reset_lesion_button.clicked.connect(lambda: self.reset_task(label_modality='lesion'))

            for polygon, filling, text in self.canvas_objects['lesion']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['lesion'] = []

            if not self.no_lesion_cb:
                self.no_lesion_cb = QtWidgets.QCheckBox('No Lesions')
                self.no_lesion_cb.stateChanged.connect(self.update_lesions)
                self.lesion_layout.addWidget(self.no_lesion_cb)

        elif label_modality == 'calcification':
            self.annotations['diagnostics']['calcification'] = []
            self.calcification_button_layout.removeWidget(self.reset_calc_button)
            self.reset_calc_button = QtWidgets.QPushButton('Reset')
            self.reset_calc_button.clicked.connect(lambda: self.reset_task(label_modality='calcification'))
            for polygon, filling, text in self.canvas_objects['calcification']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['calcification'] = []
            if not self.no_calc_cb:
                self.no_calc_cb = QtWidgets.QCheckBox('No Calcifcations')
                self.no_calc_cb.stateChanged.connect(self.update_calcifications)
                self.calc_layout.addWidget(self.no_calc_cb)

        elif label_modality == 'lymphnode':
            self.annotations['diagnostics']['lymphnode'] = []

            self.lymphnodes_button_layout.removeWidget(self.reset_lymphnodes_button)
            self.reset_lymphnodes_button = QtWidgets.QPushButton('Reset')
            self.reset_lymphnodes_button.clicked.connect(lambda: self.reset_task(label_modality='lymphnode'))

            for polygon, filling, text in self.canvas_objects['lymphnode']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['lymphnode'] = []

            if not self.no_lymphnodes_cb:
                self.no_lymphnodes_cb = QtWidgets.QCheckBox('No Lymph Nodes')
                self.no_lymphnodes_cb.stateChanged.connect(self.update_lymphnodes)
                self.lymphnodes_layout.addWidget(self.no_lymphnodes_cb)

        elif label_modality == 'nipple':
            if self.projection_cc:
                self.annotations['quality']['cc']['nipple'] = {'depicted': None, 'location': None}
            else:
                self.annotations['quality']['mlo']['nipple'] = {'depicted': None, 'location': None}

            self.nipple_layout.removeWidget(self.add_nipple_button)
            self.add_nipple_button = QtWidgets.QPushButton('+')
            self.add_nipple_button.clicked.connect(self.nipple_task)
            self.nipple_layout.addWidget(self.add_nipple_button)

            for polygon, filling, text in self.canvas_objects['nipple']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['nipple'] = []

        elif label_modality == 'muscle_cc':
            self.annotations['quality']['cc']['muscle'] = {'depicted': None, 'location': None}
            self.muscle_layout_cc.removeWidget(self.muscle_cc_button)
            self.muscle_cc_button = QtWidgets.QPushButton('+')
            self.muscle_cc_button.clicked.connect(lambda: self.muscle_task(label_modality='muscle_cc'))
            self.muscle_layout_cc.addWidget(self.muscle_cc_button)

            for polygon, filling, text in self.canvas_objects['muscle_cc']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['muscle_cc'] = []

        elif label_modality == 'muscle_mlo':
            self.annotations['quality']['mlo']['muscle'] = {'depicted': None, 'location': None}
            self.muscle_layout_mlo.removeWidget(self.muscle_mlo_button)
            self.muscle_mlo_button = QtWidgets.QPushButton('+')
            self.muscle_mlo_button.clicked.connect(lambda: self.muscle_task(label_modality='muscle_mlo'))
            self.muscle_layout_mlo.addWidget(self.muscle_mlo_button)

            for polygon, filling, text in self.canvas_objects['muscle_mlo']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['muscle_mlo'] = []
            # self.annotations['quality']['mlo']['muscle']['location'] = None
            # self.muscle_layout_mlo.removeWidget(self.muscle_mlo_button)
            # self.muscle_mlo_button = QtWidgets.QPushButton('+')
            # self.muscle_mlo_button.clicked.connect(lambda: self.muscle_task(label_modality='muscle_mlo'))
            # self.muscle_layout_mlo.addWidget(self.muscle_mlo_button)
            #
            # for line, filling, text in self.canvas_objects['muscle_mlo']:
            #     self.reset_polygon(line, filling, text)
            #
            # self.canvas_objects['muscle_mlo'] = []

        elif label_modality == 'parenchyma':
            if self.projection_cc:
                self.annotations['quality']['cc']['parenchyma'] = {'depicted': None, 'location': None}
            else:
                self.annotations['quality']['mlo']['parenchyma'] = {'depicted': None, 'location': None}

            self.parenchyma_layout.removeWidget(self.add_parenchyma_button)
            self.add_parenchyma_button = QtWidgets.QPushButton('+')
            self.add_parenchyma_button.clicked.connect(self.parenchyma_task)
            self.parenchyma_layout.addWidget(self.add_parenchyma_button)

            for polygon, filling, text in self.canvas_objects['parenchyma']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['parenchyma'] = []

        elif label_modality == 'imf':

            self.annotations['quality']['mlo']['imf'] = {'depicted': None, 'location': None}

            self.imf_layout.removeWidget(self.add_imf_button)
            self.add_imf_button = QtWidgets.QPushButton('+')
            self.add_imf_button.clicked.connect(self.imf_task)
            self.imf_layout.addWidget(self.add_imf_button)

            for point, text in self.canvas_objects['imf']:
                self.reset_location(point, text)

            self.canvas_objects['imf'] = []

        elif label_modality == 'fold':


            if self.projection_cc:
                self.annotations['quality']['cc']['fold'] = []
            else:
                self.annotations['quality']['mlo']['fold'] = []

            self.folds_button_layout.removeWidget(self.reset_folds_button)
            self.reset_folds_button = QtWidgets.QPushButton('Reset')
            self.reset_folds_button.clicked.connect(lambda: self.reset_task(label_modality='fold'))

            for polygon, filling, text in self.canvas_objects['fold']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['fold'] = []

            if not self.no_fold_cb:
                self.no_fold_cb = QtWidgets.QCheckBox('No Folds')
                self.no_fold_cb.stateChanged.connect(self.update_folds)
                self.folds_layout.addWidget(self.no_fold_cb)

        elif label_modality == 'clip':
            self.annotations['post_op']['clip'] = []

            self.clip_button_layout.removeWidget(self.reset_clip_button)
            self.reset_clip_button = QtWidgets.QPushButton('Reset')
            self.reset_clip_button.clicked.connect(lambda: self.reset_task(label_modality='fold'))

            for polygon, filling, text in self.canvas_objects['clip']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['clip'] = []

            if not self.no_clip_cb:
                self.no_clip_cb = QtWidgets.QCheckBox('No Clips')
                self.no_clip_cb.stateChanged.connect(self.update_clips)
                self.clip_layout.addWidget(self.no_clip_cb)

        elif label_modality == 'surgery':
            self.annotations['post_op']['surgery'] = []

            self.surgery_button_layout.removeWidget(self.reset_surgery_button)
            self.reset_surgery_button = QtWidgets.QPushButton('Reset')
            self.reset_surgery_button.clicked.connect(lambda: self.reset_task(label_modality='surgery'))

            for polygon, filling, text in self.canvas_objects['surgery']:
                self.reset_polygon(polygon, filling, text)

            self.canvas_objects['surgery'] = []

            if not self.no_surgery_cb:
                self.no_surgery_cb = QtWidgets.QCheckBox('No Surgery')
                self.no_surgery_cb.stateChanged.connect(self.update_surgery)
                self.surgery_layout.addWidget(self.no_surgery_cb)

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
            self.attribute_layouts_dict[label_modality].addWidget(checkbox, row, column)

            column += 1

    # @handle_exceptions
    # def update_suspicious(self, value):
    #     if value == 'suspicious':
    #         self.annotations_calcification['suspicious'] = True
    #         self.finish_calc_button.setEnabled(False)
    #         #self.canvas_objects['calcification'][-1][0].set_color(c='red')
    #         #self.canvas.draw()
    #
    #     elif value == 'unsuspicious':
    #         self.annotations_calcification['suspicious'] = False
    #         if len(self.polygon) > 1:
    #             for point in self.polygon[:-1]:
    #                 point.remove()
    #             self.polygon = [self.polygon[-1]]
    #             self.polygon_x = [self.polygon_x[-1]]
    #             self.polygon_y = [self.polygon_y[-1]]
    #
    #         #self.canvas_objects['calcification'][-1][0].set_color(c='green')
    #         self.canvas.draw()

    @handle_exceptions
    def enable_groupboxes(self):
        for groupbox in self.groupboxes:
            groupbox.setEnabled(True)

        self.parent.button.setEnabled(True)

    @handle_exceptions
    def disable_groupboxes(self, except_gb=None):
        for groupbox in self.groupboxes:
            if groupbox != except_gb:
                groupbox.setEnabled(False)

        self.parent.button.setEnabled(False)

    @handle_exceptions
    def update_implant(self, state, label, value=None):
        if state == 2:
            if label == 'No Implant':
                self.implant_cb.setChecked(False)

            elif label == 'Implant':
                self.no_implant_cb.setChecked(False)

            if label == 'No Implant':
                self.annotations['post_op']['implant'] = False
            elif label == 'Implant':
                self.annotations['post_op']['implant'] = True

        elif state == 0:
            self.annotations['post_op']['implant'] = None

    @handle_exceptions
    def update_calcifications(self, value):
        if value == 0:
            self.add_calc_button.setEnabled(True)
            self.annotations['diagnostics']['calcification'] = []
        if value == 2:
            self.add_calc_button.setEnabled(False)
            self.reset_task(value=None, label_modality='calification')
            self.annotations['diagnostics']['calcification'] = 'No Calcifications'

    @handle_exceptions
    def update_magnification(self, value):
        if value == 0:
            self.annotations['info']['magnification'] = False
        if value == 2:
            self.annotations['info']['magnification'] = True


    @handle_exceptions
    def update_lesions(self, value):
        if value == 0:
            self.add_lesion_button.setEnabled(True)
            self.annotations['diagnostics']['lesion'] = []
        if value == 2:
            self.add_lesion_button.setEnabled(False)
            self.reset_task(value=None, label_modality='lesion')
            self.annotations['diagnostics']['lesion'] = 'No Lesions'

    @handle_exceptions
    def update_lymphnodes(self, value):
        if value == 0:
            self.add_lymphnode_button.setEnabled(True)
            self.annotations['diagnostics']['lymphnode'] = []
        if value == 2:
            self.add_lymphnode_button.setEnabled(False)
            self.reset_task(value=None, label_modality='lymphnode')
            self.annotations['diagnostics']['lymphnode'] = 'No Lymph Nodes'

    @handle_exceptions
    def update_clips(self, value):
        if value == 0:
            self.add_clip_button.setEnabled(True)
            self.annotations['post_op']['clip'] = []
        if value == 2:
            self.add_clip_button.setEnabled(False)
            self.reset_task(value=None, label_modality='clip')
            self.annotations['post_op']['clip'] = 'No Clips'

    @handle_exceptions
    def update_surgery(self, value):
        if value == 0:
            self.add_surgery_button.setEnabled(True)
            self.annotations['post_op']['surgery'] = []
        if value == 2:
            self.add_surgery_button.setEnabled(False)
            self.reset_task(value=None, label_modality='surgery')
            self.annotations['post_op']['surgery'] = 'No Surgery Marks'

    @handle_exceptions
    def update_folds(self, value):
        if value == 0:
            self.add_folds_button.setEnabled(True)
            if self.projection_cc:
                self.annotations['quality']['cc']['fold'] = []
            else:
                self.annotations['quality']['mlo']['fold'] = []
        if value == 2:
            self.add_folds_button.setEnabled(False)
            self.reset_task(value=None, label_modality='fold')
            if self.projection_cc:
                self.annotations['quality']['cc']['fold'] = 'No Folds'
            else:
                self.annotations['quality']['mlo']['fold'] = 'No Folds'

    def update_calc_form(self, value):
        if value == 0:
            self.calc_form = 'point'
        if value == 2:
            self.calc_form = 'polygon'

    @handle_exceptions
    def update_depicted(self, value):
        if value == 0:
            if self.label_task == 'muscle_cc':
                self.mode = Mode.polygon
                self.annotations['quality']['cc']['muscle']['depicted'] = 'depicted'
                self.save_muscle.setEnabled(False)
            if self.label_task == 'muscle_mlo':
                self.mode = Mode.polygon
                self.annotations['quality']['mlo']['muscle']['depicted'] = 'depicted'
                self.save_muscle.setEnabled(False)
            if self.label_task == 'parenchyma':
                self.mode = Mode.polygon
                if self.projection_cc:
                    self.annotations['quality']['cc']['parenchyma']['depicted'] = 'depicted'
                else:
                    self.annotations['quality']['mlo']['parenchyma']['depicted'] = 'depicted'

                self.parenchyma_layout.removeWidget(self.finish_parenchyma)
                self.finish_parenchyma = None

                self.finish_location_parenchyma = QtWidgets.QPushButton('Finish Location')
                self.finish_location_parenchyma.clicked.connect(self.parenchyma_task)
                self.finish_location_parenchyma.setStyleSheet("background-color: blue")
                self.parenchyma_layout.addWidget(self.finish_location_parenchyma, alignment=QtCore.Qt.AlignRight)
                self.finish_location_parenchyma.setEnabled(False)

        if value == 2:
            self.mode = Mode.nothing
            if self.label_task == 'imf':
                if self.point_location:
                    self.point_location.remove()
                    self.canvas_objects[self.label_task].pop()
                    self.point_location = None
                    self.text.remove()
                    self.text = None
                    self.location_coords = None
                self.annotations['quality']['mlo']['imf']['depicted'] = False
                self.annotations['quality']['mlo']['imf']['location'] = None
                self.finish_imf.setEnabled(True)

            if self.label_task == 'parenchyma':
                for point in self.polygon:
                    point.remove()
                self.polygon = []
                self.polygon_x = []
                self.polygon_y = []
                if self.projection_cc:
                    self.annotations['quality']['cc']['parenchyma']['depicted'] = 'not depicted'
                    self.annotations['quality']['cc']['parenchyma']['location'] = None
                else:
                    self.annotations['quality']['mlo']['parenchyma']['depicted'] = 'not depicted'
                    self.annotations['quality']['mlo']['parenchyma']['location'] = None

                self.parenchyma_layout.removeWidget(self.finish_location_parenchyma)
                self.finish_location_parenchyma = None

                self.finish_parenchyma = QtWidgets.QPushButton('Save')
                self.finish_parenchyma.clicked.connect(lambda: self.parenchyma_task(save=True))
                self.finish_parenchyma.setStyleSheet("background-color: blue")
                self.parenchyma_layout.addWidget(self.finish_parenchyma, alignment=QtCore.Qt.AlignRight)

            if self.label_task == 'muscle_cc':
                for point in self.polygon:
                    point.remove()
                self.polygon = []
                self.polygon_x = []
                self.polygon_y = []
                self.annotations['quality']['cc']['muscle']['depicted'] = 'not depicted'
                self.annotations['quality']['cc']['muscle']['location'] = None
                self.save_muscle.setEnabled(True)

            if self.label_task == 'muscle_mlo':
                for point in self.polygon:
                    point.remove()
                self.polygon = []
                self.polygon_x = []
                self.polygon_y = []
                self.annotations['quality']['mlo']['muscle']['depicted'] = 'not depicted'
                self.annotations['quality']['mlo']['muscle']['location'] = None
                self.save_muscle.setEnabled(True)

            self.canvas.draw()

    @handle_exceptions
    def update_density(self, state, label=None):
        if state == 2:
            if label == 'A':
                self.density_b.setChecked(False)
                self.density_c.setChecked(False)
                self.density_d.setChecked(False)

            elif label == 'B':
                self.density_a.setChecked(False)
                self.density_c.setChecked(False)
                self.density_d.setChecked(False)

            elif label == 'C':
                self.density_a.setChecked(False)
                self.density_b.setChecked(False)
                self.density_d.setChecked(False)

            elif label == 'D':
                self.density_a.setChecked(False)
                self.density_b.setChecked(False)
                self.density_c.setChecked(False)

            if label in ['A', 'B', 'C', 'D']:
                self.annotations['diagnostics']['density'] = label

        elif state == 0:
            self.annotations['diagnostics']['density'] = None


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
