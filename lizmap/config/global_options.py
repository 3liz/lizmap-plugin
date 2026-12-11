from typing import (
    TypedDict,
)

from lizmap.definitions.definitions import LwcVersions
from lizmap.toolbelt.i18n import tr
from lizmap.toolbelt.version import format_version_integer, version

from .models import ModelItem


class Metadata(TypedDict):
    lizmap_plugin_version: ModelItem
    lizmap_web_client_target_version: ModelItem


class GlobalOptionsDefinitions(TypedDict):
    metadata: Metadata
    mapScales: ModelItem
    minScale: ModelItem
    max_scale_points: ModelItem
    max_scale_lines_polygons: ModelItem
    use_native_zoom_levels: ModelItem
    hide_numeric_scale_value: ModelItem
    acl: ModelItem
    initialExtent: ModelItem
    googleKey: ModelItem
    googleHybrid: ModelItem
    googleSatellite: ModelItem
    googleTerrain: ModelItem
    googleStreets: ModelItem
    osmMapnik: ModelItem
    openTopoMap: ModelItem
    bingKey: ModelItem
    bingStreets: ModelItem
    bingSatellite: ModelItem
    bingHybrid: ModelItem
    ignKey: ModelItem
    ignSatellite: ModelItem
    ignTerrain: ModelItem
    ignCadastral: ModelItem
    hideGroupCheckbox: ModelItem
    activateFirstMapTheme: ModelItem
    popupLocation: ModelItem
    draw: ModelItem
    # Deprecated since LWC 3.7.0
    # There is a new "print" panel
    print: ModelItem
    measure: ModelItem
    externalSearch: ModelItem
    # Deprecated, it has been removed in LWC 3.8
    zoomHistory: ModelItem
    geolocation: ModelItem
    geolocationPrecision: ModelItem
    geolocationDirection: ModelItem
    pointTolerance: ModelItem
    lineTolerance: ModelItem
    polygonTolerance: ModelItem
    hideHeader: ModelItem
    hideMenu: ModelItem
    # Replaced by startupDock since LWC 3.11, still written for older versions
    hideLegend: ModelItem
    hideOverview: ModelItem
    hideNavbar: ModelItem
    hideProject: ModelItem
    automatic_permalink: ModelItem
    wms_single_request_for_all_layers: ModelItem
    exclude_basemaps_from_single_wms: ModelItem
    group_popup_by_layer: ModelItem
    short_link_permalink: ModelItem
    tmTimeFrameSize: ModelItem
    tmTimeFrameType: ModelItem
    tmAnimationFrameLength: ModelItem
    emptyBaselayer: ModelItem
    startupBaselayer: ModelItem
    limitDataToBbox: ModelItem
    datavizLocation: ModelItem
    datavizTemplate: ModelItem
    theme: ModelItem
    atlasShowAtStartup: ModelItem
    atlasAutoPlay: ModelItem
    panoramax: ModelItem
    panoramaxLocation: ModelItem
    panoramaxUrl: ModelItem
    fixed_scale_overview_map: ModelItem
    dxfExportEnabled: ModelItem
    allowedGroups: ModelItem
    startupDock: ModelItem
    startupMiniDock: ModelItem
    startupRightDock: ModelItem
    startupBottomDock: ModelItem


globalOptionDefinitions = {
    "metadata": {
        "lizmap_plugin_version": {
            "wType": "spinbox",
            "type": "integer",
            "default": version(),
        },
        "lizmap_web_client_target_version": {
            "wType": "spinbox",
            "type": "integer",
            "default": format_version_integer(f"{LwcVersions.latest().value}.0"),
        },
    },
    "mapScales": {
        "wType": "text",
        "type": "intlist",
        "default": [10000, 25000, 50000, 100000, 250000, 500000],
    },
    "minScale": {"wType": "text", "type": "integer", "default": 1},
    "maxScale": {"wType": "text", "type": "integer", "default": 1000000000},
    "max_scale_points": {"wType": "scale", "type": "float", "default": 5000.0},
    "max_scale_lines_polygons": {"wType": "scale", "type": "float", "default": 5000.0},
    "use_native_zoom_levels": {
        "wType": "checkbox",
        "type": "boolean",
        "default": True,
        "always_export": True,
        "use_proper_boolean": True,
    },
    "hide_numeric_scale_value": {
        "wType": "checkbox",
        "type": "boolean",
        "default": True,
        "always_export": True,
        "use_proper_boolean": True,
    },
    "acl": {"wType": "text", "type": "list", "default": []},
    "initialExtent": {"wType": "extent", "type": "floatlist", "default": []},
    "googleKey": {"wType": "text", "type": "string", "default": ""},
    "googleHybrid": {"wType": "checkbox", "type": "boolean", "default": False},
    "googleSatellite": {"wType": "checkbox", "type": "boolean", "default": False},
    "googleTerrain": {"wType": "checkbox", "type": "boolean", "default": False},
    "googleStreets": {"wType": "checkbox", "type": "boolean", "default": False},
    "osmMapnik": {"wType": "checkbox", "type": "boolean", "default": False},
    "openTopoMap": {
        "wType": "checkbox",
        "type": "boolean",
        "default": False,
        "use_proper_boolean": False,
    },
    "bingKey": {"wType": "text", "type": "string", "default": ""},
    "bingStreets": {"wType": "checkbox", "type": "boolean", "default": False},
    "bingSatellite": {"wType": "checkbox", "type": "boolean", "default": False},
    "bingHybrid": {"wType": "checkbox", "type": "boolean", "default": False},
    "ignKey": {"wType": "text", "type": "string", "default": ""},
    "ignStreets": {"wType": "checkbox", "type": "boolean", "default": False},
    "ignSatellite": {"wType": "checkbox", "type": "boolean", "default": False},
    "ignTerrain": {"wType": "checkbox", "type": "boolean", "default": False},
    "ignCadastral": {"wType": "checkbox", "type": "boolean", "default": False},
    "hideGroupCheckbox": {"wType": "checkbox", "type": "boolean", "default": False},
    "activateFirstMapTheme": {"wType": "checkbox", "type": "boolean", "default": False},
    "popupLocation": {
        "wType": "list",
        "type": "string",
        "default": "dock",
        "list": ["dock", "minidock", "map", "bottomdock", "right-dock"],
    },
    "draw": {"wType": "checkbox", "type": "boolean", "default": False},
    # Deprecated since LWC 3.7.0
    # There is a new "print" panel
    "print": {"wType": "checkbox", "type": "boolean", "default": False},
    "measure": {"wType": "checkbox", "type": "boolean", "default": False},
    "externalSearch": {
        "wType": "list",
        "type": "string",
        "default": "",
        "list": [
            (
                "",
                tr("Disabled"),
                tr("No external address provider."),
                ("icons", "disabled.svg"),
            ),
            (
                "nominatim",
                tr("Nominatim (OSM)"),
                tr("Nominatim is using OpenStreetMap data"),
                ("icons", "osm-32-32.png"),
            ),
            (
                "google",
                tr("Google"),
                tr("Google Geocoding API. A key is required."),
                ("icons", "google.png"),
            ),
            (
                "ign",
                tr("French IGN"),
                tr("The French IGN API."),
                ":images/flags/fr.svg",
            ),
        ],
    },
    # Deprecated, it has been removed in LWC 3.8
    "zoomHistory": {"wType": "checkbox", "type": "boolean", "default": False},
    "geolocation": {"wType": "checkbox", "type": "boolean", "default": False},
    "geolocationPrecision": {"wType": "checkbox", "type": "boolean", "default": True},
    "geolocationDirection": {"wType": "checkbox", "type": "boolean", "default": False},
    "pointTolerance": {"wType": "spinbox", "type": "integer", "default": 25},
    "lineTolerance": {"wType": "spinbox", "type": "integer", "default": 10},
    "polygonTolerance": {"wType": "spinbox", "type": "integer", "default": 5},
    "hideHeader": {"wType": "checkbox", "type": "boolean", "default": False},
    "hideMenu": {"wType": "checkbox", "type": "boolean", "default": False},
    # Replaced by startupDock since LWC 3.11, written according to the panel opened at startup in the left panel
    "hideLegend": {"wType": "checkbox", "type": "boolean", "default": False},
    "hideOverview": {"wType": "checkbox", "type": "boolean", "default": False},
    "hideNavbar": {"wType": "checkbox", "type": "boolean", "default": False},
    "hideProject": {"wType": "checkbox", "type": "boolean", "default": False},
    "automatic_permalink": {
        "wType": "checkbox",
        "type": "boolean",
        "default": False,
        "use_proper_boolean": True,
        "always_export": True,
    },
    "wms_single_request_for_all_layers": {
        "wType": "checkbox",
        "type": "boolean",
        "default": False,
        "use_proper_boolean": True,
    },
    "exclude_basemaps_from_single_wms": {
        "wType": "checkbox",
        "type": "boolean",
        "default": False,
        "use_proper_boolean": True,
        "tooltip": tr(
            "When single WMS is enabled, exclude basemaps from the single WMS request. "
            "This improves performance for Cloud-Optimized GeoTIFF (COG) basemaps by "
            "preserving their native format instead of converting to PNG."
        ),
    },
    "group_popup_by_layer": {
        "wType": "checkbox",
        "type": "boolean",
        "default": False,
        "use_proper_boolean": True,
        "tooltip": tr(
            "When enabled, results will be displayed grouped by layer, and can be viewed individually."
        ),
    },
    "short_link_permalink": {
        "wType": "checkbox",
        "type": "boolean",
        "default": False,
        "use_proper_boolean": True,
        "tooltip": tr(
            "Handle the permalink with an encoded short hash rather "
            "than a full hash containing all the information in plain text"
        ),
    },
    "tmTimeFrameSize": {"wType": "spinbox", "type": "integer", "default": 10},
    "tmTimeFrameType": {
        "wType": "list",
        "type": "string",
        "default": "seconds",
        "list": ["seconds", "minutes", "hours", "days", "weeks", "months", "years"],
    },
    "tmAnimationFrameLength": {"wType": "spinbox", "type": "integer", "default": 1000},
    "emptyBaselayer": {"wType": "checkbox", "type": "boolean", "default": False},
    "startupBaselayer": {"wType": "list", "type": "string", "default": "", "list": [""]},
    "limitDataToBbox": {"wType": "checkbox", "type": "boolean", "default": False},
    "datavizLocation": {
        "wType": "list",
        "type": "string",
        "default": "dock",
        "list": ["dock", "bottomdock", "right-dock"],
    },
    "datavizTemplate": {"wType": "wysiwyg", "type": "string", "default": ""},
    "theme": {
        # If the default value is changed, must be changed in the definitions python file as well
        "wType": "list",
        "type": "string",
        "default": "dark",
        "list": ["dark", "light"],
    },
    "atlasShowAtStartup": {"wType": "checkbox", "type": "boolean", "default": False},
    "atlasAutoPlay": {"wType": "checkbox", "type": "boolean", "default": False},
    "panoramax": {
        "wType": "checkbox",
        "type": "boolean",
        "default": False,
        "use_proper_boolean": True,
        "tooltip": tr("Enable the Panoramax street-level imagery viewer."),
    },
    "panoramaxLocation": {
        "wType": "list",
        "type": "string",
        "default": "dock",
        "list": ["dock", "bottom-dock", "mini-dock", "right-dock"],
    },
    "panoramaxUrl": {
        "wType": "text",
        "type": "string",
        "default": "",
        "tooltip": tr(
            "Panoramax API URL. Leave empty to use the default public "
            "instance (https://panoramax.openstreetmap.fr/api)."
        ),
    },
    "fixed_scale_overview_map": {
        "wType": "checkbox",
        "type": "boolean",
        "always_export": True,
        "default": True,
        "tooltip": tr(
            "If checked, the overview map will have a fixed scale covering "
            "the Lizmap initial extent. "
            "If not checked, the overview map will follow the scale of the "
            "main map with a smaller scale."
        )
        + " "
        + tr("New in Lizmap Web Client 3.5.3"),
        "use_proper_boolean": True,
    },
    "dxfExportEnabled": {
        "wType": "checkbox",
        "type": "boolean",
        "default": False,
        "tooltip": tr("Enable or disable the DXF export functionality globally."),
        "use_proper_boolean": True,
    },
    "allowedGroups": {
        "wType": "text",
        "type": "string",
        "default": "",
        "tooltip": tr(
            "Comma-separated list of Lizmap group IDs allowed to export DXF. If empty, all users can export."
        ),
        "always_export": True,
    },
    # Panels opened at startup, since LWC 3.11, managed by the StartupPanelsManager
    # Not set: default behaviour, empty string: the location stays closed, otherwise the panel ID
    "startupDock": {
        "wType": "list",
        "type": "string",
        "default": None,
        "_api": False,
    },
    "startupMiniDock": {
        "wType": "list",
        "type": "string",
        "default": None,
        "_api": False,
    },
    "startupRightDock": {
        "wType": "list",
        "type": "string",
        "default": None,
        "_api": False,
    },
    "startupBottomDock": {
        "wType": "list",
        "type": "string",
        "default": None,
        "_api": False,
    },
}
