"""Panels opened at startup in Lizmap Web Client.

This module provides the StartupPanelsManager class, which fills the lists of the panels opened at startup,
one per location of the interface, then reads and writes the options of the CFG file.
"""

from __future__ import annotations

from functools import partial
from typing import (
    TYPE_CHECKING,
    Protocol,
)

from qgis.PyQt.QtGui import QIcon

from ..definitions.startup_panels import (
    DEFAULT_PANELS,
    STARTUP_OPTIONS,
    PanelLocation,
    StartupPanel,
    startup_panels,
    startup_panels_at,
)
from ..toolbelt.convert import ambiguous_to_bool
from ..toolbelt.i18n import tr
from ..toolbelt.resources import resources_path
from ..widgets.startup_panel_combobox import ComboItem

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..dialogs.main import LizmapDialog
    from ..widgets.startup_panel_combobox import StartupPanelComboBox


# The options giving the location of a tool, read in their combobox
LOCATION_OPTIONS = ("popupLocation", "datavizLocation", "panoramaxLocation")


class LizmapProtocol(Protocol):
    dlg: LizmapDialog
    layers_table: dict
    global_options: dict


class StartupPanelsManager(LizmapProtocol):
    """Manager of the panels opened at startup in Lizmap Web Client.

    For each location of the interface, the option is:
    - not set: default behaviour, the layers panel in the left panel and the locate panel in the mini panel,
    - an empty string: the location stays closed,
    - a panel ID: this panel is opened.

    Before Lizmap Web Client 3.11, only the layers panel can be closed, with the "hideLegend" option.
    """

    # Called in __init__
    def initialize_startup_panels(self):
        """Fill the lists of the panels opened at startup, and set their tooltips."""
        tooltip = tr(
            "The panel opened when the map is displayed. The ID of a panel added by a module or a script "
            "can also be typed."
        )
        for location, combo in self.startup_panel_combos().items():
            combo.setToolTip(tooltip)
            combo.set_items_provider(partial(self.startup_panel_items, location))

        self.dlg.combo_startup_dock.setToolTip(
            tooltip
            + "\n"
            + tr("Before Lizmap Web Client 3.11, the layers panel is opened or closed, but no other panel.")
        )
        self.dlg.group_startup_panels.setToolTip(
            tr(
                "On a mobile device, only the mini panel is opened at startup: the other panels would cover the map."
            )
        )

    def startup_panel_combos(self) -> dict[PanelLocation, StartupPanelComboBox]:
        """The lists of the panels opened at startup.

        :return: The combobox for each location.
        """
        return {
            PanelLocation.Dock: self.dlg.combo_startup_dock,
            PanelLocation.MiniDock: self.dlg.combo_startup_mini_dock,
            PanelLocation.RightDock: self.dlg.combo_startup_right_dock,
            PanelLocation.BottomDock: self.dlg.combo_startup_bottom_dock,
        }

    def startup_panel_items(self, location: PanelLocation) -> list[ComboItem]:
        """The items of the list of the panels opened at startup at a location.

        The list contains the default behaviour, an item to keep the location closed if it is not the default,
        then the panels at this location. A panel not configured in the project is displayed but disabled.

        :param location: The location.
        :return: The items of the list.
        """
        items = []
        default_panel = DEFAULT_PANELS[location]
        panels = startup_panels_at(location, self._startup_location_options())

        # The default behaviour, with the label and the icon of the default panel, then the closed location
        if default_panel:
            default = next(panel for panel in startup_panels() if panel.panel_id == default_panel)
            items.append(
                ComboItem(
                    tr("{} (default)").format(default.label),
                    None,
                    icon=self._startup_panel_icon(default),
                    tooltip=tr("This panel is opened if it is available in the project."),
                )
            )
            items.append(ComboItem(tr("None"), "", tooltip=tr("No panel is opened at startup.")))
        else:
            items.append(ComboItem(tr("None (default)"), None))

        # The panels at this location
        for panel in panels:
            if panel.panel_id == default_panel:
                continue
            enabled = self.startup_panel_available(panel.panel_id)
            items.append(
                ComboItem(
                    panel.label,
                    panel.panel_id,
                    icon=self._startup_panel_icon(panel),
                    tooltip=None if enabled else tr("This tool is not configured in the project."),
                    enabled=enabled,
                )
            )
        return items

    def startup_panel_available(self, panel_id: str) -> bool:
        """Check if a panel is configured in the project, according to the other panels of the plugin.

        The panels which do not depend on the project, or not known, are always available.

        :param panel_id: The panel ID.
        :return: True if the panel is available.
        """

        def has_rows(key: str) -> Callable[[], bool]:
            """Check if a table of the plugin has some rows.

            :param key: The key of the table, like "atlas".
            :return: A function returning True if the table is not empty.
            """
            return lambda: self.layers_table[key]["tableWidget"].rowCount() > 0

        rules: dict[str, Callable[[], bool]] = {
            # Left panel
            "edition": has_rows("editionLayers"),
            "filter": has_rows("formFilterLayers"),
            "dataviz": has_rows("datavizLayers"),
            "panoramax": self.dlg.checkbox_panoramax_enabled.isChecked,
            # Mini panel
            "selectiontool": has_rows("attributeLayers"),
            "locate": has_rows("locateByLayer"),
            "geolocation": self.dlg.groupbox_geolocation.isChecked,
            "print": has_rows("layouts"),
            "portfolios": has_rows("portfolios"),
            "measure": self.dlg.cbActivateMeasure.isChecked,
            "tooltip-layer": has_rows("tooltipLayers"),
            "timemanager": has_rows("timemanagerLayers"),
            "draw": self.dlg.activate_drawing_tools.isChecked,
            "dxfexport": self.dlg.checkbox_dxf_export_enabled.isChecked,
            "action": lambda: self.dlg.action_file().is_file(),
            # Right panel
            "atlas": has_rows("atlas"),
            # Bottom panel
            "attributeLayers": has_rows("attributeLayers"),
        }
        rule = rules.get(panel_id)
        return rule() if rule else True

    def startup_panels_from_cfg(self, json_options: dict):
        """Set the lists of the panels opened at startup from the options of the CFG file.

        It must be called after reading the tables and the location options of the tools.

        :param json_options: The options of the CFG file.
        """
        for location, combo in self.startup_panel_combos().items():
            combo.refresh()
            value = json_options.get(STARTUP_OPTIONS[location])
            if not isinstance(value, str):
                value = None

            # Before Lizmap Web Client 3.11, the layers panel is closed with the "hideLegend" option
            if (
                location == PanelLocation.Dock
                and value is None
                and ambiguous_to_bool(json_options.get("hideLegend"), default_value=False)
            ):
                value = ""

            # The default panel is the default behaviour
            if value == DEFAULT_PANELS[location]:
                value = None

            combo.set_value(value)

    def startup_panels_to_cfg(self, options: dict):
        """Write the options of the panels opened at startup in the options of the CFG file.

        An option is written only if it is not the default behaviour.

        :param options: The options of the CFG file, updated.
        """
        for location, combo in self.startup_panel_combos().items():
            value = combo.value()
            if value is None or value == DEFAULT_PANELS[location]:
                continue
            options[STARTUP_OPTIONS[location]] = value

        # Before Lizmap Web Client 3.11, the layers panel is closed with the "hideLegend" option,
        # as when another panel is opened in the left panel
        # It is a string, as written before by its checkbox
        if STARTUP_OPTIONS[PanelLocation.Dock] in options:
            options["hideLegend"] = "True"

    def _startup_location_options(self) -> dict[str, str | None]:
        """The locations of the tools which can be in several locations, from their combobox.

        :return: The values of the options, like {"datavizLocation": "right-dock"}.
        """
        values: dict[str, str | None] = {}
        for key in LOCATION_OPTIONS:
            item = self.global_options[key]
            # The items of the combobox are in the same order as the list of the definition
            index = item["widget"].currentIndex()
            values[key] = item["list"][index] if 0 <= index < len(item["list"]) else item["default"]
        return values

    @staticmethod
    def _startup_panel_icon(panel: StartupPanel) -> QIcon | None:
        """The icon of a panel.

        :param panel: The panel.
        :return: The icon, from QGIS resources or from the plugin, if any.
        """
        if not panel.icon:
            return None
        if panel.icon.startswith(":"):
            return QIcon(panel.icon)
        return QIcon(str(resources_path("icons", panel.icon)))
