"""Test the panels opened at startup in Lizmap Web Client."""

from pathlib import Path

import pytest

from qgis.core import QgsProject
from qgis.testing.mocked import get_iface

from lizmap.definitions.definitions import LwcVersions
from lizmap.definitions.startup_panels import (
    PanelLocation,
    startup_panels,
    startup_panels_at,
)
from lizmap.plugin import Lizmap
from lizmap.widgets.startup_panel_combobox import StartupPanelComboBox

# The options written by the plugin
STARTUP_OPTIONS = ("startupDock", "startupMiniDock", "startupRightDock", "startupBottomDock", "hideLegend")


@pytest.fixture(scope="module")
def lizmap(data: Path) -> Lizmap:
    """A single plugin instance for all the tests of the module, with the "print" test project.

    Creating many plugin dialogs in the same test session can crash the web views they contain.
    The tables are not loaded in tests: they are empty, so the tools using them are not configured.

    :param data: The "tests/data" folder.
    :return: The plugin instance.
    """
    project = QgsProject.instance()
    project.clear()
    assert project.read(str(data.joinpath("print.qgs")))
    lizmap = Lizmap(get_iface(), lwc_version=LwcVersions.latest())
    lizmap.read_cfg_file(skip_tables=True)
    return lizmap


def panel_ids(combo: StartupPanelComboBox) -> list:
    """The values of the items of a list, after its refresh.

    :param combo: The list.
    :return: The values: None for the default behaviour, an empty string for no panel, or the panel IDs.
    """
    combo.refresh()
    return [combo.itemData(index) for index in range(combo.count())]


def disabled_ids(combo: StartupPanelComboBox) -> list[str]:
    """The panel IDs of the disabled items of a list, after its refresh.

    :param combo: The list.
    :return: The panel IDs of the tools not configured in the project.
    """
    combo.refresh()
    model = combo.model()
    return [combo.itemData(index) for index in range(combo.count()) if not model.item(index).isEnabled()]


def write_options(lizmap: Lizmap, lwc_version: LwcVersions = LwcVersions.latest()) -> dict:
    """Write the configuration, and return the options about the panels opened at startup.

    :param lizmap: The plugin instance.
    :param lwc_version: The Lizmap Web Client target version.
    :return: The options written, among the startup options and "hideLegend".
    """
    output = lizmap.project_config_file(lwc_version, with_gui=False, check_server=False, ignore_error=True)
    assert output is not None
    return {key: value for key, value in output["options"].items() if key in STARTUP_OPTIONS}


def test_panels_at_locations():
    """The panels at each location depend on the location options of some tools."""
    # The IDs are unique
    ids = [panel.panel_id for panel in startup_panels()]
    assert len(ids) == len(set(ids))

    # Default locations of the tools: the left panel
    options = {}
    left = [panel.panel_id for panel in startup_panels_at(PanelLocation.Dock, options)]
    assert left == [
        "switcher",
        "metadata",
        "projects",
        "edition",
        "filter",
        "dataviz",
        "popupcontent",
        "panoramax",
    ]
    assert [panel.panel_id for panel in startup_panels_at(PanelLocation.RightDock, options)] == ["atlas"]
    assert [panel.panel_id for panel in startup_panels_at(PanelLocation.BottomDock, options)] == [
        "attributeLayers"
    ]
    mini = [panel.panel_id for panel in startup_panels_at(PanelLocation.MiniDock, options)]
    assert mini[0:2] == ["selectiontool", "locate"]
    assert "dataviz" not in mini

    # Tools moved by their options, the Panoramax tool uses other names
    options = {
        "datavizLocation": "right-dock",
        "popupLocation": "minidock",
        "panoramaxLocation": "bottom-dock",
    }
    assert "dataviz" in [panel.panel_id for panel in startup_panels_at(PanelLocation.RightDock, options)]
    assert "popupcontent" in [panel.panel_id for panel in startup_panels_at(PanelLocation.MiniDock, options)]
    assert "panoramax" in [panel.panel_id for panel in startup_panels_at(PanelLocation.BottomDock, options)]
    left = [panel.panel_id for panel in startup_panels_at(PanelLocation.Dock, options)]
    assert not {"dataviz", "popupcontent", "panoramax"} & set(left)

    # The popup in the map is not a panel
    options = {"popupLocation": "map"}
    for location in PanelLocation:
        assert "popupcontent" not in [panel.panel_id for panel in startup_panels_at(location, options)]


def test_lists(lizmap: Lizmap):
    """The lists contain the default behaviour, no panel if it is not the default, then the panels."""
    dlg = lizmap.dlg

    # Left panel: the layers panel is the default one, the dataviz is in the right panel in the project
    assert panel_ids(dlg.combo_startup_dock) == [
        None,
        "",
        "metadata",
        "projects",
        "edition",
        "filter",
        "popupcontent",
        "panoramax",
    ]
    assert dlg.combo_startup_dock.itemText(0) == "Layers (default)"

    # Mini panel: the locate panel is the default one
    ids = panel_ids(dlg.combo_startup_mini_dock)
    assert ids[0:3] == [None, "", "selectiontool"]
    assert "locate" not in ids

    # Right and bottom panels: no panel by default
    assert panel_ids(dlg.combo_startup_right_dock) == [None, "atlas", "dataviz"]
    assert dlg.combo_startup_right_dock.itemText(0) == "None (default)"
    assert panel_ids(dlg.combo_startup_bottom_dock) == [None, "attributeLayers"]

    # The lists follow the location of the popup
    index = dlg.liPopupContainer.findText("bottomdock")
    dlg.liPopupContainer.setCurrentIndex(index)
    assert panel_ids(dlg.combo_startup_bottom_dock) == [None, "attributeLayers", "popupcontent"]
    assert "popupcontent" not in panel_ids(dlg.combo_startup_dock)
    dlg.liPopupContainer.setCurrentIndex(dlg.liPopupContainer.findText("dock"))


def test_tools_not_configured(lizmap: Lizmap):
    """A tool not configured in the project is displayed, but disabled."""
    dlg = lizmap.dlg

    # The tables are empty in tests
    assert disabled_ids(dlg.combo_startup_right_dock) == ["atlas", "dataviz"]
    assert "measure" in disabled_ids(dlg.combo_startup_mini_dock)
    assert "permaLink" not in disabled_ids(dlg.combo_startup_mini_dock)

    # The atlas is configured
    dlg.table_atlas.setRowCount(1)
    assert disabled_ids(dlg.combo_startup_right_dock) == ["dataviz"]
    dlg.table_atlas.setRowCount(0)

    # The measure tool is enabled
    dlg.cbActivateMeasure.setChecked(True)
    assert "measure" not in disabled_ids(dlg.combo_startup_mini_dock)
    dlg.cbActivateMeasure.setChecked(False)


def test_typed_values(lizmap: Lizmap):
    """The value is chosen in the list, or typed: the label of an item, or a panel ID."""
    combo = lizmap.dlg.combo_startup_dock
    combo.refresh()

    combo.setCurrentIndex(combo.findData("filter"))
    assert combo.value() == "filter"

    combo.setEditText("Filter data with a form")
    assert combo.value() == "filter"

    # A panel added by a module
    combo.setEditText(" cadastre ")
    assert combo.value() == "cadastre"

    # Kept after a refresh
    combo.refresh()
    assert combo.value() == "cadastre"
    assert combo.currentText() == "cadastre"

    combo.setEditText("None")
    assert combo.value() == ""

    # Removed text: default behaviour
    combo.setEditText("")
    assert combo.value() is None

    combo.set_value(None)


def test_default_options(lizmap: Lizmap):
    """No option is written for the default behaviour."""
    for combo in lizmap.startup_panel_combos().values():
        assert combo.value() is None
    assert write_options(lizmap) == {}


@pytest.mark.parametrize(
    "options, values, written",
    [
        # Default behaviour
        ({}, [None, None, None, None], {}),
        # The layers panel closed before LWC 3.11
        ({"hideLegend": "True"}, ["", None, None, None], {"startupDock": "", "hideLegend": "True"}),
        ({"hideLegend": False}, [None, None, None, None], {}),
        # The default panels
        ({"startupDock": "switcher", "startupMiniDock": "locate"}, [None, None, None, None], {}),
        # Another panel in the left panel replaces "hideLegend", which is still written for older versions
        (
            {"startupDock": "filter", "hideLegend": False},
            ["filter", None, None, None],
            {"startupDock": "filter", "hideLegend": "True"},
        ),
        # The mini panel closed, panels in the other locations, even not configured, or added by a module
        (
            {
                "startupMiniDock": "",
                "startupRightDock": "atlas",
                "startupBottomDock": "cadastre",
            },
            [None, "", "atlas", "cadastre"],
            {
                "startupMiniDock": "",
                "startupRightDock": "atlas",
                "startupBottomDock": "cadastre",
            },
        ),
        # Not a string
        ({"startupDock": None, "startupRightDock": 1}, [None, None, None, None], {}),
    ],
)
def test_read_write_options(lizmap: Lizmap, options: dict, values: list, written: dict):
    """The options read in the CFG file are written again, without the default values.

    :param lizmap: The plugin instance.
    :param options: The options of the CFG file.
    :param values: The values of the lists, for the left, mini, right and bottom panels.
    :param written: The options written in the CFG file.
    """
    lizmap.startup_panels_from_cfg(options)
    assert [combo.value() for combo in lizmap.startup_panel_combos().values()] == values

    # Written for all the target versions
    assert write_options(lizmap) == written
    assert write_options(lizmap, LwcVersions.oldest()) == written

    # Back to the default behaviour
    lizmap.startup_panels_from_cfg({})
