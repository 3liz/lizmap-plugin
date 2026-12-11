"""Tests of the sections of the "Layers" panel, with widgets outside of the plugin dialog."""

import pytest

from qgis.PyQt.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QLineEdit,
    QPlainTextEdit,
    QRadioButton,
    QSpinBox,
    QWidget,
)

from lizmap.config.layer_config import LayerConfig
from lizmap.widgets.layer_section import LayerOptionsSection


class Panel:
    """Widgets of some layer options, with their definitions."""

    def __init__(self):
        """Constructor, create the widgets in a parent widget."""
        self.parent = QWidget()

        # The popup and its frame
        self.popup = QCheckBox(self.parent)
        self.popup_frame = QFrame(self.parent)
        self.popup_source = QComboBox(self.parent)
        for value in ("auto", "lizmap", "qgis", "form"):
            self.popup_source.addItem(value, value)
        self.popup_max_features = QSpinBox(self.parent)
        self.popup_max_features.setMaximum(9999)

        # The relation radio buttons
        self.no_children = QRadioButton(self.parent)
        self.children_table = QRadioButton(self.parent)
        self.children_popup = QRadioButton(self.parent)
        self.radio_group = QButtonGroup(self.parent)
        for radio in (self.no_children, self.children_table, self.children_popup):
            self.radio_group.addButton(radio)

        # The tile options
        self.single_tile = QCheckBox(self.parent)
        self.cached = QCheckBox(self.parent)
        self.server_frame = QFrame(self.parent)

        # Text options
        self.title = QLineEdit(self.parent)
        self.abstract = QPlainTextEdit(self.parent)
        self.group_visibility = QLineEdit(self.parent)

        self.definitions = {
            "title": {"wType": "text", "type": "string", "widget": self.title},
            "abstract": {"wType": "textarea", "type": "string", "widget": self.abstract},
            "popup": {"wType": "checkbox", "type": "boolean", "children": "popupFrame", "widget": self.popup},
            "popupFrame": {"wType": "frame", "type": None, "widget": self.popup_frame},
            "popupSource": {"wType": "list", "type": "string", "widget": self.popup_source},
            "popupMaxFeatures": {
                "wType": "spinbox",
                "type": "integer",
                "widget": self.popup_max_features,
                "tooltip": "Maximum",
            },
            "children_lizmap_features_table": {
                "wType": "radio",
                "type": "boolean",
                "widget": self.children_table,
            },
            "popupDisplayChildren": {"wType": "radio", "type": "boolean", "widget": self.children_popup},
            "group_visibility": {"wType": "text", "type": "list", "widget": self.group_visibility},
            "singleTile": {
                "wType": "checkbox",
                "type": "boolean",
                "children": "cached",
                "exclusive": True,
                "widget": self.single_tile,
            },
            "cached": {
                "wType": "checkbox",
                "type": "boolean",
                "children": "serverFrame",
                "widget": self.cached,
            },
            "serverFrame": {"wType": "frame", "type": None, "widget": self.server_frame},
            # An option without any widget
            "popupTemplate": {"wType": "text", "type": "string", "widget": None},
        }
        self.section = LayerOptionsSection(self.definitions, self.no_children)

        # Options saved by the section, as the plugin does
        self.saved = []
        self.section.connect(self.saved.append)


@pytest.fixture()
def panel() -> Panel:
    """Widgets of some layer options, with their section.

    :return: The panel.
    """
    return Panel()


def test_bindings(panel: Panel):
    """Only options with a value widget are in the section, with the tooltip of the definition."""
    assert sorted(panel.section.bindings.keys()) == sorted(
        [
            "title",
            "abstract",
            "popup",
            "popupSource",
            "popupMaxFeatures",
            "children_lizmap_features_table",
            "popupDisplayChildren",
            "group_visibility",
            "singleTile",
            "cached",
        ]
    )
    assert panel.popup_max_features.toolTip() == "Maximum"


def test_load_without_signal(panel: Panel):
    """Loading a configuration displays it, without saving anything."""
    config = LayerConfig(
        title="Title",
        abstract="Abstract",
        popup=True,
        popupSource="qgis",
        popupMaxFeatures=25,
        group_visibility=["admins", "users"],
        singleTile=False,
        cached=True,
    )
    changed = panel.section.load(config)

    assert changed == []
    assert panel.saved == []

    assert panel.title.text() == "Title"
    assert panel.abstract.toPlainText() == "Abstract"
    assert panel.popup.isChecked()
    assert panel.popup_source.currentData() == "qgis"
    assert panel.popup_max_features.value() == 25
    assert panel.group_visibility.text() == "admins,users"
    assert not panel.single_tile.isChecked()
    assert panel.cached.isChecked()

    # Saving gives the same configuration
    assert panel.section.save(LayerConfig()) == config


def test_load_rules(panel: Panel):
    """The rules between options are applied when loading, an unchecked option must be saved."""
    changed = panel.section.load(LayerConfig(popup=False, singleTile=True, cached=True))

    # The popup frame is disabled
    assert not panel.popup_frame.isEnabled()

    # The server cache is not possible with a single tile
    assert changed == ["cached"]
    assert not panel.cached.isEnabled()
    assert not panel.cached.isChecked()
    assert not panel.server_frame.isEnabled()

    # Nothing saved by the signals
    assert panel.saved == []


def test_user_changes(panel: Panel):
    """A change by the user is saved, then the rules are applied."""
    panel.section.load(LayerConfig(singleTile=False, cached=True))

    panel.popup.setChecked(True)
    assert panel.saved == ["popup"]
    assert panel.popup_frame.isEnabled()

    # Checking the single tile unchecks the server cache, saved too
    panel.saved.clear()
    panel.single_tile.setChecked(True)
    assert panel.saved == ["singleTile", "cached"]
    assert not panel.cached.isEnabled()
    assert not panel.section.value("cached")

    # Values with the type of the option
    panel.group_visibility.setText(" admins , users ")
    assert panel.section.value("group_visibility") == ["admins", "users"]
    panel.popup_source.setCurrentIndex(panel.popup_source.findData("form"))
    assert panel.section.value("popupSource") == "form"

    # Saving only some options
    config = panel.section.save(LayerConfig(), ["popup", "popupSource"])
    assert config.popup is True
    assert config.popupSource == "form"
    assert config.singleTile is True
    assert config.group_visibility == []


def test_relation_radios(panel: Panel):
    """The relation radio buttons are reset for each loaded configuration."""
    panel.section.load(LayerConfig(children_lizmap_features_table=True))
    assert panel.children_table.isChecked()

    # Qt refuses to uncheck an auto-exclusive radio button, the "No children" one is checked instead
    panel.section.load(LayerConfig())
    assert panel.no_children.isChecked()
    assert not panel.children_table.isChecked()
    assert not panel.children_popup.isChecked()

    panel.section.load(LayerConfig(popupDisplayChildren=True))
    assert panel.children_popup.isChecked()
    assert panel.saved == []

    # Clicking "No children" saves both options
    panel.no_children.setChecked(True)
    assert panel.saved == ["popupDisplayChildren"]
    assert not panel.section.value("popupDisplayChildren")


def test_set_enabled(panel: Panel):
    """All widgets can be disabled, except some."""
    panel.section.set_enabled(False, excluded=("title",))
    assert panel.title.isEnabled()
    assert not panel.popup.isEnabled()
    assert not panel.abstract.isEnabled()
