import sys
from PySide6 import QtCore, QtWidgets, QtGui
import requests
import csv

from matplotlib.backends.backend_qtagg import FigureCanvas
from matplotlib.figure import Figure



class Station():
    def __init__(self, name, lat, long, elev):
        self.name = name
        self.lat = lat
        self.long = long
        self.elev = elev

    def coord_to_str(self, coord):
        s = str(coord % 100) + '″'
        coord //= 100
        s = str(coord % 100) + '′ ' + s
        coord //= 100
        s = str(coord) + '° ' + s
        return s

    def lat_to_str(self):
        return self.coord_to_str(self.lat)

    def long_to_str(self):
        return self.coord_to_str(self.long)


class Param():
    def __init__(self, en_desc, lv_desc, scale, lower_lim, upper_lim, unit):
        self.en_desc = en_desc
        self.lv_desc = lv_desc
        self.scale = scale
        self.lower_lim = lower_lim
        self.upper_lim = upper_lim
        self.unit = unit



class CollapsibleGroupBox(QtWidgets.QGroupBox):
    def __init__(self, title, checkable=True, is_checked=False):
        super().__init__(title)

        self.setCheckable(checkable)
        if checkable:
            self.setChecked(is_checked)

        self.orig_max_height = self.maximumHeight()
        
        self.toggled.connect(self.collapse)

    @QtCore.Slot()
    def collapse(self):
        if self.isChecked():
            self.setFixedHeight(self.sizeHint().height())
        else:
            self.setFixedHeight(30)


class ParamGroupBox(CollapsibleGroupBox):
    def __init__(self, title, checkable=True, is_checked=False):
        super().__init__(title, checkable, is_checked)

        # grupas elementi
        #self.lbl_color = QtWidgets.QLabel("krāsa:")
        self.lbl_fmt = QtWidgets.QLabel("stils:")
        self.lbl_lw = QtWidgets.QLabel("platums:")
        self.lbl_legend = QtWidgets.QLabel("leģenda:")

        self.btn_color_picker = QtWidgets.QPushButton('krāsa')
        self.fmt = QtWidgets.QComboBox()
        self.lw = QtWidgets.QDoubleSpinBox()
        self.legend = QtWidgets.QLineEdit()

        self.color = None
        self.btn_color_picker.clicked.connect(self.choose_color)

        self.fmt.addItems(['-', '--', '-.', ':', '.', ',', 'o', '^', 'v', '<', '>', 's',
                                  '+', 'x', 'd', '1', '2', '3', '4', 'h', 'p', '|', '_', 'D', 'H'])
        self.fmt.setCurrentText('-')

        self.lw.setMinimum(0.1)
        self.lw.setMaximum(100.0)
        self.lw.setSingleStep(0.1)
        self.lw.setValue(1.0)

        self.legend.setText(title)

        # elementu izkārtošana
        layout = QtWidgets.QGridLayout(self)

        layout.addWidget(self.btn_color_picker, 0, 0, 1, 0)
        layout.addWidget(self.lbl_fmt, 1, 0)
        layout.addWidget(self.lbl_lw, 2, 0)
        layout.addWidget(self.lbl_legend, 3, 0)

        #layout.addWidget(self.color, 0, 1)
        layout.addWidget(self.fmt, 1, 1)
        layout.addWidget(self.lw, 2, 1)
        layout.addWidget(self.legend, 3, 1)

        # aizvert grupu, ja tā nav izvēlēta
        self.collapse()

    @QtCore.Slot()
    def choose_color(self):
        # ja krāsa jau tika izvēlēta, tad tā ir initial
        if self.color:
            color = QtWidgets.QColorDialog.getColor(initial=self.color)
        else:
            color = QtWidgets.QColorDialog.getColor()#options=QtWidgets.QColorDialog.ShowAlphaChannel)

        if color.isValid():
            self.color = color



class Window(QtWidgets.QWidget):
    def __init__(self, debug=False, from_files=False):
        super().__init__()
        self.debug = debug
        self.from_files = from_files
        self.debug_message(f'no failiem: {from_files}')

    def debug_message(self, message):
        if self.debug:
            print(message)


    # ----- izvēlas, kur dabūt parametrus -----
    def params(self):
        if self.from_files:
            return self.import_params()
        else:
            return self.get_params()


    # ----- izvēlas, kur dabūt stacijas -----
    def stations(self, default_station_id):
        if self.from_files:
            return self.import_stations(default_station_id)
        else:
            return self.get_stations(default_station_id)
    

    # ----- parametri no .csv faila -----
    def import_params(self):
        with open('parametri.csv') as f:
            reader = csv.reader(f, delimiter=',')
            params_all = [row for row in reader]
            params_all.pop(0)

        params = {}
        for p in params_all:
            params[p[1]] = Param(p[2], p[3], p[4], p[5], p[6], p[7])

        return params


    # ----- stacijas no .csv faila -----
    def import_stations(self, default_station_id):
        with open('stacijas.csv') as f:
            reader = csv.reader(f, delimiter=',')
            stations_all = [row for row in reader]
            stations_all.pop(0)

        stations_all, default_station_id = self.remove_old_stations(stations_all, default_station_id)

        stations = {}
        for s in stations_all:
            stations[s[1]] = Station(s[2], s[6], s[7], s[12])

        return stations, default_station_id

    # ----- noņemam stacijas, kuras vairs nedarbojas -----
    def remove_old_stations(self, stations, default_station_id):
        j = 0
        while j < len(stations):
            if stations[j][5] != '3999-12-31T23:59:00':
                if stations[j][1] == default_station_id:
                    if j != 0:
                        default_station_id = stations[0][1]
                    else:
                        # ja neviena no jau pārbaudītajām stacijām nedarbojas, pārliek uz nākamo
                        default_station_id = stations[1][1] # ar pieņemumu, ka vismaz viena stacija darbojas
                stations.pop(j)
            else: j += 1

        return stations, default_station_id


    # ----- uztaisīt GET pieprasījumu un pārbaudīt, ka atbilde ir laba -----
    # kļūdas gadījumā atgriež None
    def get_json(self, req):
        response = requests.get(req)

        if response.ok:
            json = response.json()
            if json['success']:
                return json
            else:
                QtWidgets.QMessageBox.critical(None, 'Kļūda', 'Pieprasījumā ir kļūda, nesanāca dabūt datus.')
                self.debug_message(f'servera atbilde: {json}')
        else: 
            QtWidgets.QMessageBox.critical(None, 'Kļūda', f'Nesanāca dabūt atbildi no data.gov.lv . Statusa kods: {response.status_code}')
            self.debug_message(response.text)


    # ----- dabūt info par parametriem ar GET pieprasījumu -----
    def get_params(self):
        req = f"https://data.gov.lv/dati/lv/api/action/datastore_search_sql?sql=\
                SELECT \"ABBREVIATION\", \"EN_DESCRIPTION\", \"LV_DESCRIPTION\", \"SCALE\", \
                \"LOWER_LIMIT\", \"UPPER_LIMIT\", \"MEASUREMENT_UNIT\" \
                FROM \"38b462ac-08b9-4168-9d6e-cbaedc2e775d\""
        #        WHERE  \"ABBREVIATION\" NOT LIKE 'PHENO'"
        json = self.get_json(req)

        params = {}
        if json:
            json = json['result']['records']
            self.debug_message(f'parametru datu kopas garums: {len(json)}')

            for p in json:
                params[p['ABBREVIATION']] = Param(p['EN_DESCRIPTION'], p['LV_DESCRIPTION'], p['SCALE'],
                                                  p['LOWER_LIMIT'], p['UPPER_LIMIT'], p['MEASUREMENT_UNIT'])

        return params


    # ----- dabūt info par stacijām ar GET pieprasījumu -----
    def get_stations(self, default_station_id):
        req = f"https://data.gov.lv/dati/lv/api/action/datastore_search_sql?sql=\
                SELECT \"STATION_ID\", \"NAME\", \"LATITUDE\", \"LONGITUDE\", \"ELEVATION\" \
                FROM \"c32c7afd-0d05-44fd-8b24-1de85b4bf11d\" \
                WHERE \"END_DATE\" > NOW()"
        json = self.get_json(req)

        stations = {}
        if json:
            json = json['result']['records']
            self.debug_message(f'staciju datu kopas garums: {len(json)}')

            for s in json:
                stations[s['STATION_ID']] = Station(s['NAME'], s['LATITUDE'], s['LONGITUDE'], s['ELEVATION'])

            # ja noklusējuma stacija vairs nedarbojas, izvēlas citu
            if not (default_station_id in stations.keys()):
                default_station_id = next(iter(stations))

        return stations, default_station_id


    # ----- datetime to qt datetime -----
    def dt_to_qtdt(self, dt):
        qt_dt = QtCore.QDateTime.fromString(dt, QtCore.Qt.ISODate)#'yyyy-MM-ddtHH:mm:ss')
        qt_dt.setTimeZone(QtCore.QTimeZone.UTC)
        return qt_dt.toTimeZone(QtCore.QTimeZone.systemTimeZone())




class GraphWindow(Window):

    # ----- sākuma dati un loga apraksts -----
    def __init__(self, station_id, station_name, params=None, debug=False, from_files=False):
        super().__init__(debug=debug, from_files=from_files)


        self.setWindowTitle(f'Grafiki stacijai: {station_id}')

        # iegūst datus
        self.data, self.min_datetime, self.max_datetime = self.format_station_data(self.get_station_data(station_id))
        if params:
            self.params = params
        else:
            self.params = self.params()


        # vieta grafikam
        self.figure = Figure()
        self.canvas = FigureCanvas(self.figure)
        self.ax = self.figure.subplots()

        # loga elementi
        self.lbl_from = QtWidgets.QLabel('no:', alignment=QtCore.Qt.AlignRight)
        self.lbl_till = QtWidgets.QLabel('līdz:', alignment=QtCore.Qt.AlignRight)
        self.dt_from = QtWidgets.QDateTimeEdit()
        self.dt_till = QtWidgets.QDateTimeEdit()
        self.dt_from.setTimeZone(QtCore.QTimeZone.systemTimeZone())
        self.dt_till.setTimeZone(QtCore.QTimeZone.systemTimeZone())

        self.lbl_station = QtWidgets.QLabel(station_name, alignment=QtCore.Qt.AlignCenter)
        self.btn_plot = QtWidgets.QPushButton('zīmēt')
        self.btn_save = QtWidgets.QPushButton('saglabāt')
        self.btn_plot.clicked.connect(self.plot)
        self.btn_save.clicked.connect(self.save_graph)

        # parametru pogas
        self.gr_params = QtWidgets.QGroupBox()
        self.gr_params.setMinimumHeight(300)
        self.scr_params = QtWidgets.QScrollArea()
        self.scr_params.setWidget(self.gr_params)
        self.scr_params.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.scr_params.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        self.gr_params.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)

        params_layout = QtWidgets.QVBoxLayout(self.gr_params)
        params_layout.setSizeConstraint(QtWidgets.QLayout.SetMinAndMaxSize)

        self.gbs_params = []
        if self.data:
            for k in self.data.keys():
                self.gbs_params.append(ParamGroupBox(k))

                self.gbs_params[-1].setToolTip(self.params[k].lv_desc)

                params_layout.addWidget(self.gbs_params[-1])
        
            self.scr_params.setMinimumWidth(self.gr_params.minimumSizeHint().width() +
                                            self.scr_params.verticalScrollBar().sizeHint().width())
            self.scr_params.setMaximumWidth(self.gr_params.minimumSizeHint().width() +
                                            self.scr_params.verticalScrollBar().sizeHint().width())

            # datumu robežas un sākuma vērtības
            self.dt_from.setDateTimeRange(self.min_datetime, self.max_datetime)
            self.dt_till.setDateTimeRange(self.min_datetime, self.max_datetime)
            self.dt_from.setDateTime(self.min_datetime)
            self.dt_till.setDateTime(self.max_datetime)

        # loga izkārtojums
        layout = QtWidgets.QGridLayout()
        layout.addWidget(self.canvas, 0, 0, 3, 5)
        layout.addWidget(self.lbl_from, 3, 0)
        layout.addWidget(self.dt_from, 3, 1)
        layout.addWidget(self.lbl_till, 3, 2)
        layout.addWidget(self.dt_till, 3, 3)
        layout.addWidget(self.lbl_station, 0, 5)
        layout.addWidget(self.scr_params, 1, 5)
        layout.addWidget(self.btn_plot, 2, 5)
        layout.addWidget(self.btn_save, 3, 5)
        self.setLayout(layout)


    # ----- zīmēt grafiku -----
    @QtCore.Slot()
    def plot(self):
        if self.data:
            # notīra iepriekšējo grafiku
            self.ax.clear()

            # laika robežas, kurās janem dati
            dt_from = self.dt_from.dateTime()
            dt_till = self.dt_till.dateTime()
            # laika robežu pārbaude
            if dt_from < dt_till:
                # vai ir vismaz vienas leģendas uzraksts
                draw_legend = False

                for p in self.gbs_params:
                    if p.isChecked():
                        # vai ir leģendas label
                        if p.legend.text() != '':
                            draw_legend = True

                        # dati laika robežās
                        t, y = self.data_range(p.title(), dt_from, dt_till)
                        
                        # ja ir izvēlēta krāsa, izmanto to
                        if p.color:
                            self.ax.plot(t, y, p.fmt.currentText(), label=p.legend.text(),
                                         lw=p.lw.value(), c=p.color.name())
                        else:
                            self.ax.plot(t, y, p.fmt.currentText(), label=p.legend.text(),
                                         lw=p.lw.value())
                
                if draw_legend:
                    self.ax.legend()
                self.ax.set_xlim(t[0], t[-1])

                # x ass atzīmes
                t_ticks = [[], []]
                t_min = self.min_datetime.secsTo(dt_from) // 3600
                t_max = self.min_datetime.secsTo(dt_till) // 3600
                self.debug_message(f'{t_min=}, {t_max=}')

                # a - stundu starpība starp attēlotajiem laikiem
                if t_max - t_min >= 18:
                    a = 6
                elif t_max - t_min >= 9:
                    a = 3
                elif t_max - t_min >= 6:
                    a = 2
                else:
                    a = 1

                if dt_from.time().hour() % a:
                    t_min += (a - dt_from.time().hour() % a)
                    dt_from = dt_from.addSecs(3600 * (a - dt_from.time().hour() % a))
                while t_min <= t_max:
                    t_ticks[0].append(t_min)
                    t_ticks[1].append(dt_from.toString('H:mm'))

                    t_min += a
                    dt_from = dt_from.addSecs(3600 * a)

                self.ax.set_xticks(t_ticks[0], t_ticks[1])
                
                self.canvas.draw()

            else:
                QtWidgets.QMessageBox.critical(None, 'Kļūda', 'Datums "no" ir lielāks vai vienāds ar datumu "līdz".')
    

    # ----- dati par atbilstošu laika periodu -----
    def data_range(self, param, dt_from, dt_till):
        t = self.data[param][0]
        y = self.data[param][1]

        a, b = 0, len(t)

        for i in range(len(t)):
            if t[i] >= dt_from:
                a = i
                break

        for i in range(a, len(t)):
            if t[i] == dt_till:
                b = i+1
                break
            elif t[i] > dt_till:
                b = i
                break

        t = [i for i in range(a, b)]

        return t, y[a:b]


    # ----- saglabāt grafiku -----
    @QtCore.Slot()
    def save_graph(self):
        fname = QtWidgets.QFileDialog.getSaveFileName()
        self.figure.savefig(fname[0])


    # ----- dabūt meteoroloģiskus datus stacijai -----
    def get_station_data(self, station_id):
        req = f"https://data.gov.lv/dati/lv/api/action/datastore_search_sql?sql=\
                SELECT \"ABBREVIATION\", \"DATETIME\", \"VALUE\" from \"17460efb-ae99-4d1d-8144-1068f184b05f\" \
                WHERE \"STATION_ID\" LIKE '{station_id}' \
                ORDER BY \"DATETIME\""

        json = self.get_json(req)

        # ja sanāca dabūt atbildi bez kļūdas
        if json:
            data = json['result']['records']
            if len(data) > 0:
                self.debug_message(f'datu kopas garums: {len(data)}')
                return data


    # ----- pārveidot meteoroloģiskus datus stacijai ērtā formātā -----
    def format_station_data(self, unf_data):
        if unf_data:

            data = {}
            minDate = None
            maxDate = None

            for i in unf_data:
                abbr = i['ABBREVIATION']
                if not (abbr in data.keys()):
                    data[abbr] = [[], []]

                data[abbr][0].append(self.dt_to_qtdt(i['DATETIME']))
                data[abbr][1].append(i['VALUE'])

            for i in data.values():
                if (not minDate) or i[0][0] < minDate:
                    minDate = i[0][0]

                if (not maxDate) or i[0][-1] > maxDate:
                    maxDate = i[0][-1]

            return data, minDate, maxDate




class MainWindow(Window):

    # ----- sākuma dati un loga apraksts -----
    def __init__(self, debug=False, from_files=False):
        super().__init__(debug=debug, from_files=from_files)

        self.setWindowTitle('Laikapstākļi')
        self.graph_windows = []

        self.stations, self.default_station_id = self.stations('RIGASLU')
        self.params = self.params()


        # loga elementi
        self.cb_station = QtWidgets.QComboBox()
        self.cb_station.addItems([s.name for s in self.stations.values()])
        self.cb_station.setCurrentText(self.stations[self.default_station_id].name)

        self.btn_pull_data = QtWidgets.QPushButton('atjaunot datus')
        self.btn_pull_data.clicked.connect(self.update_data_labels)

        self.btn_graphs = QtWidgets.QPushButton('grafiki')
        self.btn_graphs.clicked.connect(self.show_graph_window)

        self.lbl_station_id = QtWidgets.QLabel('')
        self.lbl_station_lat = QtWidgets.QLabel('')
        self.lbl_station_long = QtWidgets.QLabel('')
        self.lbl_station_elev = QtWidgets.QLabel('')

        self.lbl_datetime = QtWidgets.QLabel('')#, alignment=QtCore.Qt.AlignCenter)
        self.lbl_datetime.setStyleSheet('font-size: 10px')

        self.lbl_temperature = QtWidgets.QLabel('')
        self.lbl_temperature.setStyleSheet('font-size: 30px')
        self.lbl_temperature.setToolTip(self.params['TDRY'].lv_desc)

        # vārdnīcas ar parametriem, kas tiks attēloti logā (izņemot TDRY)
        self.lbls_displayed = {}
        self.displayed = {'SAJT': 'sajūtu', 'PHENO': 'parādība', 'PRSS': 'spiediens', 'PRSL': 'jūras līmenī',
                          'WNS10': 'vid. vēja ātrums', 'WPGST': 'maks. vēja brāzmas', 'WNDD10': 'vēja virziens',
                          'RLH': 'rel. gaisa mitrums', 'VSBA': 'meteoroloģiskā redzamība',
                          'SNOWA': 'sniega biezums', 'UVIL': 'UV indekss'}
        for k in self.displayed.keys():
            self.lbls_displayed[k] = (QtWidgets.QLabel(""))
            self.lbls_displayed[k].setStyleSheet('font-size: 15px')
            # tooltip
            self.lbls_displayed[k].setToolTip(self.params[k].lv_desc)

        # elementu izvietošana
        self.layout = QtWidgets.QGridLayout(self)

        self.layout.addWidget(self.cb_station, 0, 0)
        self.layout.addWidget(self.btn_pull_data, 1, 0)
        self.layout.addWidget(self.btn_graphs, 2, 0)
        self.layout.addWidget(self.lbl_station_id, 3, 0)
        self.layout.addWidget(self.lbl_station_lat, 4, 0)
        self.layout.addWidget(self.lbl_station_long, 5, 0)
        self.layout.addWidget(self.lbl_station_elev, 6, 0)

        self.layout.addWidget(self.lbl_datetime, 0, 1)
        self.layout.addWidget(self.lbl_temperature, 1, 1, 2, 1)
        i = 3
        for k in self.displayed.keys():
            self.layout.addWidget(self.lbls_displayed[k], i, 1)
            i += 1


        self.update_data_labels()

    
    # ----- izveidot jaunu grafiku logu -----
    @QtCore.Slot()
    def show_graph_window(self):
        station_name = self.cb_station.currentText()
        station_id = self.find_station_id(station_name)

        self.graph_windows.append(GraphWindow(station_id, station_name, self.params,
                                              debug=self.debug, from_files=self.from_files))
        self.graph_windows[-1].show()


    # ----- atjaunot datu uzrakstus galvenajā logā -----
    @QtCore.Slot()
    def update_data_labels(self):
        # iegūt datus par pēdējo pieejamo stundu
        data = self.get_last_data()

        if data:
            station_name = self.cb_station.currentText()
            station_id = self.find_station_id(station_name)
            station = self.stations[station_id]
            self.lbl_station_id.setText(station_id)
            self.lbl_station_lat.setText('platums: ' + station.lat_to_str())
            self.lbl_station_long.setText('garums: ' + station.long_to_str())
            self.lbl_station_elev.setText('barometra augstums v. j. l.: ' + str(station.elev) + ' m')

            data, datetime = self.format_last_data(data)
            self.lbl_datetime.setText(datetime.toString())
            params = data.keys()

            if 'TDRY' in params:
                self.lbl_temperature.setText(str(data['TDRY']) + self.params['TDRY'].unit)
            else:
                self.lbl_temperature.setText('-')

            for k in self.displayed.keys():
                s = self.displayed[k] + ': '

                if k in params:
                    s += str(data[k])

                    unit = self.params[k].unit
                    if unit != 'index' and unit != 'code' and len(unit) > 0:
                        if unit[0] != '°' and unit[0] != '%':
                            s += ' '
                        s += unit

                else:
                    s += '-'

                self.lbls_displayed[k].setText(s)


    # ----- dabūt meteoroloģiskus datus par pēdējo stundu -----
    def get_last_data(self, station_id=None):
        # ja nav iedots station_id, izmantojam default
        if not station_id:
            station_id = self.find_station_id(self.cb_station.currentText())
            
        req_meteo = f"https://data.gov.lv/dati/lv/api/action/datastore_search_sql?sql=\
                SELECT \"ABBREVIATION\", \"DATETIME\", \"VALUE\" FROM \"17460efb-ae99-4d1d-8144-1068f184b05f\" \
                WHERE \"STATION_ID\" LIKE '{station_id}' AND \"DATETIME\" BETWEEN NOW() - INTERVAL '3 HOUR' AND NOW() \
                ORDER BY \"DATETIME\""
        json_meteo = self.get_json(req_meteo)

        req_pheno = f"https://data.gov.lv/dati/lv/api/action/datastore_search_sql?sql=\
                SELECT \"ABBREVIATION\", \"DATETIME\", \"VALUE\" FROM \"77da5b2b-ebe2-4b94-963d-8a92364a3937\" \
                WHERE \"STATION_ID\" LIKE '{station_id}' AND \"DATETIME\" BETWEEN NOW() - INTERVAL '3 HOUR' AND NOW() \
                ORDER BY \"DATETIME\""
        json_pheno = self.get_json(req_pheno)

        if json_meteo and json_pheno:
            data = json_meteo['result']['records'] + json_pheno['result']['records']
            if len(data) > 0:
                self.debug_message(f'datu kopas garums: {len(data)}')
                return data
            else:
                # kad vēl nav datu par pēdējo stundu
                req_meteo = f"https://data.gov.lv/dati/lv/api/action/datastore_search_sql?sql=\
                        SELECT \"ABBREVIATION\", \"DATETIME\", \"VALUE\" from \"17460efb-ae99-4d1d-8144-1068f184b05f\" \
                        WHERE \"STATION_ID\" LIKE '{station_id}' AND \"DATETIME\" BETWEEN NOW() - INTERVAL '4 HOUR' AND NOW() \
                        ORDER BY \"DATETIME\""
                json_meteo = self.get_json(req_meteo)

                req_pheno = f"https://data.gov.lv/dati/lv/api/action/datastore_search_sql?sql=\
                        SELECT \"ABBREVIATION\", \"DATETIME\", \"VALUE\" FROM \"77da5b2b-ebe2-4b94-963d-8a92364a3937\" \
                        WHERE \"STATION_ID\" LIKE '{station_id}' AND \"DATETIME\" BETWEEN NOW() - INTERVAL '4 HOUR' AND NOW() \
                        ORDER BY \"DATETIME\""
                json_pheno = self.get_json(req_pheno)

                if json_meteo and json_pheno:
                    data = json_meteo['result']['records'] + json_pheno['result']['records']
                    if len(data) > 0:
                        self.debug_message(f'datu kopas garums: {len(data)}; 2. mēģ.')
                        return data
                else:
                    # kad vēl nav datu par pēdējo stundu (vasarā, jo laiks tiek mainīts)
                    req_meteo = f"https://data.gov.lv/dati/lv/api/action/datastore_search_sql?sql=\
                            SELECT \"ABBREVIATION\", \"DATETIME\", \"VALUE\" from \"17460efb-ae99-4d1d-8144-1068f184b05f\" \
                            WHERE \"STATION_ID\" LIKE '{station_id}' AND \"DATETIME\" BETWEEN NOW() - INTERVAL '5 HOUR' AND NOW() \
                            ORDER BY \"DATETIME\""
                    json_meteo = self.get_json(req_meteo)

                    req_pheno = f"https://data.gov.lv/dati/lv/api/action/datastore_search_sql?sql=\
                            SELECT \"ABBREVIATION\", \"DATETIME\", \"VALUE\" FROM \"77da5b2b-ebe2-4b94-963d-8a92364a3937\" \
                            WHERE \"STATION_ID\" LIKE '{station_id}' AND \"DATETIME\" BETWEEN NOW() - INTERVAL '5 HOUR' AND NOW() \
                            ORDER BY \"DATETIME\""
                    json_pheno = self.get_json(req_pheno)

                    if json_meteo and json_pheno:
                        data = json_meteo['result']['records'] + json_pheno['result']['records']
                        if len(data) > 0:
                            self.debug_message(f'datu kopas garums: {len(data)}; 3. mēģ.')
                            return data

                        else:
                            QtWidgets.QMessageBox.critical(None, 'Kļūda', 'Nav pietiekami jaunu datu.')


    # ----- pārveidot pēdējas stundas datus ērtajā formātā -----
    def format_last_data(self, unf_data):
        data = {}
        
        for i in unf_data:
            data[i['ABBREVIATION']] = i['VALUE']

        return data, self.dt_to_qtdt(unf_data[0]['DATETIME'])


    # ----- atrast staciju ar doto nosaukumu -----
    def find_station_id(self, name):
        for k in self.stations.keys():
            if self.stations[k].name == name:
                return k





if __name__ == "__main__":
    # -d/--debug; -g/--graph-only; -h/--help
    args = sys.argv[1:]

    if '-h' in args or '--help' in args:
        print('''
    LVĢMC datu no data.gov.lv attēlošana.
Opcijas:
 -h, --help:        attēlot šo paziņojumu
 -d, --debug:       atkļūdošanas režīms, tiek izvadīta informācija konsolē
 -g, --graph-only:  rādīt tikai grafiku logu stacijai "RIGASLU"
 -f, --files:       izmantott staciju un parametru informaciju no stacijas.csv un parametri.csv
              ''')
        sys.exit()

    debug = ('-d' in args or '--debug' in args)
    files = ('-f' in args or '--files' in args)


    app = QtWidgets.QApplication([])

    if '-g' in args or '--graph-only' in args:
        widget = GraphWindow('RIGASLU', 'Rīga Universitāte', debug=debug, from_files=files)
    else:
        widget = MainWindow(debug=debug, from_files=files)

    widget.show()
    sys.exit(app.exec())
