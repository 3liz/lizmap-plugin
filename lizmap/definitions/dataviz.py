"""Definitions for dataviz."""

from enum import Enum, unique
from typing import Any

from qgis.core import QgsVectorLayer

from lizmap.definitions.base import BaseDefinitions, InputType
from lizmap.definitions.definitions import LwcVersions
from lizmap.toolbelt.i18n import tr
from lizmap.toolbelt.resources import resources_path
from lizmap.toolbelt.strings import random_string


def generate_uuid(layer: QgsVectorLayer, plot_type: str) -> str:
    """Generate a UUID for the given layer."""
    return f"{layer.name()}_plot_{plot_type}_{random_string()}"


@unique
class Theme(Enum):
    Dark = {
        "data": "dark",
        "label": tr("Dark"),
    }
    Light = {
        "data": "light",
        "label": tr("Light"),
    }


@unique
class GraphType(Enum):
    Scatter = {
        "data": "scatter",
        "label": tr("Scatter"),
        "icon": resources_path("icons", "plots", "scatterplot.svg"),
    }
    Box = {
        "data": "box",
        "label": tr("Box"),
        "icon": resources_path("icons", "plots", "boxplot.svg"),
    }
    Bar = {
        "data": "bar",
        "label": tr("Bar"),
        "icon": resources_path("icons", "plots", "barplot.svg"),
    }
    Histogram = {
        "data": "histogram",
        "label": tr("Histogram"),
        "icon": resources_path("icons", "plots", "histogram.svg"),
    }
    Pie = {
        "data": "pie",
        "label": tr("Pie"),
        "icon": resources_path("icons", "plots", "pie.svg"),
    }
    Histogram2D = {
        "data": "histogram2d",
        "label": tr("Histogram 2D"),
        "icon": resources_path("icons", "plots", "2dhistogram.svg"),
    }
    Polar = {
        "data": "polar",
        "label": tr("Polar"),
        "icon": resources_path("icons", "plots", "polar.svg"),
    }
    Sunburst = {
        "data": "sunburst",
        "label": tr("Sunburst"),
        "icon": resources_path("icons", "plots", "sunburst.svg"),
    }
    HtmlTemplate = {
        "data": "html",
        "label": tr("HTML Template"),
        "icon": resources_path("icons", "plots", "html_template.png"),
    }


@unique
class TraceType(Enum):
    """The types of a trace which can be combined in the same chart.

    The bars and the scatter lines share the same cartesian axes. The empty value, the default one,
    means the type of the chart: the trace follows the chart if its type is changed later.
    """

    Chart = {
        "data": "",
        "label": tr("Same as the chart"),
        "tooltip": tr("The trace is drawn with the type of the chart"),
    }
    Bar = {
        "data": "bar",
        "label": tr("Bar"),
        "icon": resources_path("icons", "plots", "barplot.svg"),
    }
    Scatter = {
        "data": "scatter",
        "label": tr("Scatter"),
        "icon": resources_path("icons", "plots", "scatterplot.svg"),
    }


@unique
class TraceAxis(Enum):
    """The value axis of a trace."""

    Primary = {
        "data": "primary",
        "label": tr("Primary (left)"),
        "tooltip": tr("The axis on the left, or at the bottom for horizontal bars"),
    }
    Secondary = {
        "data": "secondary",
        "label": tr("Secondary (right)"),
        "tooltip": tr("The axis on the right, or at the top for horizontal bars"),
    }


# The chart types in which each trace can have its own type and its own value axis
COMBINABLE_GRAPH_TYPES = (GraphType.Bar, GraphType.Scatter)

# The chart types in which the unit of the values can be given, not the histograms
# which display a number of features
UNIT_GRAPH_TYPES = (GraphType.Bar, GraphType.Scatter, GraphType.Pie, GraphType.Polar, GraphType.Sunburst)


def trace_setting_available(definition: dict, graph: GraphType) -> bool:
    """Tell if a setting of a trace is available for a chart type.

    The chart types are given by the "graph_types" key of the definition of the setting.
    A setting without this key is available for all the chart types.

    :param definition: The definition of the trace setting.
    :param graph: The type of the chart.
    :return: True if the setting is available for this chart type
    """
    graph_types = definition.get("graph_types")
    return graph_types is None or graph in graph_types


def trace_setting_value(definition: dict, graph: GraphType, value: Any) -> Any:
    """Get the value of a trace setting to save, according to the chart type.

    A setting which is not available for the chart type is saved empty, or False for a checkbox,
    so that a value chosen for another chart type is not kept.

    :param definition: The definition of the trace setting.
    :param graph: The type of the chart.
    :param value: The value of the setting in the form.
    :return: The value to save
    """
    if trace_setting_available(definition, graph):
        return value
    return False if definition["type"] == InputType.CheckBox else ""


@unique
class AggregationType(Enum):
    Sum = {
        "data": "sum",
        "label": tr("Sum"),
    }
    Count = {
        "data": "count",
        "label": tr("Count"),
    }
    Avg = {
        "data": "avg",
        "label": tr("Average"),
    }
    Median = {
        "data": "median",
        "label": tr("Median"),
    }
    Stddev = {
        "data": "stddev",
        "label": tr("Standard deviation"),
    }
    Min = {
        "data": "min",
        "label": tr("Min"),
    }
    Max = {
        "data": "max",
        "label": tr("Max"),
    }
    First = {
        "data": "first",
        "label": tr("First"),
    }
    Last = {
        "data": "last",
        "label": tr("Last"),
    }
    No = {
        "data": "no",
        "label": tr("No"),
    }


def represent_traces(data: dict) -> str:
    """Generate HTMl string for the tooltip instead of JSON representation."""
    # Nice to have : color in a small square
    html = "<ul>"
    for trace in data:
        y_field = trace.get("y_field")
        if y_field:
            html += f"<li>{y_field}: "

            trace_name = trace.get("trace_name")
            if trace_name:
                html += f'"{trace_name}" '

            # The label of the trace type, only if it is not the type of the chart
            trace_type = trace.get("trace_type")
            if trace_type:
                label = next(
                    (item.value["label"] for item in TraceType if item.value["data"] == trace_type),
                    trace_type,
                )
                html += f"[{label}] "

            if trace.get("trace_axis") == TraceAxis.Secondary.value["data"]:
                html += f"({tr('secondary axis')}) "

            if trace.get("trace_axis_reversed"):
                html += f"({tr('reversed axis')}) "

            trace_unit = trace.get("trace_unit")
            if trace_unit:
                html += f"{trace_unit} "

            trace_aggregation = trace.get("trace_aggregation")
            if trace_aggregation:
                html += f"({trace_aggregation}) "

            color_field = trace.get("colorfield")
            if color_field:
                html += color_field

            color = trace.get("color")
            if color:
                html += color

            html += "</li>\n"

    html += "</ul>\n"
    return html


class DatavizDefinitions(BaseDefinitions):
    def __init__(self):
        super().__init__()
        self._layer_config["type"] = {
            "type": InputType.List,
            "header": tr("Type"),
            "items": GraphType,
            "default": GraphType.Scatter,
            "tooltip": tr("Type of chart to add"),
            "items_depend_on_lwc_version": True,
        }
        self._layer_config["title"] = {
            "type": InputType.Text,
            "header": tr("Title"),
            "default": "",
            "tooltip": tr("The title of the plot, when displayed in the dataviz dock"),
        }
        self._layer_config["title_popup"] = {
            "type": InputType.Text,
            "header": tr("Title in popup"),
            "default": "",
            "tooltip": tr("The title of the plot, when displayed in a popup"),
            "version": LwcVersions.Lizmap_3_7,
        }
        self._layer_config["description"] = {
            "type": InputType.HtmlWysiwyg,
            "header": tr("Description"),
            "default": "",
            "tooltip": tr("The description of the graph. HTML is supported."),
        }
        self._layer_config["layerId"] = {
            "type": InputType.Layer,
            "wfs_required": True,
            "header": tr("Layer"),
            "default": None,
            "tooltip": tr("The vector layer for the graph."),
        }
        self._layer_config["x_field"] = {
            "type": InputType.Field,
            "wfs_required": True,
            "header": tr("X field"),
            "default": "",
            "tooltip": tr("X field of your graph, it might be empty according to the kind of graph (box)."),
        }
        self._layer_config["aggregation"] = {
            "type": InputType.List,
            "header": tr("Aggregation"),
            "items": AggregationType,
            "default": AggregationType.Sum,
            "tooltip": tr(
                'For a few types of charts like "bar" or "pie", you can choose to aggregate the data in the '
                "graph."
            ),
        }
        self._layer_config["traces"] = {
            "type": InputType.Collection,
            "wfs_required": True,
            "header": tr("Traces"),
            "tooltip": tr("Textual representations of traces"),
            "items": [
                "y_field",
                "trace_name",
                "trace_type",
                "trace_aggregation",
                "trace_axis",
                "trace_axis_reversed",
                "trace_unit",
                "color",
                "colorfield",
                "z_field",
            ],
            "represent_value": represent_traces,
        }
        self._layer_config["y_field"] = {
            "plural": "y{}_field",
            "type": InputType.Field,
            "wfs_required": True,
            "header": tr("Y field"),
            "default": "",
            "tooltip": tr("The Y field of your graph."),
        }
        self._layer_config["trace_name"] = {
            "plural": "trace_name{}",
            "type": InputType.Text,
            "header": tr("Name"),
            "default": "",
            "tooltip": tr(
                "The name of the trace, displayed in the legend and when hovering the chart. "
                "Empty means the alias of the Y field, or its name."
            ),
            # The name by trace is available since LWC 3.11
            "version": LwcVersions.Lizmap_3_11,
        }
        self._layer_config["trace_type"] = {
            "plural": "trace_type{}",
            "type": InputType.List,
            "header": tr("Trace type"),
            "items": TraceType,
            "default": TraceType.Chart,
            # The chart types in which this setting is available
            "graph_types": COMBINABLE_GRAPH_TYPES,
            "tooltip": tr(
                'For a "bar" or a "scatter" chart, each trace can be drawn with its own type, '
                "for example a line above bars. Empty means the type of the chart."
            ),
            # The type by trace is available since LWC 3.11
            "version": LwcVersions.Lizmap_3_11,
        }
        self._layer_config["trace_aggregation"] = {
            "plural": "trace_aggregation{}",
            "type": InputType.List,
            "header": tr("Aggregation"),
            "items": AggregationType,
            "default": AggregationType.Sum,
            "tooltip": tr(
                'For a few types of charts like "bar" or "pie", you can choose to aggregate the data in the '
                "graph."
            ),
            # The aggregation by trace is available since LWC 3.11
            "version": LwcVersions.Lizmap_3_11,
        }
        self._layer_config["trace_axis"] = {
            "plural": "trace_axis{}",
            "type": InputType.List,
            "header": tr("Axis"),
            "items": TraceAxis,
            "default": TraceAxis.Primary,
            "graph_types": COMBINABLE_GRAPH_TYPES,
            "tooltip": tr(
                'For a "bar" or a "scatter" chart, the trace can be displayed on a secondary axis, '
                "for values having another unit or another order of magnitude than the other traces."
            ),
            # The secondary axis is available since LWC 3.11
            "version": LwcVersions.Lizmap_3_11,
        }
        self._layer_config["trace_axis_reversed"] = {
            "plural": "trace_axis_reversed{}",
            "type": InputType.CheckBox,
            "header": tr("Reversed axis"),
            "default": False,
            "graph_types": COMBINABLE_GRAPH_TYPES,
            "tooltip": tr(
                "Reverse the value axis of the trace, the values increasing downwards: for example "
                "bars hanging from the top of the chart for the rain, above a line for the temperature."
            ),
            # The reversed axis is available since LWC 3.11
            "version": LwcVersions.Lizmap_3_11,
        }
        self._layer_config["trace_unit"] = {
            "plural": "trace_unit{}",
            "type": InputType.Text,
            "header": tr("Unit"),
            "default": "",
            "graph_types": UNIT_GRAPH_TYPES,
            "tooltip": tr(
                'The unit of the values, for example "mm" or "°C", displayed when hovering the chart, '
                "in the legend and in the title of the axis if the chart has some."
            ),
            # The unit is available since LWC 3.11
            "version": LwcVersions.Lizmap_3_11,
        }
        self._layer_config["color"] = {
            "plural": "color{}",
            "type": InputType.Color,
            "header": tr("Color"),
            "default": "#086FA1",
            "tooltip": tr("The color for Y."),
        }
        self._layer_config["colorfield"] = {
            "plural": "colorfield{}",
            "type": InputType.Field,
            "wfs_required": True,
            "header": tr("Color field"),
            "default": None,
            "tooltip": tr(
                "You can choose or not a color field to customize the color of each category of your chart. "
                "Choose the field of your layer which contains the colors you want to use. The color can be written "
                'like "red" or "blue" but it can be an HTML color code like "#01DFD7" for example.'
            ),
        }
        self._layer_config["z_field"] = {
            "plural": "z_field_{}",
            "type": InputType.Field,
            "wfs_required": True,
            "header": tr("Z field"),
            "default": "",
            "tooltip": tr("The Z field of your graph."),
        }
        self._layer_config["html_template"] = {
            "type": InputType.HtmlWysiwyg,
            "header": tr("HTML template"),
            "default": "",
            "tooltip": tr("The HTML template."),
        }
        self._layer_config["layout"] = {
            "type": InputType.Json,
            "header": tr("Layout"),
            "default": "",
            "tooltip": tr(
                "You can add here a JSON configuration to override the default layout object created by Lizmap."
            ),
        }
        self._layer_config["popup_display_child_plot"] = {
            "type": InputType.CheckBox,
            "header": tr("Popup for children"),
            "default": False,
            "tooltip": tr(
                "If you check this checkbox, the graph will be shown in the pop-up of the parent layer, "
                "with data filtered according to a QGIS relation between the graph layer and the parent layer. "
                "For example show the repartition between men and women employment rate filtered by the town selected "
                "in the pop-up."
            ),
        }
        self._layer_config["trigger_filter"] = {
            "type": InputType.CheckBox,
            "header": tr("Filterable"),
            "default": True,
            "tooltip": tr(
                "By default, a plot is refreshed if the data is filtered. By unchecking this option, the plot "
                "will not be refreshed when the data is filtered in the layer."
            ),
            "use_json": True,
        }
        self._layer_config["stacked"] = {
            "type": InputType.CheckBox,
            "header": tr("If the chart is stacked"),
            "default": False,
            "tooltip": tr("If the bar chart is stacked."),
        }
        self._layer_config["horizontal"] = {
            "type": InputType.CheckBox,
            "header": tr("If the chart is horizontal"),
            "default": False,
            "tooltip": tr("If the bar chart is horizontal."),
        }
        self._layer_config["only_show_child"] = {
            "type": InputType.CheckBox,
            "header": tr("Only show child"),
            "default": False,
            "tooltip": tr(
                "The main graph will not be shown in the main container and only the filtered graph of the relation of "
                "the layer will be displayed in the popup when you select the element."
            ),
        }
        self._layer_config["display_legend"] = {
            "type": InputType.CheckBox,
            "header": tr("Display legend"),
            "default": True,
            "tooltip": tr("If the legend must be displayed with the graph."),
        }
        self._layer_config["display_when_layer_visible"] = {
            "type": InputType.CheckBox,
            "header": tr("Display chart only when the layer is visible"),
            "default": False,
            "tooltip": tr(
                "If checked, the chart will be shown only if the source layer is visible in the map (checked "
                "in the legend panel)"
            ),
        }
        self._layer_config["uuid"] = {
            "type": InputType.Text,
            "header": tr("UUID"),
            "tooltip": tr("The UUID of the plot. It's a unique string auto-generated."),
            "default": generate_uuid,
            "read_only": True,
            "visible": True,
            "update_on_saving": False,
        }

        self._general_config["datavizLocation"] = {
            "type": InputType.List,
            # 'default': False,
            "tooltip": tr("Position of the Dataviz panel in the web interface."),
        }

        self._general_config["datavizTemplate"] = {
            "type": InputType.HtmlWysiwyg,
            "tooltip": tr(
                "You can write our own HTML layout. Follow the documentation online to have an example."
            ),
        }

        self._general_config["theme"] = {
            "type": InputType.List,
            "items": Theme,
            # If the default value is changed, must be changed in the commands python file as well
            "default": Theme.Dark,
            "tooltip": tr("The theme for the dataviz panel."),
        }

    @staticmethod
    def primary_keys() -> tuple:
        return ()

    def key(self) -> str:
        return "datavizLayers"

    def help_path(self) -> str:
        return "publish/lizmap_plugin/dataviz.html"
