"""Test Lizmap dialog form edition."""

from pathlib import Path

import pytest

from qgis.core import QgsProject, QgsVectorLayer

from lizmap.definitions.definitions import LwcVersions
from lizmap.forms.atlas_edition import AtlasEditionDialog
from lizmap.forms.attribute_table_edition import AttributeTableEditionDialog
from lizmap.forms.dataviz_edition import DatavizEditionDialog
from lizmap.forms.edition_edition import EditionLayerDialog
from lizmap.forms.filter_by_form_edition import FilterByFormEditionDialog
from lizmap.forms.filter_by_login import FilterByLoginEditionDialog
from lizmap.forms.filter_by_polygon import FilterByPolygonEditionDialog
from lizmap.forms.layout_edition import LayoutEditionDialog
from lizmap.forms.locate_layer_edition import LocateLayerEditionDialog
from lizmap.forms.time_manager_edition import TimeManagerEditionDialog
from lizmap.forms.tooltip_edition import ToolTipEditionDialog
from lizmap.qt_style_sheets import NEW_FEATURE_CSS

from .compat import TestCase


@pytest.fixture(scope="class", autouse=True)
def layer(data: Path) -> None:
    QgsProject.instance().clear()
    layer = QgsVectorLayer(str(data.joinpath("lines.geojson")), "lines", "ogr")
    QgsProject.instance().addMapLayer(layer)
    assert layer.isValid()
    return layer


class TestEditionDialog(TestCase):
    def test_batch_loading_dialogs(self):
        """Open all dialogs to check that definitions are correct."""
        # It would be better to have a proper test for each dialog, checking form validation.
        dialogs = [
            AtlasEditionDialog,
            AttributeTableEditionDialog,
            DatavizEditionDialog,
            EditionLayerDialog,
            FilterByFormEditionDialog,
            FilterByLoginEditionDialog,
            FilterByPolygonEditionDialog,
            LayoutEditionDialog,
            LocateLayerEditionDialog,
            TimeManagerEditionDialog,
            ToolTipEditionDialog,
        ]
        for dialog in dialogs:
            d = dialog()
            assert not d.error.isVisible()

    def test_attribute_table_dialog(self, layer: QgsVectorLayer):
        """Test attribute table dialog."""
        dialog = AttributeTableEditionDialog()
        self.assertFalse(dialog.error.isVisible())

        self.assertEqual(dialog.layer.count(), 1)
        self.assertEqual(dialog.layer.currentIndex(), 0)
        self.assertEqual(dialog.layer.currentLayer().id(), layer.id())
        self.assertEqual(dialog.primary_key.currentField(), "id")

        self.assertEqual(dialog.export_formats.count(), 11)

        self.assertEqual(
            'The layers you have chosen for this tool must be checked in the "WFS Capabilities"\n option of the QGIS '
            'Server tab in the "Project Properties" dialog.',
            dialog.validate(),
        )
        data = dialog.save_form()
        self.assertEqual(len(data), len(dialog.config.layer_config.keys()))

        for key, value in data.items():
            if key == "layerId":
                self.assertEqual(value, layer.id())
            elif key == "primaryKey":
                self.assertEqual(value, "id")
            elif key in ["hiddenFields", "export_allowed_groups"]:
                self.assertEqual(value, "")
            elif key in ["export_enabled"]:
                self.assertTrue(value)
            elif key in ["export_formats"]:
                self.assertTrue(len(data.get("export_formats")) == 0)
            elif key in ["pivot", "hideAsChild", "hideLayer", "custom_config", "limitDataToBbox"]:
                self.assertFalse(value)

        self.assertTrue(len(dialog.export_formats.checkedItemsData()) == 0)
        dialog.export_formats.setCheckedItems(["GeoJSON", "GML"])
        self.assertTrue(len(dialog.export_formats.checkedItemsData()) == 2)

        data = dialog.save_form()
        self.assertTrue(data.get("export_formats") is not None)
        self.assertTrue(len(data.get("export_formats")) == 2)
        self.assertEqual(data.get("export_formats"), ['geojson', 'gml'])

    def test_load_save_collection_dataviz(self):
        """Test we can load and save the collection of traces, with their name, type and aggregation."""
        dialog = DatavizEditionDialog()
        assert not dialog.error.isVisible()
        assert dialog.x_field.currentField() == "id"

        # Each trace has its own name, type and aggregation, an empty type is the chart type
        data = [
            {
                "color": "#db06b1",
                "colorfield": "",
                "trace_name": "Distance",
                "trace_type": "bar",
                "trace_aggregation": "sum",
                "trace_axis": "secondary",
                "trace_axis_reversed": True,
                "trace_unit": "km",
                "y_field": "distance",
                "z_field": "",
            },
            {
                "color": "",
                "colorfield": "id",
                "trace_name": "",
                "trace_type": "",
                "trace_aggregation": "count",
                "trace_axis": "primary",
                "trace_axis_reversed": False,
                "trace_unit": "",
                "y_field": "cat_name",
                "z_field": "",
            },
        ]
        assert dialog.traces.rowCount() == 0
        dialog.load_collection(data)
        assert dialog.traces.rowCount() == 2

        result = dialog.save_collection()
        self.assertCountEqual(result, data)

        # Each trace can be read from its row, to be edited
        self.assertDictEqual(data[1], dialog._trace_row_data(1))

        # The empty trace type is displayed with its label
        column = dialog.config.layer_config["traces"]["items"].index("trace_type")
        self.assertEqual("Same as the chart", dialog.traces.item(1, column).text())

        # An unknown value, from a newer version, is kept and does not prevent loading the configuration
        unknown = dict(data[0], trace_type="line")
        dialog.load_collection([unknown])
        self.assertEqual("line", dialog.traces.item(2, column).text())
        self.assertEqual("line", dialog._trace_row_data(2)["trace_type"])
        dialog.traces.removeRow(2)

        # The trace type column is visible for a scatter chart
        column = dialog.config.layer_config["traces"]["items"].index("trace_type")
        assert not dialog.traces.isColumnHidden(column)

        # The trace data, without the edited trace, to suggest the axis
        self.assertListEqual([data[1]], dialog._other_traces(0))

        # A pie chart does not combine trace types: the columns are hidden, and the type and
        # axis are not saved. The unit is kept.
        dialog.type_graph.setCurrentIndex(dialog.type_graph.findData("pie"))
        assert dialog.traces.isColumnHidden(column)
        items = dialog.config.layer_config["traces"]["items"]
        assert dialog.traces.isColumnHidden(items.index("trace_axis"))
        assert not dialog.traces.isColumnHidden(items.index("trace_unit"))
        trace = dialog._trace_row_data(0)
        self.assertEqual("", trace["trace_type"])
        self.assertEqual("", trace["trace_axis"])
        self.assertFalse(trace["trace_axis_reversed"])
        assert dialog.traces.isColumnHidden(items.index("trace_axis_reversed"))
        self.assertEqual("km", trace["trace_unit"])

        # A histogram does not display the unit
        dialog.type_graph.setCurrentIndex(dialog.type_graph.findData("histogram"))
        assert dialog.traces.isColumnHidden(items.index("trace_unit"))
        self.assertEqual("", dialog._trace_row_data(0)["trace_unit"])

    def test_dataviz_new_features_lwc_3_11(self):
        """Test the button to edit a trace is highlighted for a LWC version older than 3.11."""
        # Not available in LWC 3.10
        dialog = DatavizEditionDialog(lwc_version=LwcVersions.Lizmap_3_10)
        assert dialog.edit_trace.styleSheet() == NEW_FEATURE_CSS

        # Available in LWC 3.11
        dialog = DatavizEditionDialog(lwc_version=LwcVersions.Lizmap_3_11)
        assert dialog.edit_trace.styleSheet() == ""

    def test_atlas_dialog(self, layer: QgsVectorLayer):
        """Test atlas dialog."""
        dialog = AtlasEditionDialog()
        self.assertFalse(dialog.error.isVisible())

        self.assertEqual(dialog.primary_key.currentField(), "id")

        self.assertEqual(
            'The layers you have chosen for this tool must be checked in the "WFS Capabilities"\n option of the QGIS '
            'Server tab in the "Project Properties" dialog.',
            dialog.validate(),
        )
        data = dialog.save_form()
        self.assertEqual(len(data), len(dialog.config.layer_config.keys()))

        for key, value in data.items():
            if key == "layer":
                self.assertEqual(value, layer.id())
            elif key in ["primaryKey", "featureLabel", "sortField"]:
                pass
                # self.assertEqual(value, first_field)
            elif key in ["atlasDisplayLayerDescription"]:
                self.assertTrue(value)
            elif key in ["highlightGeometry", "displayPopup", "triggerFilter"]:
                self.assertFalse(value)
            elif key == "duration":
                self.assertEqual(value, 5)

        del dialog
        dialog = AtlasEditionDialog()
        self.assertEqual(
            dialog.validate(),
            'The layers you have chosen for this tool must be checked in the "WFS Capabilities"\n option of the '
            'QGIS Server tab in the "Project Properties" dialog.',
        )

        dialog.load_form(data)

        self.assertEqual(
            'The layers you have chosen for this tool must be checked in the "WFS Capabilities"\n option of the QGIS '
            'Server tab in the "Project Properties" dialog.',
            dialog.validate(),
        )

    def test_time_manager_dialog(self):
        """Test time manager dialog."""
        dialog = TimeManagerEditionDialog(version=LwcVersions.latest())
        self.assertFalse(dialog.error.isVisible())

        self.assertEqual("", dialog.edit_min_value.text())
        self.assertEqual("", dialog.edit_max_value.text())

        dialog.start_field.setCurrentIndex(1)  # Field "name"
        self.assertEqual(dialog.compute_value_min_max(True), "1 Name")
        self.assertEqual(dialog.compute_value_min_max(False), "2 Name")

        dialog.end_field.setCurrentIndex(1)  # Field "id"
        self.assertEqual(dialog.compute_value_min_max(True), "1 Name")
        self.assertEqual(dialog.compute_value_min_max(False), "2")
