"""Dialog for editing a trace in the dataviz window."""

from __future__ import annotations

from collections import OrderedDict
from typing import TYPE_CHECKING

from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QDialog, QDialogButtonBox, QWidget

from lizmap.definitions.base import InputType, InputTypeError
from lizmap.definitions.dataviz import (
    COMBINABLE_GRAPH_TYPES,
    AggregationType,
    DatavizDefinitions,
    GraphType,
)
from lizmap.definitions.definitions import LwcVersions
from lizmap.forms.base_edition_dialog import fill_list_widget
from lizmap.qt_style_sheets import NEW_FEATURE_CSS
from lizmap.toolbelt.i18n import tr
from lizmap.toolbelt.resources import load_ui

if TYPE_CHECKING:
    from qgis.core import QgsVectorLayer

__copyright__ = "Copyright 2020, 3Liz"
__license__ = "GPL version 3"
__email__ = "info@3liz.org"


CLASS = load_ui("ui_trace.ui")


class TraceDatavizEditionDialog(QDialog, CLASS):
    def __init__(
        self,
        parent: QWidget | None,
        layer: QgsVectorLayer | None,
        graph: GraphType,
        uniques: list[str],
        lwc_version: LwcVersions | None = None,
    ):
        """Constructor of the dialog to add or edit a trace of a chart.

        :param parent: The parent widget.
        :param layer: The vector layer of the chart, used by the field widgets.
        :param graph: The type of the chart.
        :param uniques: The Y fields already used by the other traces of the chart.
        :param lwc_version: The target Lizmap Web Client version, used to highlight the
            settings which are not available in this version. The latest version if None.
        """
        super().__init__(parent)
        self.config = DatavizDefinitions()
        self._graph = graph
        self._layer = layer
        self.uniques = uniques
        self._lwc_version = lwc_version if lwc_version else LwcVersions.latest()
        self.setupUi(self)
        self.setWindowTitle(tr("Dataviz Trace"))

        self.y_field.setLayer(self._layer)
        self.color_field.setLayer(self._layer)
        self.z_field.setLayer(self._layer)

        self.config.add_layer_widget("y_field", self.y_field)
        self.config.add_layer_widget("trace_name", self.trace_name)
        self.config.add_layer_widget("trace_type", self.trace_type)
        self.config.add_layer_widget("trace_aggregation", self.trace_aggregation)
        self.config.add_layer_widget("colorfield", self.color_field)
        self.config.add_layer_widget("color", self.color)
        self.config.add_layer_widget("z_field", self.z_field)

        self.config.add_layer_label("y_field", self.label_y_field)
        self.config.add_layer_label("trace_name", self.label_trace_name)
        self.config.add_layer_label("trace_type", self.label_trace_type)
        self.config.add_layer_label("trace_aggregation", self.label_trace_aggregation)
        self.config.add_layer_label("colorfield", self.label_color)
        self.config.add_layer_label("z_field", self.label_z_field)

        # Fill the trace type and aggregation lists: unlike the parent dialog, this dialog
        # does not inherit from BaseEditionDialog, which fills the lists in setup_ui()
        fill_list_widget(self.trace_type, self.config.layer_config["trace_type"])
        fill_list_widget(self.trace_aggregation, self.config.layer_config["trace_aggregation"])

        # The trace type can be chosen only in the charts combining several trace types,
        # the type of the chart is selected by default
        self.label_trace_type.setVisible(self.has_trace_type())
        self.trace_type.setVisible(self.has_trace_type())
        self._select_chart_trace_type()

        self.y_field.setAllowEmptyFieldName(False)
        self.trace_name.setPlaceholderText(tr("Alias of the Y field by default"))
        self.trace_name.setToolTip(self.config.layer_config["trace_name"]["tooltip"])
        self.color_field.setAllowEmptyFieldName(True)
        self.z_field.setAllowEmptyFieldName(True)

        self.button_box.button(QDialogButtonBox.StandardButton.Cancel).clicked.connect(self.close)
        self.button_box.button(QDialogButtonBox.StandardButton.Ok).clicked.connect(self.accept)
        self.error.setVisible(False)

        color_definition = self.config.layer_config["color"]
        self.color.setDefaultColor(QColor(color_definition["default"]))
        self.color.setToDefaultColor()

        self.color_field.setAllowEmptyFieldName(True)
        self.color_field.setCurrentIndex(0)
        self.color_field.currentTextChanged.connect(self.check_y_color_field)
        self.check_y_color_field()

        # Z Field
        if self._graph == GraphType.Sunburst:
            self.label_z_field.setVisible(True)
            self.z_field.setVisible(True)
            self.z_field.setAllowEmptyFieldName(False)
        else:
            self.label_z_field.setVisible(False)
            self.z_field.setVisible(False)
            self.z_field.setAllowEmptyFieldName(True)
            self.z_field.setCurrentIndex(0)

        # Color field
        histo_2d = self._graph == GraphType.Histogram2D
        self.label_color.setVisible(not histo_2d)
        self.color_field.setVisible(not histo_2d)
        self.color.setVisible(not histo_2d)

        self.version_lwc()

    def version_lwc(self) -> None:
        """Highlight the labels of the settings which are not available in the target LWC version.

        Unlike the parent dialog, this dialog does not inherit from BaseEditionDialog,
        which does it for the definitions with a "version" key.
        """
        for definition in self.config.layer_config.values():
            version = definition.get("version")
            label = definition.get("label")
            if not version or not label:
                continue
            label.setStyleSheet(NEW_FEATURE_CSS if self._lwc_version < version else "")

    def has_trace_type(self) -> bool:
        """Tell if each trace of the chart can have its own type.

        :return: True if the chart type allows combining several trace types
        """
        return self._graph in COMBINABLE_GRAPH_TYPES

    def _select_chart_trace_type(self) -> None:
        """Select the type of the chart in the trace type list, if the chart allows it."""
        if not self.has_trace_type():
            return
        index = self.trace_type.findData(self._graph.value["data"])
        if index >= 0:
            self.trace_type.setCurrentIndex(index)

    def check_y_color_field(self):
        """Enable or disable the color input."""
        if self.color_field.currentField() == "":
            self.color.setToDefaultColor()
            self.color.setEnabled(True)
        else:
            self.color.setToNull()
            self.color.setEnabled(False)

    def validate(self):
        y_field = self.y_field.currentField()
        if y_field == "":
            return tr("Y field is required.")
        if y_field in self.uniques:
            return tr("This Y field is already existing.")
        return None

    def accept(self):
        message = self.validate()
        if message:
            self.error.setVisible(True)
            self.error.setText(message)
        else:
            super().accept()

    def save_form(self) -> OrderedDict:
        """Save the form into a dictionary."""
        data = OrderedDict()

        for key in self.config.layer_config["traces"]["items"]:
            definition = self.config.layer_config[key]
            if definition["type"] == InputType.Field:
                value = definition["widget"].currentField()
            elif definition["type"] == InputType.Color:
                widget = definition["widget"]
                if widget.isNull():
                    value = ""
                else:
                    value = widget.color().name()
            elif definition["type"] == InputType.Text:
                value = definition["widget"].text().strip()
            elif definition["type"] == InputType.List:
                value = definition["widget"].currentData()
                # No trace type if the chart does not combine several trace types
                if key == "trace_type" and not self.has_trace_type():
                    value = ""
            else:
                raise InputTypeError(f'InputType "{definition["type"]}" not implemented')

            data[key] = value
        return data

    def load_form(self, data: OrderedDict) -> None:
        """Load a dictionary into the form."""
        for key in self.config.layer_config["traces"]["items"]:
            definition = self.config.layer_config[key]
            value = data.get(key)
            if definition["type"] == InputType.Field:
                definition["widget"].setField(value)
            elif definition["type"] == InputType.Color:
                color = QColor(value)
                if color.isValid():
                    definition["widget"].setDefaultColor(color)
                    definition["widget"].setColor(color)
                else:
                    definition["widget"].setToNull()
            elif definition["type"] == InputType.Text:
                definition["widget"].setText(value if value else "")
            elif definition["type"] == InputType.List:
                # An empty aggregation, copied from the chart of a legacy project,
                # means no aggregation
                if key == "trace_aggregation" and value == "":
                    value = AggregationType.No.value["data"]
                # An empty trace type means the type of the chart
                if key == "trace_type" and not value:
                    self._select_chart_trace_type()
                    continue
                # Select the item with the saved value, keep the default otherwise
                index = definition["widget"].findData(value)
                if index >= 0:
                    definition["widget"].setCurrentIndex(index)
            else:
                raise InputTypeError(f'InputType "{definition["type"]}" not implemented')
