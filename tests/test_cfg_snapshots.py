"""Snapshot tests of the Lizmap configuration file written by the plugin.

Each test project is read with its CFG file, without any action in the dialog, then the
configuration is written for several Lizmap Web Client versions. The result is compared to the
expected file stored in "tests/data/cfg_snapshots". These tests protect the CFG content during the
refactoring of the "Layers" panel: any change in the written CFG must be intended.

The table managers (attribute table, dataviz, etc.) are not loaded in tests, so they are not covered.

To create or update the expected files after an intended change, run the tests with the environment
variable LIZMAP_UPDATE_CFG_SNAPSHOTS=1, then check the diff of the expected files.
"""

import json
import os

from pathlib import Path

import pytest

from qgis.core import QgsProject
from qgis.testing.mocked import get_iface

from lizmap.definitions.definitions import LwcVersions
from lizmap.plugin import Lizmap

# Test projects in "tests/data", each one with its CFG file
PROJECTS = (
    "3857_project_lwc_3_6",
    "dataviz_drag_drop",
    "layer_options",
    "legend_image_option",
    "lizmap_3_3",
    "print",
    "rule_key_duplicated",
)

# Target versions where the written layer options change
VERSIONS = (
    LwcVersions.Lizmap_3_5,
    LwcVersions.Lizmap_3_6,
    LwcVersions.Lizmap_3_7,
    LwcVersions.latest(),
)

UPDATE_SNAPSHOTS = os.getenv("LIZMAP_UPDATE_CFG_SNAPSHOTS", "") == "1"

# Known differences when a CFG written by the plugin is read and written again,
# as (project, layer, key). They are bugs of the current code, to fix during the refactoring.
KNOWN_ROUND_TRIP_DIFFERENCES = (
    # A negative value is removed from the CFG, then the default value 300 is written the next time
    ("layer_options", "raster", "clientCacheExpiration"),
    # The toggle of a layer which is not an external WMS is written "False", then removed the next time
    ("layer_options", "tabular", "externalWmsToggle"),
)


def read_project(data: Path, name: str, lwc_version: LwcVersions) -> Lizmap:
    """Read a test project and its CFG file in a new plugin instance.

    :param data: The "tests/data" folder.
    :param name: The project name, without the ".qgs" extension.
    :param lwc_version: The Lizmap Web Client target version.
    :return: The plugin instance, with the CFG file loaded.
    """
    project = QgsProject.instance()
    project.clear()
    assert project.read(str(data.joinpath(f"{name}.qgs")))

    lizmap = Lizmap(get_iface(), lwc_version=lwc_version)
    lizmap.read_cfg_file(skip_tables=True)
    return lizmap


def write_config(lizmap: Lizmap, lwc_version: LwcVersions) -> dict:
    """Write the configuration of the plugin instance, without any dialog.

    :param lizmap: The plugin instance.
    :param lwc_version: The Lizmap Web Client target version.
    :return: The CFG content, without the values depending on the test environment.
    """
    output = lizmap.project_config_file(lwc_version, with_gui=False, check_server=False, ignore_error=True)
    assert output is not None
    return normalize(output)


def normalize(config: dict) -> dict:
    """Remove the values depending on the test environment from a CFG content.

    The QGIS and plugin versions, the loading time and the PROJ string vary
    with the Docker image running the tests.

    :param config: The CFG content, modified in place.
    :return: The same CFG content.
    """
    # Versions of QGIS and of the plugin
    for key in ("qgis_desktop_version", "lizmap_plugin_version", "lizmap_plugin_version_str"):
        config["metadata"].pop(key, None)

    # Loading time of the project
    config.pop("debug", None)

    # The PROJ string depends on the PROJ version
    config["options"].get("projection", {}).pop("proj4", None)
    return config


def snapshot_path(data: Path, name: str, lwc_version: LwcVersions) -> Path:
    """Path of the expected CFG file for a project and a target version.

    :param data: The "tests/data" folder.
    :param name: The project name.
    :param lwc_version: The Lizmap Web Client target version.
    :return: The path of the JSON file.
    """
    return data.joinpath("cfg_snapshots", name, f"lwc_{lwc_version.value}.json")


@pytest.mark.parametrize("lwc_version", VERSIONS, ids=lambda v: f"lwc_{v.value}")
@pytest.mark.parametrize("name", PROJECTS)
def test_cfg_snapshot(data: Path, name: str, lwc_version: LwcVersions):
    """The CFG written after reading a project must be the expected one.

    :param data: The "tests/data" folder.
    :param name: The project name.
    :param lwc_version: The Lizmap Web Client target version.
    """
    output = write_config(read_project(data, name, lwc_version), lwc_version)
    expected_file = snapshot_path(data, name, lwc_version)

    # Write the expected file, sorted to get readable diffs
    if UPDATE_SNAPSHOTS:
        expected_file.parent.mkdir(parents=True, exist_ok=True)
        expected_file.write_text(json.dumps(output, indent=4, sort_keys=True) + "\n", encoding="utf-8")

    assert expected_file.exists(), (
        f"Missing expected file {expected_file}, run the tests with LIZMAP_UPDATE_CFG_SNAPSHOTS=1"
    )
    expected = json.loads(expected_file.read_text(encoding="utf-8"))
    assert output == expected


@pytest.mark.parametrize("name", PROJECTS)
def test_cfg_round_trip(data: Path, tmp_path: Path, name: str):
    """Reading a CFG written by the plugin and writing it again must not change it.

    :param data: The "tests/data" folder.
    :param tmp_path: A temporary folder, for the CFG written the first time.
    :param name: The project name.
    """
    lwc_version = LwcVersions.latest()
    first = write_config(read_project(data, name, lwc_version), lwc_version)

    # Save the first CFG in another folder, then move the project there, the layers are already loaded.
    # The CFG must exist before the move, otherwise the plugin asks to copy the previous CFG.
    tmp_path.joinpath(f"{name}.qgs.cfg").write_text(json.dumps(first), encoding="utf-8")
    QgsProject.instance().setFileName(str(tmp_path.joinpath(f"{name}.qgs")))

    # Read it in a new plugin instance, then write it again
    lizmap = Lizmap(get_iface(), lwc_version=lwc_version)
    lizmap.read_cfg_file(skip_tables=True)
    second = write_config(lizmap, lwc_version)

    # Compare without the known differences, but check they still exist,
    # so the list is updated when one of them is fixed
    for project_name, layer, key in KNOWN_ROUND_TRIP_DIFFERENCES:
        if project_name != name:
            continue
        first_value = first["layers"][layer].pop(key, None)
        second_value = second["layers"][layer].pop(key, None)
        assert first_value != second_value, f"{layer}.{key} is fixed, remove it from the known differences"

    assert second == first
