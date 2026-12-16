"""Quick statistics on the fields of a vector layer, usable on heavy layers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from qgis.core import Qgis, QgsFeatureRequest

if TYPE_CHECKING:
    from qgis.core import QgsVectorLayer

# The default maximum number of features read by an estimate,
# so that its cost does not depend on the size of the layer
SAMPLE_SIZE = 10000


def as_number(value: Any) -> float | None:
    """Convert a value returned by QGIS to a number.

    :param value: The value, a number, a NULL value or any other value.
    :return: The number, or None if the value is not a number
    """
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _numeric_field_index(layer: QgsVectorLayer | None, field: str) -> int:
    """Get the index of a numeric field of a layer.

    :param layer: The vector layer.
    :param field: The field name.
    :return: The index of the field, -1 if there is no layer, or if the field is missing or not numeric
    """
    if not layer or not field:
        return -1
    fields = layer.fields()
    index = fields.indexFromName(field)
    if index < 0 or not fields.at(index).isNumeric():
        return -1
    return index


def distinct_count(layer: QgsVectorLayer | None, field: str, limit: int = -1) -> int:
    """Count the distinct values of a field.

    The data provider gets them, for example with SQL for a database layer.

    :param layer: The vector layer.
    :param field: The field name.
    :param limit: The maximum number of distinct values read, -1 for no limit.
    :return: The number of distinct values, at most the limit, 0 if there is no layer or if the field is missing
    """
    if not layer or not field:
        return 0
    index = layer.fields().indexFromName(field)
    if index < 0:
        return 0
    return len(layer.uniqueValues(index, limit))


def estimated_distinct_count(layer: QgsVectorLayer | None, field: str, sample_size: int | None = None) -> int:
    """Estimate the number of distinct values of a field.

    The distinct values are read up to the sample size, so that the cost does not depend on
    the size of the layer, for example with a timestamp field. Above it, the number of features
    is used: it is the maximum number of distinct values, right for a field with almost unique values.

    :param layer: The vector layer.
    :param field: The field name.
    :param sample_size: The maximum number of distinct values read, SAMPLE_SIZE by default.
    :return: The estimated number of distinct values, 0 if there is no layer or if the field is missing
    """
    limit = sample_size if sample_size else SAMPLE_SIZE
    # One more value than the limit tells if the limit is reached
    count = distinct_count(layer, field, limit + 1)
    if count <= limit or not layer:
        return count

    # The number of features is unknown for some data providers
    features = layer.featureCount()
    return features if features >= count else count


def largest_absolute_value(layer: QgsVectorLayer | None, field: str) -> float | None:
    """Get the largest absolute value of a numeric field.

    The minimum and the maximum values are given by the data provider,
    for example with SQL for a database layer.

    :param layer: The vector layer.
    :param field: The field name.
    :return: The largest absolute value, or None if the field is missing, not numeric or without value
    """
    index = _numeric_field_index(layer, field)
    if not layer or index < 0:
        return None
    numbers = [as_number(layer.minimumValue(index)), as_number(layer.maximumValue(index))]
    values = [abs(number) for number in numbers if number is not None]
    return max(values) if values else None


def estimated_mean(
    layer: QgsVectorLayer | None,
    field: str,
    absolute: bool = False,
    sample_size: int | None = None,
) -> float | None:
    """Estimate the mean value of a numeric field, from a sample of the features.

    Only the first features are read, without their geometry, so that the cost does not
    depend on the size of the layer. NULL values are ignored.

    :param layer: The vector layer.
    :param field: The field name.
    :param absolute: True to estimate the mean of the absolute values.
    :param sample_size: The maximum number of features read, SAMPLE_SIZE by default.
    :return: The estimated mean, or None if the field is missing, not numeric or without value
    """
    index = _numeric_field_index(layer, field)
    if not layer or index < 0:
        return None

    # Qgis.FeatureRequestFlag is only available since QGIS 3.36
    if hasattr(Qgis, "FeatureRequestFlag"):
        no_geometry = Qgis.FeatureRequestFlag.NoGeometry
    else:
        no_geometry = getattr(QgsFeatureRequest, "NoGeometry")
    request = QgsFeatureRequest()
    request.setFlags(no_geometry)
    request.setSubsetOfAttributes([index])
    request.setLimit(sample_size if sample_size else SAMPLE_SIZE)

    # Sum the values of the sample
    total = 0.0
    count = 0
    for feature in layer.getFeatures(request):
        number = as_number(feature.attribute(index))
        if number is None:
            continue
        total += abs(number) if absolute else number
        count += 1
    return total / count if count else None


def estimated_sum(
    layer: QgsVectorLayer | None,
    field: str,
    absolute: bool = False,
    sample_size: int | None = None,
) -> float | None:
    """Estimate the sum of a numeric field, from a sample of the features.

    It is the estimated mean value, multiplied by the number of features of the layer.

    :param layer: The vector layer.
    :param field: The field name.
    :param absolute: True to estimate the sum of the absolute values.
    :param sample_size: The maximum number of features read, SAMPLE_SIZE by default.
    :return: The estimated sum, or None if it can not be estimated
    """
    mean = estimated_mean(layer, field, absolute, sample_size)
    if mean is None:
        return None
    # The number of features is unknown for some data providers
    count = layer.featureCount() if layer else -1
    if count < 0:
        return None
    return mean * count
