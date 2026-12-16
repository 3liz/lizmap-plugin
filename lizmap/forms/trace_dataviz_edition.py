"""Dialog for editing a trace in the dataviz window."""

from __future__ import annotations

from collections import OrderedDict
from typing import TYPE_CHECKING

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QShowEvent
from qgis.PyQt.QtWidgets import QDialog, QDialogButtonBox, QWidget
from qgis.utils import OverrideCursor

from lizmap.definitions.base import InputType, InputTypeError
from lizmap.definitions.dataviz import (
    AggregationType,
    DatavizDefinitions,
    GraphType,
    TraceAxis,
    trace_setting_available,
    trace_setting_value,
)
from lizmap.definitions.definitions import LwcVersions
from lizmap.forms.base_edition_dialog import fill_list_widget
from lizmap.qt_style_sheets import NEW_FEATURE_CSS
from lizmap.toolbelt.convert import as_boolean
from lizmap.toolbelt.i18n import tr
from lizmap.toolbelt.resources import load_ui
from lizmap.toolbelt.statistics import estimated_distinct_count, estimated_sum, largest_absolute_value

if TYPE_CHECKING:
    from qgis.core import QgsVectorLayer

__copyright__ = "Copyright 2020, 3Liz"
__license__ = "GPL version 3"
__email__ = "info@3liz.org"


CLASS = load_ui("ui_trace.ui")

# The ratio between the orders of magnitude of two traces from which
# the secondary axis is suggested
MAGNITUDE_RATIO = 10


def values_magnitude(
    layer: QgsVectorLayer | None,
    y_field: str,
    aggregation: str | None,
    x_field: str,
    groups: int | None = None,
) -> float | None:
    """Estimate the order of magnitude of the values of a trace.

    The estimation is quick, even on a heavy layer. Without aggregation, or with an aggregation
    giving a value of the field (average, maximum…), it is the largest absolute value of the field,
    given by the data provider. For a count or a sum, it is the number of features or their sum,
    divided by the number of distinct X values. The sum and the number of distinct X values are
    estimated from a sample.

    :param layer: The vector layer of the chart.
    :param y_field: The Y field of the trace.
    :param aggregation: The aggregation of the trace.
    :param x_field: The X field of the chart, grouping the values for a count or a sum.
    :param groups: The number of distinct X values if already known, to avoid counting them again.
    :return: The order of magnitude, or None if it can not be estimated
    """
    if not layer or not y_field or layer.fields().indexFromName(y_field) < 0:
        return None

    # Count or sum by X value: the mean value of a group
    if aggregation in (AggregationType.Count.value["data"], AggregationType.Sum.value["data"]):
        if groups is None:
            groups = estimated_distinct_count(layer, x_field)
        if groups == 0:
            return None
        if aggregation == AggregationType.Count.value["data"]:
            # The number of features is unknown for some data providers
            count = layer.featureCount()
            return count / groups if count >= 0 else None
        # The sum is estimated from a sample, to avoid reading all the features
        total = estimated_sum(layer, y_field, absolute=True)
        return total / groups if total is not None else None

    # Otherwise, the largest absolute value of the field
    return largest_absolute_value(layer, y_field)


class TraceDatavizEditionDialog(QDialog, CLASS):
    def __init__(
        self,
        parent: QWidget | None,
        layer: QgsVectorLayer | None,
        graph: GraphType,
        uniques: list[str],
        lwc_version: LwcVersions | None = None,
        other_traces: list[dict] | None = None,
        x_field: str = "",
    ):
        """Constructor of the dialog to add or edit a trace of a chart.

        :param parent: The parent widget.
        :param layer: The vector layer of the chart, used by the field widgets.
        :param graph: The type of the chart.
        :param uniques: The Y fields already used by the other traces of the chart.
        :param lwc_version: The target Lizmap Web Client version, used to highlight the
            settings which are not available in this version. The latest version if None.
        :param other_traces: The other traces of the chart, to suggest the secondary axis.
        :param x_field: The X field of the chart, to estimate the values of a count or a sum.
        """
        super().__init__(parent)
        self.config = DatavizDefinitions()
        self._graph = graph
        self._layer = layer
        self.uniques = uniques
        self._other_traces = other_traces if other_traces else []
        self._x_field = x_field
        # Cache of the orders of magnitude, by Y field and aggregation
        self._magnitudes: dict[tuple[str, str | None], float | None] = {}
        # Cache of the number of distinct X values, None until counted
        self._groups: int | None = None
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
        self.config.add_layer_widget("trace_axis", self.trace_axis)
        self.config.add_layer_widget("trace_axis_reversed", self.trace_axis_reversed)
        self.config.add_layer_widget("trace_unit", self.trace_unit)
        self.config.add_layer_widget("colorfield", self.color_field)
        self.config.add_layer_widget("color", self.color)
        self.config.add_layer_widget("z_field", self.z_field)

        self.config.add_layer_label("y_field", self.label_y_field)
        self.config.add_layer_label("trace_name", self.label_trace_name)
        self.config.add_layer_label("trace_type", self.label_trace_type)
        self.config.add_layer_label("trace_aggregation", self.label_trace_aggregation)
        self.config.add_layer_label("trace_axis", self.label_trace_axis)
        self.config.add_layer_label("trace_unit", self.label_trace_unit)
        self.config.add_layer_label("colorfield", self.label_color)
        self.config.add_layer_label("z_field", self.label_z_field)

        # Fill the trace type and aggregation lists: unlike the parent dialog, this dialog
        # does not inherit from BaseEditionDialog, which fills the lists in setup_ui()
        fill_list_widget(self.trace_type, self.config.layer_config["trace_type"])
        fill_list_widget(self.trace_aggregation, self.config.layer_config["trace_aggregation"])
        fill_list_widget(self.trace_axis, self.config.layer_config["trace_axis"])

        # The trace type and the value axis can be chosen only in the charts combining several
        # trace types, the unit also in a pie chart: the chart types are given by the definitions
        for key in self.config.layer_config["traces"]["items"]:
            definition = self.config.layer_config[key]
            if "graph_types" not in definition:
                continue
            available = trace_setting_available(definition, self._graph)
            definition["widget"].setVisible(available)
            if definition.get("label"):
                definition["label"].setVisible(available)

        self.trace_axis_reversed.setToolTip(self.config.layer_config["trace_axis_reversed"]["tooltip"])
        self.trace_unit.setPlaceholderText(tr('For example "mm" or "°C"'))
        self.trace_unit.setToolTip(self.config.layer_config["trace_unit"]["tooltip"])

        # The secondary axis is suggested for values of another order of magnitude
        self.axis_suggestion.setStyleSheet("QLabel { font-style: italic; }")
        self.axis_suggestion.setVisible(False)
        self.y_field.fieldChanged.connect(self.check_axis_suggestion)
        self.trace_aggregation.currentIndexChanged.connect(self.check_axis_suggestion)
        self.trace_axis.currentIndexChanged.connect(self.check_axis_suggestion)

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
        # The secondary axis suggestion reads the layer: it is checked when the dialog is shown,
        # after the trace is loaded, not in the constructor

    def showEvent(self, event: QShowEvent) -> None:
        """Check the secondary axis suggestion when the dialog is shown.

        :param event: The show event.
        """
        super().showEvent(event)
        self.check_axis_suggestion()

    def version_lwc(self) -> None:
        """Highlight the labels of the settings which are not available in the target LWC version.

        Unlike the parent dialog, this dialog does not inherit from BaseEditionDialog,
        which does it for the definitions with a "version" key.
        """
        for definition in self.config.layer_config.values():
            version = definition.get("version")
            # A checkbox has no label: the checkbox itself is highlighted
            widget = definition.get("widget") if definition["type"] == InputType.CheckBox else None
            label = definition.get("label") or widget
            if not version or not label:
                continue
            label.setStyleSheet(NEW_FEATURE_CSS if self._lwc_version < version else "")

    def has_trace_type(self) -> bool:
        """Tell if each trace of the chart can have its own type.

        :return: True if the chart type allows combining several trace types
        """
        return trace_setting_available(self.config.layer_config["trace_type"], self._graph)

    def has_unit(self) -> bool:
        """Tell if the unit of the values of the trace can be given.

        :return: True if the chart type displays the unit
        """
        return trace_setting_available(self.config.layer_config["trace_unit"], self._graph)

    def _magnitude(self, y_field: str, aggregation: str | None) -> float | None:
        """Get the order of magnitude of the values of a trace, computed only once.

        :param y_field: The Y field of the trace.
        :param aggregation: The aggregation of the trace.
        :return: The order of magnitude, or None if it can not be estimated
        """
        key = (y_field, aggregation)
        if key in self._magnitudes:
            return self._magnitudes[key]

        # The estimate reads the layer, which can take a while on a heavy layer
        with OverrideCursor(Qt.CursorShape.WaitCursor):
            by_group = aggregation in (AggregationType.Count.value["data"], AggregationType.Sum.value["data"])
            if by_group and self._groups is None:
                self._groups = estimated_distinct_count(self._layer, self._x_field)
            self._magnitudes[key] = values_magnitude(
                self._layer, y_field, aggregation, self._x_field, self._groups
            )
        return self._magnitudes[key]

    def axis_suggested(self) -> bool:
        """Tell if the secondary axis should be suggested for the trace.

        It is suggested if the trace is on the primary axis, and if its values have another
        order of magnitude than the values of another trace on the primary axis.

        :return: True if the secondary axis is suggested
        """
        if not self.has_trace_type():
            return False
        if self.trace_axis.currentData() == TraceAxis.Secondary.value["data"]:
            return False

        magnitude = self._magnitude(self.y_field.currentField(), self.trace_aggregation.currentData())
        if not magnitude:
            return False

        # Compare with the other traces on the primary axis
        for trace in self._other_traces:
            if trace.get("trace_axis") == TraceAxis.Secondary.value["data"]:
                continue
            other = self._magnitude(trace.get("y_field", ""), trace.get("trace_aggregation") or None)
            if not other:
                continue
            if max(magnitude, other) / min(magnitude, other) >= MAGNITUDE_RATIO:
                return True
        return False

    def check_axis_suggestion(self) -> None:
        """Show or hide the suggestion of the secondary axis."""
        suggested = self.axis_suggested()
        self.axis_suggestion.setVisible(suggested)
        if suggested:
            self.axis_suggestion.setText(
                tr(
                    "The values of this trace have another order of magnitude than the other traces "
                    "on the primary axis: the secondary axis is advised."
                )
            )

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
            elif definition["type"] == InputType.CheckBox:
                value = definition["widget"].isChecked()
            elif definition["type"] == InputType.Text:
                value = definition["widget"].text().strip()
            elif definition["type"] == InputType.List:
                value = definition["widget"].currentData()
            else:
                raise InputTypeError(f'InputType "{definition["type"]}" not implemented')

            # A setting not available for the chart type is saved empty
            data[key] = trace_setting_value(definition, self._graph, value)
        return data

    def load_form(self, data: OrderedDict) -> None:
        """Load a dictionary into the form.

        The secondary axis suggestion is not checked for each loaded setting, but only once
        at the end, if the dialog is already shown, or when it is shown.

        :param data: The trace data.
        """
        # Block the signals of the settings used by the secondary axis suggestion
        widgets = (self.y_field, self.trace_aggregation, self.trace_axis)
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self._load_settings(data)
        finally:
            for widget in widgets:
                widget.blockSignals(False)

        if self.isVisible():
            self.check_axis_suggestion()

    def _load_settings(self, data: OrderedDict) -> None:
        """Load the settings of a trace into the widgets.

        :param data: The trace data.
        """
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
            elif definition["type"] == InputType.CheckBox:
                definition["widget"].setChecked(as_boolean(value) if value else False)
            elif definition["type"] == InputType.Text:
                definition["widget"].setText(value if value else "")
            elif definition["type"] == InputType.List:
                # An empty aggregation, copied from the chart of a legacy project,
                # means no aggregation
                if key == "trace_aggregation" and value == "":
                    value = AggregationType.No.value["data"]
                # An empty or missing trace type means the type of the chart
                if key == "trace_type" and not value:
                    value = ""
                # An empty axis means the primary axis
                if key == "trace_axis" and not value:
                    value = TraceAxis.Primary.value["data"]
                # Select the item with the saved value, keep the default otherwise
                index = definition["widget"].findData(value)
                if index >= 0:
                    definition["widget"].setCurrentIndex(index)
            else:
                raise InputTypeError(f'InputType "{definition["type"]}" not implemented')
