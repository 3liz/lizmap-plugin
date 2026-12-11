"""Definitions of the panels which can be opened at startup in Lizmap Web Client."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import TYPE_CHECKING

from lizmap.toolbelt.i18n import tr

if TYPE_CHECKING:
    from collections.abc import Mapping

__copyright__ = "Copyright 2026, 3Liz"
__license__ = "GPL version 3"
__email__ = "info@3liz.org"


class PanelLocation(Enum):
    """Locations of the panels in the Lizmap Web Client interface.

    The value is the location used by Lizmap Web Client.
    """

    Dock = "dock"
    MiniDock = "minidock"
    RightDock = "right-dock"
    BottomDock = "bottomdock"


# The option giving the panel opened at startup, for each location, since Lizmap Web Client 3.11
STARTUP_OPTIONS = MappingProxyType(
    {
        PanelLocation.Dock: "startupDock",
        PanelLocation.MiniDock: "startupMiniDock",
        PanelLocation.RightDock: "startupRightDock",
        PanelLocation.BottomDock: "startupBottomDock",
    }
)

# The panel opened by Lizmap Web Client when the option is not set, for each location
DEFAULT_PANELS = MappingProxyType(
    {
        PanelLocation.Dock: "switcher",
        PanelLocation.MiniDock: "locate",
        PanelLocation.RightDock: None,
        PanelLocation.BottomDock: None,
    }
)

# The values of the options giving the location of a tool (popupLocation, datavizLocation, panoramaxLocation).
# The Panoramax tool uses other names for the same locations.
LOCATION_VALUES = MappingProxyType(
    {
        "dock": PanelLocation.Dock,
        "minidock": PanelLocation.MiniDock,
        "mini-dock": PanelLocation.MiniDock,
        "right-dock": PanelLocation.RightDock,
        "bottomdock": PanelLocation.BottomDock,
        "bottom-dock": PanelLocation.BottomDock,
    }
)


@dataclass(frozen=True)
class StartupPanel:
    """A panel of Lizmap Web Client which can be opened at startup.

    :param panel_id: The panel ID in Lizmap Web Client, like "filter".
    :param label: The translated label of the panel.
    :param location: The location of the panel, if it does not depend on an option.
    :param location_option: The option giving the location of the panel, like "datavizLocation".
    :param icon: The icon, a file name in the plugin "icons" folder, or a QGIS resource starting with ":".
    """

    panel_id: str
    label: str
    location: PanelLocation | None = None
    location_option: str | None = None
    icon: str | None = None

    def location_from_options(self, options: Mapping[str, str | None]) -> PanelLocation | None:
        """Get the location of the panel, according to the options of the project.

        :param options: The options giving the location of some tools, like {"datavizLocation": "right-dock"}.
            A missing option is the left panel, the default location of these tools.
        :return: The location, or None if the tool is not in a panel, like the popup in the map.
        """
        if self.location_option is None:
            return self.location

        # The location of the tool is given by an option, the left panel by default
        value = options.get(self.location_option) or PanelLocation.Dock.value
        return LOCATION_VALUES.get(value)


def startup_panels() -> tuple[StartupPanel, ...]:
    """The panels of Lizmap Web Client which can be opened at startup.

    The panels are ordered by location, as in the menus, then the tools which can be in several locations.

    The labels are translated when the function is called.
    The panels added by modules or scripts are not in the list.

    :return: The panels.
    """
    return (
        # Left panel
        StartupPanel("switcher", tr("Layers"), PanelLocation.Dock, icon="02-switcher-dark.png"),
        StartupPanel("metadata", tr("Information"), PanelLocation.Dock, icon="03-metadata-dark.png"),
        StartupPanel("projects", tr("Projects"), PanelLocation.Dock, icon="01-home-dark.png"),
        StartupPanel("edition", tr("Edition"), PanelLocation.Dock, icon="10-edition-dark.png"),
        StartupPanel(
            "filter", tr("Filter data with a form"), PanelLocation.Dock, icon="filter-icon-dark.png"
        ),
        # Mini panel
        StartupPanel(
            "selectiontool",
            tr("Selection"),
            PanelLocation.MiniDock,
            icon=":images/themes/default/mActionSelectRectangle.svg",
        ),
        StartupPanel("locate", tr("Locate by layer"), PanelLocation.MiniDock, icon="04-locate-dark.png"),
        StartupPanel(
            "geolocation", tr("Geolocation"), PanelLocation.MiniDock, icon="07-geolocation-dark.png"
        ),
        StartupPanel("print", tr("Print"), PanelLocation.MiniDock, icon="08-print-dark.png"),
        StartupPanel("portfolios", tr("Portfolios"), PanelLocation.MiniDock, icon="portfolio-dark.svg"),
        StartupPanel("measure", tr("Measure"), PanelLocation.MiniDock, icon="06-measure-dark.png"),
        StartupPanel("tooltip-layer", tr("Tooltip"), PanelLocation.MiniDock, icon="16-tooltip-dark.png"),
        StartupPanel(
            "timemanager", tr("Time manager"), PanelLocation.MiniDock, icon="13-timemanager-dark.png"
        ),
        StartupPanel("permaLink", tr("Permalink"), PanelLocation.MiniDock, icon="14-permalink-dark.png"),
        StartupPanel(
            "draw",
            tr("Draw"),
            PanelLocation.MiniDock,
            icon=":images/themes/default/mActionCapturePolygon.svg",
        ),
        StartupPanel("dxfexport", tr("DXF export"), PanelLocation.MiniDock, icon="19-dxfexport-dark.png"),
        StartupPanel("action", tr("Actions"), PanelLocation.MiniDock, icon="actions-dark.svg"),
        # Right panel
        StartupPanel("atlas", tr("Atlas"), PanelLocation.RightDock, icon="atlas-icon-dark.png"),
        # Bottom panel
        StartupPanel(
            "attributeLayers", tr("Attribute table"), PanelLocation.BottomDock, icon="11-attribute-dark.png"
        ),
        # Tools which can be in several locations, according to an option, after the other panels
        StartupPanel(
            "dataviz", tr("Dataviz"), location_option="datavizLocation", icon="dataviz-icon-dark.png"
        ),
        StartupPanel(
            "popupcontent",
            tr("Popup"),
            location_option="popupLocation",
            icon=":images/themes/default/mActionIdentify.svg",
        ),
        StartupPanel(
            "panoramax", tr("Panoramax"), location_option="panoramaxLocation", icon="panoramax-dark.svg"
        ),
    )


def startup_panels_at(location: PanelLocation, options: Mapping[str, str | None]) -> list[StartupPanel]:
    """The panels of Lizmap Web Client at a location of the interface.

    :param location: The location.
    :param options: The options giving the location of some tools, like {"datavizLocation": "right-dock"}.
    :return: The panels at this location, as ordered by startup_panels().
    """
    return [panel for panel in startup_panels() if panel.location_from_options(options) == location]
