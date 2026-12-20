"""Configure dialog depending on the LWC version"""

from __future__ import annotations

import json

from collections import OrderedDict
from typing import (
    TYPE_CHECKING,
    Protocol,
)

from qgis.core import (
    Qgis,
    QgsSettings,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import (
    QBrush,
    QColor,
    QStandardItem,
)
from qgis.PyQt.QtWidgets import QWidget

from ..definitions.definitions import LwcVersions
from ..qt_style_sheets import NEW_FEATURE_COLOR, NEW_FEATURE_CSS
from ..toolbelt.plugin import lizmap_user_folder

if TYPE_CHECKING:
    from ..dialogs.main import LizmapDialog

from .. import logger


class LizmapProtocol(Protocol):
    dlg: LizmapDialog
    layers_table: dict


class LwcVersionManager(LizmapProtocol):
    def initialize_lwc_versions(self, lwc_version: LwcVersions):
        """Initialize the widgets depending on the Lizmap Web Client version.

        :param lwc_version: The version given in the constructor, for tests.
        """
        self._version = lwc_version
        self._lwc_versions = configure_lwc_versions(self.dlg)

        # The print checkbox is replaced by the layout panel since LWC 3.7.0
        # It is only kept to read the CFG written for LWC 3.6 and before
        self.dlg.cbActivatePrint.setVisible(False)
        self.dlg.cbActivatePrint.setEnabled(False)

    def current_lwc_version(self) -> LwcVersions:
        """Return the current selected LWC version from the server."""
        if self._version:
            # For tests, return the version given in the constructor
            return self._version

        version = self.dlg.current_lwc_version()
        if version is None:
            # Fallback to latest version if no server is configured
            return LwcVersions.latest()

        return version

    def lwc_version_changed(self):
        """When the version has changed in the selector, we update features with the blue background."""
        # self.check_webdav()
        current_version = self.current_lwc_version()
        if not current_version:
            logger.info(
                "No LWC version currently defined in the combobox, skipping LWC target version changed."
            )
            self.dlg.refresh_helper_target_version(None)
            return

        logger.debug(f"Saving new value about the LWC target version : {current_version.value}")
        QgsSettings().setValue("lizmap/lizmap_web_client_version", str(current_version.value))

        self.dlg.refresh_helper_target_version(current_version)

        # The checkbox is removed since LWC 3.8.0
        self.dlg.cbActivateZoomHistory.setVisible(current_version <= LwcVersions.Lizmap_3_7)
        self.dlg.cbActivateZoomHistory.setEnabled(current_version <= LwcVersions.Lizmap_3_7)

        found = False
        for lwc_version, items in self._lwc_versions.items():
            if found:
                # Set some blue
                for item in items:
                    if isinstance(item, QWidget):
                        item.setStyleSheet(NEW_FEATURE_CSS)
                    elif isinstance(item, QStandardItem):
                        # QComboBox
                        brush = QBrush()
                        # noinspection PyUnresolvedReferences
                        brush.setStyle(Qt.BrushStyle.SolidPattern)
                        brush.setColor(QColor(NEW_FEATURE_COLOR))
                        item.setBackground(brush)
            else:
                # Remove some blue
                for item in items:
                    if isinstance(item, QWidget):
                        item.setStyleSheet("")
                    elif isinstance(item, QStandardItem):
                        # QComboBox
                        item.setBackground(QBrush())

            if lwc_version == current_version:
                found = True

        # Change in all table manager too
        for key in self.layers_table:
            manager = self.layers_table[key].get("manager")
            if manager:
                manager.set_lwc_version(current_version)

        # Compare the LWC version with the current QGIS Desktop version and the release JSON file
        version_file = lizmap_user_folder().joinpath("released_versions.json")
        if not version_file.exists():
            return

        with open(version_file, encoding="utf8") as json_file:
            json_content = json.loads(json_file.read())

        for lzm_version in json_content:
            if lzm_version["branch"] != current_version.value:
                continue

            # TODO: check type of returned value (int)
            qgis_min = lzm_version.get("qgis_min_version_recommended")
            qgis_max = lzm_version.get("qgis_max_version_recommended")
            if not (qgis_min or qgis_max):
                break

            if qgis_min <= Qgis.versionInt() < qgis_max:
                self.dlg.qgis_and_lwc_versions_issue.setVisible(False)
            else:
                self.dlg.qgis_and_lwc_versions_issue.setVisible(True)


def configure_lwc_versions(dlg: LizmapDialog) -> OrderedDict:
    # Manage LWC versions combo
    lwc_versions = OrderedDict()
    lwc_versions[LwcVersions.Lizmap_3_7] = [
        # Layout panel
        dlg.checkbox_default_print,
        dlg.label_layout_panel,
        dlg.label_layout_panel_description,
        dlg.edit_layout_form_button,
        dlg.up_layout_form_button,
        dlg.down_layout_form_button,
        # Drag drop dataviz designer
        dlg.label_dnd_dataviz_help,
        dlg.button_add_dd_dataviz,
        dlg.button_remove_dd_dataviz,
        dlg.button_edit_dd_dataviz,
        dlg.button_add_plot,
        dlg.combo_plots,
        # Base-layers
        dlg.add_group_empty,
        dlg.add_group_baselayers,
        dlg.predefined_baselayers,
        # New scopes in actions
        dlg.label_action_scope_layer_project,
        # Scales
        dlg.use_native_scales,
        dlg.hide_scale_value,
    ]
    lwc_versions[LwcVersions.Lizmap_3_8] = [
        # Single WMS
        dlg.checkbox_wms_single_request_all_layers,
        # Permalink, will be backported to 3.7, but wait a little before adding it to the 3.7 list
        dlg.automatic_permalink,
    ]
    lwc_versions[LwcVersions.Lizmap_3_9] = [
        dlg.group_box_max_scale_zoom,
        dlg.children_lizmap_features_table,
    ]
    lwc_versions[LwcVersions.Lizmap_3_10] = [
        dlg.checkbox_geolocation_precision,
        dlg.checkbox_geolocation_direction,
        # Exclude basemaps from single WMS
        dlg.checkbox_exclude_basemaps_from_single_wms,
        # Portfolio
        dlg.label_portfolios_panel,
        # Export DXF panel
        dlg.label_dxf_export_panel,
        dlg.label_dxf_export_enabled,
        dlg.checkbox_dxf_export_enabled,
        dlg.label_dxf_allowed_groups,
        dlg.text_dxf_allowed_groups,
        dlg.button_dxf_wizard_group,
        dlg.label_dxf_layers_info,
        dlg.checkbox_group_popup_by_layer,
        dlg.checkbox_short_link_permalink,
        # Panoramax panel
        dlg.label_panoramax_panel,
        dlg.checkbox_panoramax_enabled,
        dlg.combo_panoramax_location,
        dlg.text_panoramax_url,
    ]
    lwc_versions[LwcVersions.Lizmap_3_11] = [
        # Panels opened at startup, the left panel can be closed with older versions
        dlg.label_startup_mini_dock,
        dlg.combo_startup_mini_dock,
        dlg.label_startup_right_dock,
        dlg.combo_startup_right_dock,
        dlg.label_startup_bottom_dock,
        dlg.combo_startup_bottom_dock,
        dlg.cbExcludeFromSingleWMS,
    ]

    return lwc_versions
