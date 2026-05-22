"""Layer tree panel configuration"""

from __future__ import annotations

import hashlib
import json
import os

from typing import (
    TYPE_CHECKING,
    Any,
    Protocol,
)

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsLayerTree,
    QgsLayerTreeGroup,
    QgsLayerTreeNode,
    QgsMapLayer,
    QgsMapLayerModel,
    QgsProject,
    QgsSettings,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import (
    QMessageBox,
    QTreeWidgetItem,
)

from .. import logger
from ..config.layer_config import LayerConfig
from ..definitions.definitions import (
    DURATION_WARNING_BAR,
    Html,
    LayerProperties,
    LwcVersions,
    PredefinedGroup,
)
from ..toolbelt.convert import cast_to_group, cast_to_layer
from ..toolbelt.i18n import tr
from ..toolbelt.layer import (
    get_layer_wms_parameters,
    layer_property,
    set_layer_property,
)
from ..widgets.project_tools import (
    is_layer_wms_excluded,
)
from .helpers import display_error

if TYPE_CHECKING:
    from qgis.gui import QgisInterface

    from ..config import GlobalOptionsDefinitions, LayerOptionDefinitions
    from ..dialogs.main import LizmapDialog
    from ..widgets.layer_section import LayerOptionsSection


class LizmapProtocol(Protocol):
    dlg: LizmapDialog
    iface: QgisInterface
    project: QgsProject
    layers_table: dict
    is_dev_version: bool

    global_options: GlobalOptionsDefinitions
    layer_options_list: LayerOptionDefinitions
    layer_section: LayerOptionsSection

    @property
    def lwc_version(self) -> LwcVersions: ...


class LayerTreeManager(LizmapProtocol):
    _layerList: dict

    def layers_config_file(self) -> dict:
        """Read the CFG file and returns the JSON content about 'layers'."""
        if not self.dlg.check_cfg_file_exists():
            return {}

        with open(self.dlg.cfg_file(), encoding="utf8") as f:
            json_file_reader = f.read()

        try:
            sjson = json.loads(json_file_reader)
            return sjson["layers"]
        except Exception:
            if self.is_dev_version:
                raise
            message = tr(
                "Errors encountered while reading the last layer tree state. "
                "Please re-configure the options in the Layers tab completely"
            )
            QMessageBox.critical(self.dlg, tr("Lizmap Error"), "", QMessageBox.StandardButton.Ok)
            self.dlg.log_panel.append(message, abort=True, style=Html.P)
            return {}

    # Called by LizmapDialog.__init__
    def initialize_layer_tree(self):
        self._layerList = {}

        # Disable checkboxes on the layer tab
        self.enable_check_box_in_layer_tab(False)

        # Catch user interaction on layer tree and inputs
        self.dlg.layer_tree.itemSelectionChanged.connect(self.from_data_to_ui_for_layer_group)
        self.dlg.layer_tree.itemExpanded.connect(self._on_layer_tree_group_state_changed)
        self.dlg.layer_tree.itemCollapsed.connect(self._on_layer_tree_group_state_changed)
        self.dlg.layer_search_input.textChanged.connect(self._on_layer_search_changed)

    # Called by LizmapDialog.initGui()
    def layer_tree_init_gui(self):
        self.project.layersAdded.connect(self.new_added_layers)
        self.project.layerTreeRoot().nameChanged.connect(self.layer_renamed)

    def new_added_layers(self, layers: list[QgsMapLayer]):
        """Reminder to open the plugin to update the CFG file."""
        if not self.dlg.check_cfg_file_exists():
            # Not a Lizmap project
            return

        # Get layer IDs already in the CFG file
        layer_ids = [f["id"] for f in self.layers_config_file().values()]
        names = []
        for layer in layers:
            if layer.id() not in layer_ids:
                names.append(layer.name())

        if len(names) <= 0:
            # The new loaded layer was in the CFG already
            # It happens when we load the project
            return

        if len(names) >= 2:
            msg = tr("Some new layers have been detected into this Lizmap project.")
            prefix = tr("Layers")
        else:
            msg = tr("A new layer has been detected into this Lizmap project.")
            prefix = tr("Layer")

        logger.info("New layer(s) detected : {}".format(",".join(names)))
        msg += " " + tr("Please open the plugin to update the Lizmap configuration file.") + " "
        msg += prefix + " : "
        msg += ",".join(names)
        self.iface.messageBar().pushMessage(
            "Lizmap", msg, level=Qgis.MessageLevel.Warning, duration=DURATION_WARNING_BAR
        )

    def layer_renamed(self, _, name: str):
        """When a layer/group is renamed in the legend."""
        if not self.dlg.check_cfg_file_exists():
            # Not a Lizmap project
            return

        # Temporary workaround for
        # https://github.com/3liz/lizmap-plugin/issues/498
        msg = tr(
            f"The layer '{name}' has been renamed. "
            "The configuration in the Lizmap <b>Layers</b> tab only must be checked."
        )
        self.iface.messageBar().pushMessage(
            "Lizmap",
            msg,
            level=Qgis.MessageLevel.Warning,
            duration=DURATION_WARNING_BAR,
        )

    def populate_layer_tree(self) -> dict:
        """Populate the layer tree of the Layers tab from QGIS legend interface.

        Needs to be refactored.
        """
        self.dlg.layer_tree.clear()
        self._layerList = {}
        myDic = {}

        json_layers = self.layers_config_file()
        root = self.project.layerTreeRoot()

        # Recursively process layer tree nodes
        self.dlg._ignore_layer_tree_state = True
        try:
            self.process_node(myDic, root, None, json_layers)
            self.dlg.layer_tree.expandAll()  # default: all expanded
            self._restore_layer_tree_group_states()  # override with saved states (if any)
        finally:
            self.dlg._ignore_layer_tree_state = False

        # Add the myDic to the global layerList dictionary
        self._layerList = myDic

        self.enable_check_box_in_layer_tab(False)

        # The return is used in tests
        return json_layers

    def set_tree_item_data(self, myDic: dict, item_type: str, item_key: str, json_layers: dict):
        """Define the data of one item (layer or group) in the layer tree.

        The default values come from the QGIS layer if possible, then they are overridden by the
        CFG file. Used in the method populate_layer_tree.

        :param myDic: The data of all items, the item is updated in place.
        :param item_type: "group" or "layer".
        :param item_key: The layer ID or the group name.
        :param json_layers: The "layers" section of the CFG file.
        """
        # Type : group or layer
        myDic[item_key]["type"] = item_type

        # DEFAULT VALUES : generic default values for layers and group
        myDic[item_key]["name"] = item_key
        config = LayerConfig(title=item_key)

        # DEFAULT VALUES : layers have got more precise data
        keep_metadata = False
        if item_type == "layer":
            layer = self.get_qgis_layer_by_id(item_key)
            # layer corrupted ?
            if not layer:
                myDic[item_key].update(config.to_dict())
                error_msg = tr("The layer '{}' seems invalid. Check the layer configuration.").format(
                    item_key
                )
                display_error(self.dlg, error_msg)
                return

            # layer name
            myDic[item_key]["name"] = layer.name()
            # title and abstract
            config.title = layer.name()
            if layer_property(layer, LayerProperties.Title):
                config.title = layer_property(layer, LayerProperties.Title)
                keep_metadata = True
            if layer_property(layer, LayerProperties.Abstract):
                config.abstract = layer_property(layer, LayerProperties.Abstract)
                keep_metadata = True

            if not config.link:
                config.link = layer_property(layer, LayerProperties.DataUrl)

            # layer scale visibility
            if layer.hasScaleBasedVisibility():
                config.minScale = int(layer.maximumScale())
                config.maxScale = int(layer.minimumScale())
            # toggled : not read from the QGIS legend
            config.toggled = False
            # group as layer : always False obviously because it is already a layer
            config.groupAsLayer = False
            # embedded layer ?
            from_project = self.project.layerIsEmbedded(item_key)
            if os.path.exists(from_project):
                config.sourceProject = os.path.splitext(os.path.basename(from_project))[0]

        # OVERRIDE DEFAULT FROM CONFIGURATION FILE
        json_key = myDic[item_key]["name"]
        if json_key in json_layers:
            logger.info(f"Reading configuration from dictionary for layer {json_key}")
            config = config.updated_from_cfg(json_layers[json_key], keep_metadata)

        myDic[item_key].update(config.to_dict())

    def process_node(
        self,
        myDic: dict,
        node: QgsLayerTreeNode,
        parent_node: QTreeWidgetItem | None,
        json_layers: dict,
    ):
        """
        Process a single node of the QGIS layer tree and adds it to Lizmap layer tree.

        Recursive function when it's a group in the legend.
        """
        for child in node.children():
            if QgsLayerTree.isGroup(child):
                child = cast_to_group(child)
                child_id = child.name()
                child_type = "group"
                # noinspection PyCallByClass,PyArgumentList
                child_icon = QIcon(QgsApplication.iconPath("mActionFolder.svg"))
            elif QgsLayerTree.isLayer(child):
                child = cast_to_layer(child)
                child_id = child.layerId()
                child_type = "layer"
                # noinspection PyArgumentList
                child_icon = QgsMapLayerModel.iconForLayer(child.layer())
            else:
                raise TypeError("Unknown child type")

            # Select an existing item, select the header item or create the item
            if child_id in myDic:
                # If the item already exists in myDic, select it
                item = myDic[child_id]["item"]

            elif child_id == "":
                # If the id is empty string, this is a root layer, select the headerItem
                item = self.dlg.layer_tree.headerItem()

            else:
                # else create the item and add it to the header item
                # add the item to the dictionary
                myDic[child_id] = {"id": child_id}
                if child_type == "group":
                    # it is a group
                    self.set_tree_item_data(myDic, "group", child_id, json_layers)
                else:
                    # it is a layer
                    self.set_tree_item_data(myDic, "layer", child_id, json_layers)

                predefined_group = PredefinedGroup.No.value
                if parent_node is None:
                    if myDic[child_id]["name"] == "hidden":
                        predefined_group = PredefinedGroup.Hidden.value
                    if myDic[child_id]["name"] == "baselayers":
                        predefined_group = PredefinedGroup.Baselayers.value
                    if myDic[child_id]["name"].lower() == "overview":
                        predefined_group = PredefinedGroup.Overview.value

                elif parent_node.data(0, Qt.ItemDataRole.UserRole + 1) == PredefinedGroup.Baselayers.value:
                    # Parent is "baselayers", children will be an item in the dropdown menu
                    predefined_group = PredefinedGroup.BaselayerItem.value
                elif parent_node.data(0, Qt.ItemDataRole.UserRole + 1) != PredefinedGroup.No.value:
                    # Others will be in "hidden" or "overview".
                    # TODO fixme maybe ?
                    predefined_group = PredefinedGroup.Hidden.value

                item = QTreeWidgetItem(
                    [str(myDic[child_id]["name"]), str(myDic[child_id]["id"]), myDic[child_id]["type"]]
                )
                if predefined_group != PredefinedGroup.No.value:
                    text = tr("Special group for Lizmap Web Client")
                    if self.is_dev_version:
                        # For debug purpose only about groups
                        text += f". Data group ID {Qt.ItemDataRole.UserRole} : {predefined_group}"
                    item.setToolTip(0, myDic[child_id]["name"] + " - " + text)
                elif is_layer_wms_excluded(self.project, myDic[child_id]["name"]):
                    text = tr(
                        "The layer is excluded from WMS service, in the "
                        '"Project Properties" → "QGIS Server" → "WMS" → "Excluded Layers"'
                    )
                    item.setToolTip(0, myDic[child_id]["name"] + " - " + text)
                else:
                    item.setToolTip(0, myDic[child_id]["name"])
                item.setIcon(0, child_icon)
                item.setData(0, Qt.ItemDataRole.UserRole + 1, predefined_group)
                myDic[child_id]["item"] = item

                # Move group or layer to its parent node
                if not parent_node:
                    self.dlg.layer_tree.addTopLevelItem(item)
                else:
                    parent_node.addChild(item)

            if child_type == "group":
                self.process_node(myDic, child, item, json_layers)

    def from_data_to_ui_for_layer_group(self):
        """Restore layer/group values into each field when selecting a layer in the tree."""
        # At the beginning, enable all widgets.
        self.dlg.panel_layer_all_settings.setEnabled(True)
        self.dlg.group_layer_metadata.setEnabled(True)
        self.dlg.group_layer_tree_options.setEnabled(True)
        self.dlg.checkbox_popup.setEnabled(True)
        self.dlg.frame_layer_popup.setEnabled(True)
        self.dlg.group_layer_embedded.setEnabled(True)
        # for key, val in self.layer_options_list.items():
        #     if val.get('widget'):
        #         val.get('widget').setEnabled(True)

        i_key = self._current_selected_item_in_config()
        if i_key:
            self.enable_check_box_in_layer_tab(True)
        else:
            self.enable_check_box_in_layer_tab(False)

        # i_key can be either a layer name or a group name
        if i_key:
            # get information about the layer or the group from the layerList dictionary
            selected_item = self._layerList[i_key]

            # Display the options, without saving them back
            changed = self.layer_section.load(LayerConfig.from_dict(selected_item))
            # Options changed by the rules of the panel, for instance a disabled checkbox is unchecked
            for key in changed:
                self.save_value_layer_group_data(key)

            # The external WMS checkbox is only available for a WMS layer
            wms_enabled = self.get_item_wms_capability(selected_item)
            self.dlg.cbExternalWms.setEnabled(wms_enabled)
            if not wms_enabled:
                # The change is saved with the signal of the checkbox
                self.dlg.cbExternalWms.setChecked(False)
            self.external_wms_toggled()

            self.dlg.cbExcludeFromSingleWMS.setEnabled(
                self.dlg.checkbox_wms_single_request_all_layers.isChecked()
            )

            layer = self._current_selected_layer()  # It can be a layer or a group

            # Disable popup configuration for groups and raster
            # Disable QGIS popup for layer without geom
            is_vector = isinstance(layer, QgsVectorLayer)
            # noinspection PyUnresolvedReferences
            has_geom = is_vector and layer.wkbType() != QgsWkbTypes.Type.NoGeometry
            self.dlg.btConfigurePopup.setEnabled(has_geom)
            self.dlg.btQgisPopupFromForm.setEnabled(is_vector)
            self.dlg.button_generate_html_table.setEnabled(is_vector)
            self.layer_options_list["popupSource"]["widget"].setEnabled(is_vector)

            if not self.dlg.cbLayerIsBaseLayer.isChecked():
                # Starting from LWC 3.7, this checkbox is deprecated
                self.dlg.cbLayerIsBaseLayer.setEnabled(False)

            # For a group, there isn't the toggle option, #298, TEMPORARY DISABLED
            tooltip = tr(
                "If the layer is displayed by default. On a layer, if the map theme "
                "is used, this checkbox does not have any effect."
            )
            self.layer_options_list["toggled"]["widget"].setToolTip(tooltip)
            # try:
            #     # We always disconnect everything
            #     self.layer_options_list['groupAsLayer']['widget'].disconnect()
            # except TypeError:
            #     pass
            #
            # if isinstance(layer, QgsMapLayer):
            #     # Always enabled
            #     self.layer_options_list['toggled']['widget'].setEnabled(True)
            #     tooltip = tr("If the layer is displayed by default")
            #     self.layer_options_list['toggled']['widget'].setToolTip(tooltip)
            # else:
            #     # It depends on the "Group as layer" checked or not, so it has a signal
            #     self.layer_options_list['groupAsLayer']['widget'].stateChanged.connect(
            #         self.enable_or_not_toggle_checkbox)
            #     self.enable_or_not_toggle_checkbox()

            # Checkbox display children features
            self.dlg.relation_stacked_widget.setCurrentWidget(self.dlg.page_no_relation)
            if is_vector and len(self.project.relationManager().referencedRelations(layer)) >= 1:
                # We display options
                self.dlg.relation_stacked_widget.setCurrentWidget(self.dlg.page_display_relation)

        else:
            # Default values, nothing is selected
            self.layer_section.load(LayerConfig())

        self.enable_popup_source_button()
        self.dlg.follow_map_theme_toggled()

        if self._current_item_predefined_group() == PredefinedGroup.BaselayerItem.value:
            self.dlg.group_layer_tree_options.setEnabled(False)
            self.dlg.checkbox_popup.setEnabled(False)
            self.dlg.frame_layer_popup.setEnabled(False)

        elif self._current_item_predefined_group() in (
            PredefinedGroup.Overview.value,
            PredefinedGroup.Baselayers.value,
            PredefinedGroup.BackgroundColor.value,
            PredefinedGroup.Hidden.value,
        ):
            self.dlg.panel_layer_all_settings.setEnabled(False)

        layer = self._current_selected_layer()
        if isinstance(layer, QgsMapLayer):
            if is_layer_wms_excluded(self.project, layer.name()):
                self.dlg.panel_layer_all_settings.setEnabled(False)

            if isinstance(layer, QgsVectorLayer) and not layer.isSpatial():
                self.layer_options_list["toggled"]["widget"].setEnabled(False)

    def enable_check_box_in_layer_tab(self, value: bool):
        """Enable/Disable checkboxes and fields of the Layer tab."""
        self.layer_section.set_enabled(value, excluded=("sourceProject",))
        self.dlg.btConfigurePopup.setEnabled(value)
        self.dlg.btQgisPopupFromForm.setEnabled(value)
        self.dlg.button_generate_html_table.setEnabled(value)

    def external_wms_toggled(self):
        """Disable the format combobox is the checkbox third party WMS is checked."""
        self.dlg.liImageFormat.setEnabled(not self.dlg.cbExternalWms.isChecked())

    def enable_popup_source_button(self):
        """Enable or not the "Configure" button according to the popup source."""
        data = self.layer_options_list["popupSource"]["widget"].currentData()
        self.dlg.btConfigurePopup.setVisible(data in ("lizmap", "qgis"))
        self.dlg.widget_qgis_maptip.setVisible(data == "qgis")
        self.dlg.button_maptip_preview.setVisible(data == "qgis")

        if data == "lizmap":
            layer = self._current_selected_layer()
            self.dlg.widget_deprecated_lizmap_popup.setVisible(isinstance(layer, QgsVectorLayer))
        else:
            self.dlg.widget_deprecated_lizmap_popup.setVisible(False)

    def get_item_wms_capability(self, selected_item: dict) -> bool:
        """
        Check if an item in the tree is a layer
        and if it is a WMS layer
        """
        wms_enabled = False
        is_layer = selected_item["type"] == "layer"
        if is_layer:
            layer = self.get_qgis_layer_by_id(selected_item["id"])
            if layer and layer.providerType() in ["wms"] and get_layer_wms_parameters(layer):
                wms_enabled = True
        return wms_enabled

    def _current_item_predefined_group(self) -> PredefinedGroup | None:
        """Get the current group type."""
        item = self.dlg.layer_tree.currentItem()
        if not item:
            return None

        text = item.text(1)
        if text not in self._layerList:
            return None

        return item.data(0, Qt.ItemDataRole.UserRole + 1)

    def _current_selected_item_in_config(self) -> str | None:
        """Either a group or a layer name."""
        item = self.dlg.layer_tree.currentItem()
        if not item:
            return None

        text = item.text(1)
        if text not in self._layerList:
            return None

        return text

    def _current_selected_layer(self) -> QgsMapLayer | None:
        """Current selected map layer in the tree."""
        lid = self._current_selected_item_in_config()
        if not lid:
            logger.warning("No item selected in the Lizmap layer tree.")
            return None

        layers = [layer for layer in self.project.mapLayers().values() if layer.id() == lid]
        if not layers:
            logger.warning(f"Layers not found with searched text from the tree : {lid}")
            return None

        return layers[0]

    # These methods are self contained

    def _layer_tree_state_key(self) -> str:
        """Return QgsSettings key for group expand states of the current project."""
        project_path = self.project.fileName()
        if not project_path:
            return ""
        key_hash = hashlib.sha256(project_path.encode("utf-8")).hexdigest()
        return f"lizmap/layer_tree_group_states/{key_hash}"

    def _save_layer_tree_group_states(self):
        """Persist expanded/collapsed state of group items to QgsSettings."""
        if not self._layer_tree_state_key():
            return
        states: dict = {}
        self._collect_group_states(self.dlg.layer_tree.invisibleRootItem(), states)
        QgsSettings().setValue(self._layer_tree_state_key(), json.dumps(states))

    def _collect_group_states(self, parent_item: QTreeWidgetItem, states: dict):
        """Recursively collect expanded state for group items."""
        for i in range(parent_item.childCount()):
            item = parent_item.child(i)
            if item.text(2) == "group":
                states[item.text(1)] = item.isExpanded()
                self._collect_group_states(item, states)

    def _restore_layer_tree_group_states(self):
        """Restore saved expanded/collapsed state to group items."""
        key = self._layer_tree_state_key()
        if not key:
            return
        stored = QgsSettings().value(key)
        if stored is None:
            return
        try:
            states = json.loads(stored)
        except (json.JSONDecodeError, TypeError):
            return
        self._apply_group_states(self.dlg.layer_tree.invisibleRootItem(), states)

    def _apply_group_states(self, parent_item: QTreeWidgetItem, states: dict):
        """Recursively apply expanded state to group items."""
        for i in range(parent_item.childCount()):
            item = parent_item.child(i)
            if item.text(2) == "group":
                group_id = item.text(1)
                if group_id in states:
                    item.setExpanded(states[group_id])
                self._apply_group_states(item, states)

    def _on_layer_tree_group_state_changed(self, item: Any):
        """Save group states when user manually expands or collapses a group."""
        if not self.dlg._ignore_layer_tree_state:
            self._save_layer_tree_group_states()

    def _on_layer_search_changed(self, text: str):
        """Restore group states when search filter is cleared."""
        if not text.strip():
            self.dlg._ignore_layer_tree_state = True
            self._restore_layer_tree_group_states()
            self.dlg._ignore_layer_tree_state = False

    def get_qgis_layer_by_id(self, my_id: str) -> QgsMapLayer | None:
        """Get a QgsMapLayer by its ID."""
        return self.project.mapLayers().get(my_id, None)

    def save_value_layer_group_data(self, key: str):
        """Save the value of an option from the UI in the selected layer or group of self._layerList.

        Called when the user changes the widget of the option.

        :param key: The option name.
        """
        key = str(key)
        layer_or_group_text = self._current_selected_item_in_config()
        if not layer_or_group_text:
            return

        # The rules between the options are applied by the section
        self._layerList[layer_or_group_text][key] = self.layer_section.value(key)
        self.set_layer_metadata(layer_or_group_text, key)

    def set_layer_metadata(self, layer_or_group: str, key: str):
        """Set the title/abstract/link QGIS metadata when the corresponding item is changed
        Used in setLayerProperty"""
        if "isMetadata" not in self.layer_options_list[key]:
            return

        # modify the layer.title|abstract|link() if possible
        if self._layerList[layer_or_group]["type"] != "layer":
            return

        layer = self.get_qgis_layer_by_id(layer_or_group)
        if not isinstance(layer, QgsMapLayer):
            return

        if key == "title":
            set_layer_property(layer, LayerProperties.Title, self._layerList[layer_or_group][key])

        if key == "abstract":
            set_layer_property(layer, LayerProperties.Abstract, self._layerList[layer_or_group][key])

    @staticmethod
    def existing_group(
        root_group: QgsLayerTree,
        label: str,
        index: bool = False,
    ) -> QgsLayerTreeGroup | int | None:
        """Return the existing group in the legend if existing.

        It will either return the group itself if found, or its index.
        """
        if not root_group:
            return None

        # Iterate over all child (layers and groups)
        children = root_group.children()
        i = -1
        for child in children:
            if not QgsLayerTree.isGroup(child):
                i += 1
                continue

            qgis_group = cast_to_group(child)
            qgis_group: QgsLayerTreeGroup
            count_children = len(qgis_group.children())
            if count_children >= 1 or qgis_group.name() == label:
                # We do not want to count empty groups
                # Except for the one we are looking for
                i += 1

            if qgis_group.name() == label:
                return i if index else qgis_group

        return None
