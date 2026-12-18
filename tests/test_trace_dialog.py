from collections import OrderedDict
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from qgis.core import QgsFeature, QgsProject, QgsVectorLayer

from lizmap.definitions.dataviz import GraphType, represent_traces
from lizmap.definitions.definitions import LwcVersions
from lizmap.forms.trace_dataviz_edition import TraceDatavizEditionDialog, values_magnitude
from lizmap.qt_style_sheets import NEW_FEATURE_CSS

from .compat import TestCase


@pytest.fixture()
def layer(data: Path):
    layer = QgsVectorLayer(str(data.joinpath("lines.geojson")), "lines", "ogr")
    assert layer.isValid()
    QgsProject.instance().addMapLayer(layer)

    yield layer
    QgsProject.instance().removeMapLayer(layer)


@pytest.fixture()
def weather_layer():
    """A memory layer with temperatures and precipitations of two months."""
    layer = QgsVectorLayer(
        "None?field=month:string&field=temperature:double&field=precipitation:double",
        "weather",
        "memory",
    )
    assert layer.isValid()
    features = []
    for month, temperature, precipitation in (
        ("January", 5.0, 100.0),
        ("January", 7.0, 300.0),
        ("February", -9.0, 200.0),
    ):
        feature = QgsFeature(layer.fields())
        feature.setAttributes([month, temperature, precipitation])
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    QgsProject.instance().addMapLayer(layer)

    yield layer
    QgsProject.instance().removeMapLayer(layer)


class TestTraceDialog(TestCase):
    def test_z_field(self, layer: QgsVectorLayer):
        """Test Z field is visible or not."""
        # Must be visible
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Sunburst, [])
        self.assertEqual(GraphType.Sunburst, dialog._graph)
        # self.assertTrue(dialog.label_z_field.isVisible())
        # self.assertTrue(dialog.z_field.isVisible())
        self.assertFalse(dialog.z_field.allowEmptyFieldName())

        # Not visible
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Histogram, [])
        self.assertFalse(dialog.label_z_field.isVisible())
        self.assertFalse(dialog.z_field.isVisible())
        self.assertTrue(dialog.z_field.allowEmptyFieldName())

    def test_unique(self, layer: QgsVectorLayer):
        """Test Y is unique when we add a new row."""
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Histogram, [])
        self.assertFalse(dialog.error.isVisible())
        self.assertEqual("id", dialog.y_field.currentField())
        self.assertIsNone(dialog.validate())

        # Same but with a unique value not existing
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Histogram, ["hello"])
        self.assertFalse(dialog.error.isVisible())
        self.assertEqual("id", dialog.y_field.currentField())
        self.assertIsNone(dialog.validate())

        # Same but with a unique value
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Histogram, ["id"])
        self.assertFalse(dialog.error.isVisible())
        self.assertEqual("id", dialog.y_field.currentField())
        self.assertEqual("This Y field is already existing.", dialog.validate())

    def test_trace_dialog(self, layer: QgsVectorLayer):
        """Test trace dialog."""
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Histogram, [])
        self.assertFalse(dialog.error.isVisible())

        # By default, no color field: the default color is used
        self.assertEqual("id", dialog.y_field.currentField())
        self.assertEqual("#086fa1", dialog.color.color().name())
        self.assertEqual("", dialog.color_field.currentField())
        self.assertTrue(dialog.color.isEnabled())

        # The aggregation list is filled, with the default aggregation selected
        assert dialog.trace_aggregation.count() > 0
        self.assertEqual("sum", dialog.trace_aggregation.currentData())

        self.assertTrue(dialog.color_field.allowEmptyFieldName())

        dialog.color_field.setCurrentIndex(1)
        self.assertNotEqual("", dialog.color_field.currentField())
        self.assertFalse(dialog.color.isEnabled())

        dialog.color_field.setCurrentIndex(0)
        self.assertEqual("", dialog.color_field.currentField())
        self.assertTrue(dialog.color.isEnabled())

        dialog.y_field.setCurrentIndex(0)
        self.assertIsNone(dialog.validate())

        data = dialog.save_form()
        expected = OrderedDict()
        expected["y_field"] = "id"
        expected["trace_name"] = ""
        expected["trace_type"] = ""
        expected["trace_aggregation"] = "sum"
        expected["trace_axis"] = ""
        expected["trace_axis_reversed"] = False
        expected["trace_unit"] = ""
        expected["color"] = "#086fa1"
        expected["colorfield"] = ""
        expected["z_field"] = ""
        self.assertEqual(expected, data)

        # Load a trace with another aggregation
        data = OrderedDict()
        data["y_field"] = "name"
        data["trace_name"] = ""
        data["trace_type"] = ""
        data["trace_aggregation"] = "count"
        data["trace_axis"] = ""
        data["trace_axis_reversed"] = False
        data["trace_unit"] = ""
        data["color"] = "#aabbcc"
        data["colorfield"] = ""
        data["z_field"] = ""
        dialog.load_form(data)
        self.assertEqual(data, dialog.save_form())

        # An empty aggregation, from a legacy project, means no aggregation
        data["trace_aggregation"] = ""
        dialog.load_form(data)
        self.assertEqual("no", dialog.trace_aggregation.currentData())

    def test_trace_type(self, layer: QgsVectorLayer):
        """Test the trace type, available only for the charts combining several trace types."""
        # Not available for a histogram: no type is saved
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Histogram, [])
        self.assertFalse(dialog.has_trace_type())
        self.assertFalse(dialog.trace_type.isVisible())
        self.assertEqual("", dialog.save_form()["trace_type"])

        # For a bar chart, "Same as the chart" is selected by default: no type is saved, so that
        # the trace follows the chart if its type is changed later
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Bar, [])
        self.assertTrue(dialog.has_trace_type())
        self.assertEqual(0, dialog.trace_type.currentIndex())
        self.assertEqual("", dialog.trace_type.currentData())
        self.assertEqual("", dialog.save_form()["trace_type"])
        self.assertEqual("primary", dialog.save_form()["trace_axis"])

        # A scatter trace in the bar chart
        data = OrderedDict()
        data["y_field"] = "name"
        data["trace_name"] = "Average"
        data["trace_type"] = "scatter"
        data["trace_aggregation"] = "avg"
        data["trace_axis"] = "secondary"
        data["trace_axis_reversed"] = True
        data["trace_unit"] = "°C"
        data["color"] = "#aabbcc"
        data["colorfield"] = ""
        data["z_field"] = ""
        dialog.load_form(data)
        self.assertEqual(data, dialog.save_form())

        # An empty type, from a project without trace type, is the chart type,
        # an empty axis is the primary axis
        data["trace_type"] = ""
        data["trace_axis"] = ""
        dialog.load_form(data)
        self.assertEqual("", dialog.trace_type.currentData())
        self.assertEqual("primary", dialog.trace_axis.currentData())

        # A missing type also
        dialog.trace_type.setCurrentIndex(dialog.trace_type.findData("scatter"))
        dialog.load_form(OrderedDict(y_field="name"))
        self.assertEqual("", dialog.trace_type.currentData())

    def test_axis_and_unit(self, layer: QgsVectorLayer):
        """Test the axis and the unit, available only for some chart types."""
        # A pie chart: a unit, but no axis
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Pie, [])
        self.assertTrue(dialog.has_unit())
        dialog.trace_unit.setText(" mm ")
        dialog.trace_axis.setCurrentIndex(dialog.trace_axis.findData("secondary"))
        data = dialog.save_form()
        self.assertEqual("mm", data["trace_unit"])
        self.assertEqual("", data["trace_axis"])

        # No reversed axis in a pie chart
        dialog.trace_axis_reversed.setChecked(True)
        self.assertFalse(dialog.save_form()["trace_axis_reversed"])

        # A reversed axis in a bar chart, read as a boolean from the configuration
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Bar, [])
        dialog.load_form(OrderedDict(y_field="name", trace_axis_reversed="True"))
        self.assertTrue(dialog.trace_axis_reversed.isChecked())
        self.assertTrue(dialog.save_form()["trace_axis_reversed"])

        # A polar or a sunburst chart: a unit
        for graph in (GraphType.Polar, GraphType.Sunburst):
            dialog = TraceDatavizEditionDialog(None, layer, graph, [])
            self.assertTrue(dialog.has_unit())
            self.assertFalse(dialog.has_trace_type())

        # Histograms display numbers of features: neither unit nor axis
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Histogram2D, [])
        self.assertFalse(dialog.has_unit())
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Histogram, [])
        self.assertFalse(dialog.has_unit())
        dialog.trace_unit.setText("mm")
        self.assertEqual("", dialog.save_form()["trace_unit"])

    def test_values_magnitude(self, weather_layer: QgsVectorLayer):
        """Test the estimation of the order of magnitude of the values of a trace."""
        # The largest absolute value
        self.assertEqual(9.0, values_magnitude(weather_layer, "temperature", "avg", "month"))
        self.assertEqual(300.0, values_magnitude(weather_layer, "precipitation", "no", "month"))

        # The sum and the count by month: two months
        self.assertEqual(300.0, values_magnitude(weather_layer, "precipitation", "sum", "month"))
        self.assertEqual(1.5, values_magnitude(weather_layer, "month", "count", "month"))

        # Not estimated: text field, missing field, sum without X field
        self.assertIsNone(values_magnitude(weather_layer, "month", "max", "month"))
        self.assertIsNone(values_magnitude(weather_layer, "unknown", "max", "month"))
        self.assertIsNone(values_magnitude(weather_layer, "precipitation", "sum", ""))
        self.assertIsNone(values_magnitude(None, "precipitation", "max", "month"))

    def test_values_magnitude_unknown_count(self):
        """Test the estimation of a count is not done if the data provider does not know the number of features."""
        layer = MagicMock()
        layer.fields().indexFromName.return_value = 0
        layer.featureCount.return_value = -1
        self.assertIsNone(values_magnitude(layer, "precipitation", "count", "month", 2))

    def test_values_magnitude_groups(self, weather_layer: QgsVectorLayer):
        """Test the estimation with the number of X values already known: not counted again."""
        self.assertEqual(600.0, values_magnitude(weather_layer, "precipitation", "sum", "month", 1))
        self.assertIsNone(values_magnitude(weather_layer, "precipitation", "sum", "month", 0))

    def test_axis_suggestion(self, weather_layer: QgsVectorLayer):
        """Test the suggestion of the secondary axis, for another order of magnitude."""
        temperature = {"y_field": "temperature", "trace_aggregation": "avg", "trace_axis": "primary"}

        # The precipitations with the temperatures on the primary axis: suggested
        dialog = TraceDatavizEditionDialog(
            None, weather_layer, GraphType.Bar, [], other_traces=[temperature], x_field="month"
        )
        dialog.y_field.setField("precipitation")
        dialog.trace_aggregation.setCurrentIndex(dialog.trace_aggregation.findData("sum"))
        self.assertTrue(dialog.axis_suggested())

        # Not suggested on the secondary axis
        dialog.trace_axis.setCurrentIndex(dialog.trace_axis.findData("secondary"))
        self.assertFalse(dialog.axis_suggested())

        # Not suggested for values of the same order of magnitude
        dialog.trace_axis.setCurrentIndex(dialog.trace_axis.findData("primary"))
        dialog.y_field.setField("temperature")
        dialog.trace_aggregation.setCurrentIndex(dialog.trace_aggregation.findData("max"))
        self.assertFalse(dialog.axis_suggested())

        # Not suggested if the other trace is on the secondary axis
        temperature["trace_axis"] = "secondary"
        dialog = TraceDatavizEditionDialog(
            None, weather_layer, GraphType.Bar, [], other_traces=[temperature], x_field="month"
        )
        dialog.y_field.setField("precipitation")
        self.assertFalse(dialog.axis_suggested())

        # Not suggested in a chart without secondary axis
        temperature["trace_axis"] = ""
        dialog = TraceDatavizEditionDialog(
            None, weather_layer, GraphType.Pie, [], other_traces=[temperature], x_field="month"
        )
        dialog.y_field.setField("precipitation")
        self.assertFalse(dialog.axis_suggested())

    def test_axis_suggestion_not_on_load(self, weather_layer: QgsVectorLayer):
        """Test the layer is read neither in the constructor nor while loading a trace, but when the dialog is shown."""
        temperature = {"y_field": "temperature", "trace_aggregation": "avg", "trace_axis": "primary"}
        dialog = TraceDatavizEditionDialog(
            None, weather_layer, GraphType.Bar, [], other_traces=[temperature], x_field="month"
        )
        self.assertDictEqual({}, dialog._magnitudes)

        dialog.load_form(OrderedDict(y_field="precipitation", trace_aggregation="sum", trace_axis="primary"))
        self.assertDictEqual({}, dialog._magnitudes)
        self.assertFalse(dialog.axis_suggestion.isVisibleTo(dialog))

        # Checked once when the dialog is shown
        dialog.show()
        try:
            self.assertEqual(2, len(dialog._magnitudes))
            self.assertTrue(dialog.axis_suggestion.isVisible())
        finally:
            dialog.close()

    def test_represent_traces(self):
        """Test the tooltip of the traces shows the label of the trace type, only if it is not the chart type."""
        html = represent_traces(
            [
                {"y_field": "precipitation", "trace_type": "bar"},
                {"y_field": "temperature", "trace_type": ""},
                {"y_field": "wind", "trace_type": "unknown"},
            ]
        )
        self.assertIn("<li>precipitation: [Bar] </li>", html)
        self.assertIn("<li>temperature: </li>", html)
        self.assertIn("<li>wind: [unknown] </li>", html)

    def test_trace_name(self, layer: QgsVectorLayer):
        """Test the name of the trace: empty by default, trimmed when saved."""
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Bar, [])
        self.assertEqual("", dialog.save_form()["trace_name"])

        dialog.trace_name.setText("  Temperature  ")
        self.assertEqual("Temperature", dialog.save_form()["trace_name"])

        # A trace without name, from a project without trace name
        dialog.load_form(OrderedDict(y_field="name"))
        self.assertEqual("", dialog.trace_name.text())

    def test_new_features_lwc_3_11(self, layer: QgsVectorLayer):
        """Test the aggregation, type, name, axis and unit labels are highlighted for a LWC version older than 3.11."""
        # Not available in LWC 3.10
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Bar, [], LwcVersions.Lizmap_3_10)
        assert dialog.label_trace_aggregation.styleSheet() == NEW_FEATURE_CSS
        assert dialog.label_trace_type.styleSheet() == NEW_FEATURE_CSS
        assert dialog.label_trace_name.styleSheet() == NEW_FEATURE_CSS
        assert dialog.label_trace_axis.styleSheet() == NEW_FEATURE_CSS
        assert dialog.label_trace_unit.styleSheet() == NEW_FEATURE_CSS
        assert dialog.trace_axis_reversed.styleSheet() == NEW_FEATURE_CSS
        # The other settings are available
        assert dialog.label_y_field.styleSheet() == ""

        # Available in LWC 3.11
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Bar, [], LwcVersions.Lizmap_3_11)
        assert dialog.label_trace_aggregation.styleSheet() == ""

        # Without version, the latest one is used
        dialog = TraceDatavizEditionDialog(None, layer, GraphType.Bar, [])
        assert dialog.label_trace_aggregation.styleSheet() == ""
