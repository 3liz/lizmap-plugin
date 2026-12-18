"""Test the quick statistics on the fields of a vector layer."""

import pytest

from qgis.core import QgsFeature, QgsVectorLayer

from lizmap.toolbelt.statistics import (
    as_number,
    distinct_count,
    estimated_distinct_count,
    estimated_mean,
    estimated_sum,
    largest_absolute_value,
)

from .compat import TestCase


@pytest.fixture()
def weather_layer():
    """A memory layer with temperatures and precipitations of two months, and one NULL temperature."""
    layer = QgsVectorLayer(
        "None?field=month:string&field=temperature:double&field=precipitation:double",
        "weather",
        "memory",
    )
    assert layer.isValid()
    features = []
    for month, temperature, precipitation in (
        ("January", 5.0, 100.0),
        ("January", -11.0, 300.0),
        ("February", None, 200.0),
    ):
        feature = QgsFeature(layer.fields())
        feature.setAttributes([month, temperature, precipitation])
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    return layer


class TestStatistics(TestCase):
    def test_as_number(self):
        """Test the conversion of a value to a number."""
        self.assertEqual(2.5, as_number(2.5))
        self.assertEqual(3.0, as_number("3"))
        self.assertIsNone(as_number(None))
        self.assertIsNone(as_number("text"))
        self.assertIsNone(as_number(True))

    def test_distinct_count(self, weather_layer: QgsVectorLayer):
        """Test the count of the distinct values of a field."""
        self.assertEqual(2, distinct_count(weather_layer, "month"))
        self.assertEqual(3, distinct_count(weather_layer, "precipitation"))
        self.assertEqual(0, distinct_count(weather_layer, ""))
        self.assertEqual(0, distinct_count(weather_layer, "unknown"))
        self.assertEqual(0, distinct_count(None, "month"))

        # With a limit, the distinct values are read only up to it
        self.assertEqual(2, distinct_count(weather_layer, "precipitation", 2))

    def test_estimated_distinct_count(self, weather_layer: QgsVectorLayer):
        """Test the estimate of the number of distinct values: the number of features above the sample size."""
        self.assertEqual(2, estimated_distinct_count(weather_layer, "month"))
        self.assertEqual(2, estimated_distinct_count(weather_layer, "month", sample_size=2))

        # More distinct values than the sample size: the number of features
        self.assertEqual(3, estimated_distinct_count(weather_layer, "month", sample_size=1))
        self.assertEqual(3, estimated_distinct_count(weather_layer, "precipitation", sample_size=2))

        self.assertEqual(0, estimated_distinct_count(weather_layer, "unknown"))
        self.assertEqual(0, estimated_distinct_count(None, "month"))

    def test_largest_absolute_value(self, weather_layer: QgsVectorLayer):
        """Test the largest absolute value of a field, NULL values ignored."""
        self.assertEqual(11.0, largest_absolute_value(weather_layer, "temperature"))
        self.assertEqual(300.0, largest_absolute_value(weather_layer, "precipitation"))
        self.assertIsNone(largest_absolute_value(weather_layer, "month"))
        self.assertIsNone(largest_absolute_value(weather_layer, "unknown"))
        self.assertIsNone(largest_absolute_value(None, "temperature"))

    def test_estimated_mean(self, weather_layer: QgsVectorLayer):
        """Test the mean estimated from a sample, NULL values ignored."""
        self.assertEqual(-3.0, estimated_mean(weather_layer, "temperature"))
        self.assertEqual(8.0, estimated_mean(weather_layer, "temperature", absolute=True))
        self.assertEqual(200.0, estimated_mean(weather_layer, "precipitation"))

        # Only the first feature in the sample
        self.assertEqual(100.0, estimated_mean(weather_layer, "precipitation", sample_size=1))

        # Not estimated: text field, missing field, no layer
        self.assertIsNone(estimated_mean(weather_layer, "month"))
        self.assertIsNone(estimated_mean(weather_layer, "unknown"))
        self.assertIsNone(estimated_mean(None, "precipitation"))

    def test_estimated_sum(self, weather_layer: QgsVectorLayer):
        """Test the sum estimated from a sample: the mean value multiplied by the number of features."""
        self.assertEqual(600.0, estimated_sum(weather_layer, "precipitation"))
        self.assertEqual(300.0, estimated_sum(weather_layer, "precipitation", sample_size=1))
        # The mean of the two temperatures, multiplied by the three features
        self.assertEqual(24.0, estimated_sum(weather_layer, "temperature", absolute=True))
        self.assertIsNone(estimated_sum(weather_layer, "month"))
        self.assertIsNone(estimated_sum(None, "precipitation"))
