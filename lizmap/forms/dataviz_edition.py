"""Dialog for dataviz edition."""

from __future__ import annotations

import logging

from typing import TYPE_CHECKING, Any

from qgis.core import QgsApplication, QgsMapLayerProxyModel
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QIcon
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHeaderView,
    QTableWidgetItem,
)

from lizmap.definitions.base import InputType, InputTypeError
from lizmap.definitions.dataviz import (
    COMBINABLE_GRAPH_TYPES,
    UNIT_GRAPH_TYPES,
    DatavizDefinitions,
    GraphType,
)
from lizmap.definitions.definitions import LwcVersions
from lizmap.forms.base_edition_dialog import BaseEditionDialog, UnknownError
from lizmap.forms.trace_dataviz_edition import TraceDatavizEditionDialog
from lizmap.table_manager.base import CellError
from lizmap.toolbelt.convert import as_boolean
from lizmap.toolbelt.i18n import tr
from lizmap.toolbelt.resources import load_ui, plugin_name

if TYPE_CHECKING:
    from lizmap.dialogs.main import LizmapDialog

LOGGER = logging.getLogger(plugin_name())


CLASS = load_ui("ui_form_dataviz.ui")


class DatavizEditionDialog(BaseEditionDialog, CLASS):
    def __init__(
        self,
        parent: LizmapDialog | None = None,
        unicity: dict[str, str] | None = None,
        lwc_version: LwcVersions | None = None,
    ):
        super().__init__(parent, unicity, lwc_version)
        self.setupUi(self)
        self.parent = parent
        self.config = DatavizDefinitions()
        self.config.add_layer_widget("title", self.title)
        self.config.add_layer_widget("title_popup", self.title_popup)
        self.config.add_layer_widget("type", self.type_graph)
        self.config.add_layer_widget("description", self.text_description)
        self.config.add_layer_widget("layerId", self.layer)
        self.config.add_layer_widget("x_field", self.x_field)
        self.config.add_layer_widget("aggregation", self.aggregation)
        self.config.add_layer_widget("traces", self.traces)
        self.config.add_layer_widget("html_template", self.html_template)
        self.config.add_layer_widget("layout", self.json_layout)
        self.config.add_layer_widget("horizontal", self.horizontal)
        self.config.add_layer_widget("stacked", self.stacked)
        self.config.add_layer_widget("popup_display_child_plot", self.popup_display_child_plot)
        self.config.add_layer_widget("trigger_filter", self.refresh_if_filtered)
        self.config.add_layer_widget("only_show_child", self.only_show_child)
        self.config.add_layer_widget("display_legend", self.display_legend)
        self.config.add_layer_widget("display_when_layer_visible", self.display_when_layer_visible)
        self.config.add_layer_widget("uuid", self.uuid)

        self.config.add_layer_label("title", self.label_title)
        self.config.add_layer_label("title_popup", self.label_title_popup)
        self.config.add_layer_label("type", self.label_type)
        self.config.add_layer_label("description", self.label_description)
        self.config.add_layer_label("layerId", self.label_layer)
        self.config.add_layer_label("x_field", self.label_x_field)
        self.config.add_layer_label("aggregation", self.label_aggregation)
        self.config.add_layer_label("traces", self.label_traces)
        self.config.add_layer_label("html_template", self.label_html_template)
        self.config.add_layer_label("layout", self.label_layout)
        self.config.add_layer_label("uuid", self.label_uuid)

        # noinspection PyCallByClass,PyArgumentList
        self.add_trace.setText("")
        self.add_trace.setIcon(QIcon(QgsApplication.iconPath("symbologyAdd.svg")))
        self.add_trace.setToolTip(tr("Add a new trace to the chart."))
        self.remove_trace.setText("")
        self.remove_trace.setIcon(QIcon(QgsApplication.iconPath("symbologyRemove.svg")))
        self.remove_trace.setToolTip(tr("Remove the selected trace from the chart."))
        self.edit_trace.setText("")
        self.edit_trace.setIcon(QIcon(QgsApplication.iconPath("symbologyEdit.svg")))
        self.edit_trace.setToolTip(tr("Edit the selected trace of the chart."))

        self.add_trace_html.setText("")
        self.add_trace_html.setIcon(QIcon(QgsApplication.iconPath("symbologyAdd.svg")))
        self.add_trace_html.setToolTip(tr("Add the trace in the HTML."))
        self.add_trace_html.clicked.connect(self.add_current_trace_html)

        # Set traces table
        items = self.config.layer_config["traces"]["items"]
        self.traces.setColumnCount(len(items))
        for i, item in enumerate(items):
            sub_definition = self.config.layer_config[item]
            column = QTableWidgetItem(sub_definition["header"])
            column.setToolTip(sub_definition["tooltip"])
            self.traces.setHorizontalHeaderItem(i, column)
        header = self.traces.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

        self.traces.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.traces.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.traces.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.traces.setAlternatingRowColors(True)

        self.layer.setFilters(QgsMapLayerProxyModel.Filter.VectorLayer)
        self.layer.layerChanged.connect(self.current_layer_changed)
        self.layer.layerChanged.connect(self.check_layer_wfs)

        self.x_field.setLayer(self.layer.currentLayer())

        self.type_graph.currentTextChanged.connect(self.check_form_graph_type)
        self.add_trace.clicked.connect(self.add_new_trace)
        self.remove_trace.clicked.connect(self.remove_selection)
        self.edit_trace.clicked.connect(self.edit_selected_trace)
        # A double click on a trace also opens it for edition
        self.traces.cellDoubleClicked.connect(self.edit_trace_row)

        self.lwc_versions[LwcVersions.Lizmap_3_7] = [
            self.label_title_popup,
            self.refresh_if_filtered,
        ]
        # The edition of a trace is available since LWC 3.11
        self.lwc_versions[LwcVersions.Lizmap_3_11] = [self.edit_trace]

        self.setup_ui()
        self.check_form_graph_type()
        self.check_layer_wfs()

    def check_layer_wfs(self):
        """When the layer has changed in the combobox, check if the layer is published as WFS."""
        layer = self.layer.currentLayer()
        if not layer:
            self.show_error(tr("A layer is mandatory."))
            return

        not_in_wfs = self.is_layer_in_wfs(layer)
        self.show_error(not_in_wfs)

    # TODO Find if value is typable
    def load_collection(self, value: Any) -> None:
        """Load a collection into the table from JSON string."""
        for trace in value:
            row = self.traces.rowCount()
            self.traces.setRowCount(row + 1)
            self._edit_trace_row(row, trace)
        self.check_trace_action()

    def primary_keys_collection(self) -> list:
        """Return the list of unique values in the collection."""
        values = []
        for row in range(self.traces.rowCount()):
            item = self.traces.item(row, 0)
            cell = item.data(Qt.ItemDataRole.UserRole)
            values.append(cell)
        return values

    def save_collection(self) -> list:
        """Save a collection into JSON"""
        return [self._trace_row_data(row) for row in range(self.traces.rowCount())]

    def _trace_row_data(self, row: int) -> dict:
        """Read the data of a trace from a row of the table.

        :param row: The row of the trace in the table
        :return: The trace data, with a value for each item of the trace definition
        """
        trace_data = {}
        collection_definition = self.config.layer_config["traces"]
        for i, sub_key in enumerate(collection_definition["items"]):
            input_type = self.config.layer_config[sub_key]["type"]
            item = self.traces.item(row, i)

            if item is None:
                # Safeguard
                # Do not put if not item, it might be False
                raise CellError(f"Cell is not initialized ({row}, {i})")

            cell = item.data(Qt.ItemDataRole.UserRole)
            if cell is None:
                # Safeguard
                # Do not put if not cell, it might be False
                raise CellError(f"Cell has no data ({row}, {i})")

            if input_type in (InputType.Field, InputType.Color, InputType.List, InputType.Text, InputType.CheckBox):
                trace_data[sub_key] = cell
                # No trace type nor axis if the chart does not combine several trace types,
                # no unit if the chart does not display it
                if sub_key in ("trace_type", "trace_axis") and not self._has_trace_type():
                    trace_data[sub_key] = ""
                if sub_key == "trace_axis_reversed" and not self._has_trace_type():
                    trace_data[sub_key] = False
                if sub_key == "trace_unit" and self._current_graph_type() not in UNIT_GRAPH_TYPES:
                    trace_data[sub_key] = ""
            else:
                raise InputTypeError(f'InputType "{input_type}" not implemented')

        return trace_data

    def current_layer_changed(self):
        """When the layer is changed."""
        self.x_field.setLayer(self.layer.currentLayer())
        self.traces.setRowCount(0)

    def _current_graph_type(self) -> GraphType:
        """Get the graph type selected in the form.

        :return: The graph type
        """
        graph = self.type_graph.currentData()
        for item_enum in GraphType:
            if item_enum.value["data"] == graph:
                return item_enum
        raise UnknownError("Error with list")

    def _has_trace_type(self) -> bool:
        """Tell if each trace of the chart selected in the form can have its own type.

        :return: True if the chart type allows combining several trace types
        """
        return self._current_graph_type() in COMBINABLE_GRAPH_TYPES

    def _other_traces(self, row: int | None = None) -> list[dict]:
        """Get the traces of the table, except the one edited.

        :param row: The row of the edited trace, None for a new trace
        :return: The data of the other traces
        """
        return [self._trace_row_data(i) for i in range(self.traces.rowCount()) if i != row]

    def add_new_trace(self):
        """Add a new trace in the table after clicking the 'add' button."""
        dialog = TraceDatavizEditionDialog(
            self.parent,
            self.layer.currentLayer(),
            self._current_graph_type(),
            self.primary_keys_collection(),
            self.current_lwc_version(),
            self._other_traces(),
            self.x_field.currentField(),
        )
        result = dialog.exec()
        if result != QDialog.DialogCode.Accepted:
            return

        data = dialog.save_form()
        row = self.traces.rowCount()
        self.traces.setRowCount(row + 1)
        self._edit_trace_row(row, data)
        self.check_trace_action()

    def _edit_trace_row(self, row, data):
        """Internal function to edit a row."""
        for i, key in enumerate(self.config.layer_config["traces"]["items"]):
            cell = QTableWidgetItem()

            value = data.get(key)

            # A checkbox: a boolean, displayed as a check mark
            if self.config.layer_config[key]["type"] == InputType.CheckBox:
                checked = as_boolean(value) if value else False
                cell.setText("✓" if checked else "")
                cell.setData(Qt.ItemDataRole.UserRole, checked)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.traces.setItem(row, i, cell)
                continue

            if not value:
                cell.setText("")
                cell.setData(Qt.ItemDataRole.UserRole, "")
                self.traces.setItem(row, i, cell)
                continue

            input_type = self.config.layer_config[key]["type"]
            if input_type == InputType.Field:
                cell.setText(value)
                cell.setData(Qt.ItemDataRole.UserRole, value)
                cell.setData(Qt.ItemDataRole.ToolTipRole, value)

                # Get the icon for the field
                if self.layer:
                    index = self.layer.currentLayer().fields().indexFromName(value)
                    if index >= 0:
                        cell.setIcon(self.layer.currentLayer().fields().iconForField(index))

            elif input_type == InputType.Text:
                cell.setText(value)
                cell.setData(Qt.ItemDataRole.UserRole, value)
                cell.setData(Qt.ItemDataRole.ToolTipRole, value)

            elif input_type == InputType.Color:
                cell.setText(value)
                cell.setData(Qt.ItemDataRole.UserRole, value)
                cell.setData(Qt.ItemDataRole.ToolTipRole, value)
                if value:
                    cell.setData(Qt.ItemDataRole.DecorationRole, QColor(value))

            elif input_type == InputType.List:
                cell.setData(Qt.ItemDataRole.UserRole, value)
                cell.setData(Qt.ItemDataRole.ToolTipRole, value)

                # Display the label and the icon of the selected item of the list
                items = self.config.layer_config[key].get("items")
                if items:
                    for item_enum in items:
                        if item_enum.value["data"] == value:
                            text = item_enum.value["label"]
                            icon = item_enum.value.get("icon")
                            break
                    else:
                        msg = f'Error with value = "{value}" in list "{key}"'
                        LOGGER.critical(msg)
                        raise InputTypeError(msg)
                    cell.setText(text)
                    if icon:
                        cell.setIcon(QIcon(icon))
                else:
                    # Some settings are a list, but not using a Python enum yet
                    # Form filter by instance commit d1bca9c5c1f626893001e5824196dec5fe9a6c9a
                    # It's not possible for now to have the human display name
                    # and the icon
                    cell.setText(value)

            else:
                raise InputTypeError(f'InputType "{input_type}" not implemented')

            self.traces.setItem(row, i, cell)
        self.traces.clearSelection()

    def edit_selected_trace(self):
        """Edit the selected trace after clicking the 'edit' button."""
        selection = self.traces.selectedIndexes()
        if len(selection) <= 0:
            return

        self.edit_trace_row(selection[0].row())

    def edit_trace_row(self, row: int, column: int | None = None):
        """Edit a trace of the table in the trace dialog.

        :param row: The row of the trace in the table
        :param column: The column clicked, not used, given by the double click signal
        """
        data = self._trace_row_data(row)

        # The Y field of the edited trace can be kept: it is not a duplicate
        uniques = self.primary_keys_collection()
        uniques.remove(data["y_field"])

        dialog = TraceDatavizEditionDialog(
            self.parent,
            self.layer.currentLayer(),
            self._current_graph_type(),
            uniques,
            self.current_lwc_version(),
            self._other_traces(row),
            self.x_field.currentField(),
        )
        dialog.load_form(data)
        result = dialog.exec()
        if result != QDialog.DialogCode.Accepted:
            return

        # Replace the trace in the same row
        self._edit_trace_row(row, dialog.save_form())
        self.check_trace_action()

    def remove_selection(self):
        """Remove the selected row from the table."""
        selection = self.traces.selectedIndexes()
        if len(selection) <= 0:
            return

        row = selection[0].row()
        self.traces.clearSelection()
        self.traces.removeRow(row)
        self.check_trace_action()

    def check_trace_action(self):
        """According to the kind of graph, the button might be disabled."""
        graph = self.type_graph.currentData()
        for item_enum in GraphType:
            if item_enum.value["data"] == graph:
                graph = item_enum
                break
        else:
            raise UnknownError("Error with list")

        if self.traces.rowCount() > 0 and graph in [GraphType.Pie, GraphType.Histogram2D]:
            self.add_trace.setEnabled(False)
        else:
            self.add_trace.setEnabled(True)

        if graph == GraphType.HtmlTemplate:
            self.trace_combo.clear()
            for i in range(self.traces.rowCount()):
                item = self.traces.item(i, 0)
                self.trace_combo.addItem(item.icon(), item.text(), i + 1)

    def check_form_graph_type(self):
        """Enable or not features according to the type of graph."""
        graph = self.type_graph.currentData()
        for item_enum in GraphType:
            if item_enum.value["data"] == graph:
                graph = item_enum
                break
        else:
            raise UnknownError("Error with list")

        # Field X
        if graph in [
            GraphType.Scatter,
            GraphType.Bar,
            GraphType.Histogram,
            GraphType.Histogram2D,
            GraphType.Polar,
            GraphType.Pie,
            GraphType.Sunburst,
            GraphType.HtmlTemplate,
        ]:
            self.x_field.setAllowEmptyFieldName(False)
        elif graph in [GraphType.Box]:
            self.x_field.setAllowEmptyFieldName(True)
        else:
            raise UnknownError("Unknown graph type for X")

        # Bar chart
        is_bar_chart = graph == GraphType.Bar
        self.horizontal.setVisible(is_bar_chart)
        self.stacked.setVisible(is_bar_chart)

        # HTML template
        is_html_template = graph == GraphType.HtmlTemplate
        self.label_html_template.setVisible(is_html_template)
        self.html_template.setVisible(is_html_template)
        self.label_help_html_template.setVisible(is_html_template)
        self.add_trace_html.setVisible(is_html_template)
        self.trace_combo.setVisible(is_html_template)
        self.display_legend.setVisible(not is_html_template)

        # Trace type and axis, only for the charts combining several trace types,
        # and unit only for the charts displaying it
        items = self.config.layer_config["traces"]["items"]
        for key in ("trace_type", "trace_axis", "trace_axis_reversed"):
            self.traces.setColumnHidden(items.index(key), graph not in COMBINABLE_GRAPH_TYPES)
        self.traces.setColumnHidden(items.index("trace_unit"), graph not in UNIT_GRAPH_TYPES)

        # Add more trace button
        self.check_trace_action()

    def add_current_trace_html(self):
        """Add the current trace from the combobox in the HTML template."""
        self.html_template.insert_text(f"{{$y{self.trace_combo.currentData()}}}")

    def validate(self) -> str | None:
        upstream = super().validate()
        if upstream:
            return upstream

        layer = self.layer.currentLayer()
        not_in_wfs = self.is_layer_in_wfs(layer)
        if not_in_wfs:
            return not_in_wfs

        if self.traces.rowCount() == 0:
            return tr("At least one Y field is required.")

        graph = self.type_graph.currentData()
        for item_enum in GraphType:
            if item_enum.value["data"] == graph:
                graph = item_enum
                break
        if graph == GraphType.HtmlTemplate:
            html = self.html_template.html_content()
            if html == "":
                return tr("HTML template is mandatory.")

        layout = self.json_layout.text()
        if layout:
            import json

            try:
                data = json.loads(layout)
            except json.decoder.JSONDecodeError as e:
                return tr("JSON layout is not valid : {}").format(str(e))

            if not isinstance(data, dict):
                return tr("The JSON layout must be a dictionary.")

        return None
