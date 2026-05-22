"""Tests of the typed model of the layer options, without any dialog."""

from dataclasses import dataclass, fields

from lizmap.config.layer_config import LayerConfig, option
from lizmap.config.layer_options import layerOptionDefinitions
from lizmap.definitions.definitions import LwcVersions


def test_same_defaults_as_definitions():
    """The default values must be the ones of the layer option definitions, used by the UI."""
    config = LayerConfig()
    names = [f.name for f in fields(LayerConfig)]

    # All options are in the model, except the frames which are only used in the UI
    expected = [key for key, item in layerOptionDefinitions.items() if item["wType"] != "frame"]
    assert names == expected

    for name in names:
        assert getattr(config, name) == layerOptionDefinitions[name]["default"], name


def test_read_booleans():
    """Booleans are read from the legacy strings or from JSON booleans."""
    config = LayerConfig().updated_from_cfg(
        {
            "popup": "True",
            "toggled": "False",
            "children_lizmap_features_table": True,
            "singleTile": "",
        }
    )
    assert config.popup is True
    assert config.toggled is False
    assert config.children_lizmap_features_table is True
    # An empty string is read as False
    assert config.singleTile is False


def test_read_ignored_values():
    """Empty, invalid or unknown values keep the current value."""
    base = LayerConfig(link="https://example.com", popupMaxFeatures=5)
    config = base.updated_from_cfg(
        {
            "link": "",
            "popupMaxFeatures": "not a number",
            "popupSource": "unknown",
            "imageFormat": "image/gif",
            "unknown_key": "value",
        }
    )
    assert config.link == "https://example.com"
    assert config.popupMaxFeatures == 5
    assert config.popupSource == "auto"
    assert config.imageFormat == "image/png"

    # The current configuration is not modified
    assert base.popupMaxFeatures == 5


def test_read_values():
    """Values are cast to the type of the option."""
    config = LayerConfig().updated_from_cfg(
        {
            "popupMaxFeatures": "15",
            "popupSource": "qgis",
            "group_visibility": "admins, users",
            "metatileSize": "5,5",
        }
    )
    assert config.popupMaxFeatures == 15
    assert config.popupSource == "qgis"
    # A string is split on commas, Lizmap Web Client needs a list
    assert config.group_visibility == ["admins", "users"]
    assert config.metatileSize == "5,5"

    # A list is read as a list
    config = LayerConfig().updated_from_cfg({"group_visibility": ["admins", "users"]})
    assert config.group_visibility == ["admins", "users"]


def test_read_popup_template():
    """The popup template is read, even if empty."""
    config = LayerConfig(popupTemplate="<p>Old</p>").updated_from_cfg({"popupTemplate": ""})
    assert config.popupTemplate == ""


def test_read_scales():
    """The scales come from the QGIS layer, they are never read from the CFG file."""
    config = LayerConfig(minScale=10, maxScale=1000).updated_from_cfg({"minScale": 1, "maxScale": 50})
    assert config.minScale == 10
    assert config.maxScale == 1000


def test_read_metadata():
    """The title and the abstract from the QGIS layer properties have the priority."""
    base = LayerConfig(title="QGIS title", abstract="QGIS abstract", link="QGIS link")
    data = {"title": "CFG title", "abstract": "CFG abstract", "link": "CFG link"}

    config = base.updated_from_cfg(data, keep_metadata=True)
    assert config.title == "QGIS title"
    assert config.abstract == "QGIS abstract"
    # The link is not a metadata
    assert config.link == "CFG link"

    config = base.updated_from_cfg(data)
    assert config.title == "CFG title"
    assert config.abstract == "CFG abstract"


def test_read_legacy_legend():
    """The legacy boolean "noLegendImage" has the priority over "legend_image_option"."""
    config = LayerConfig().updated_from_cfg(
        {"noLegendImage": "True", "legend_image_option": "expand_at_startup"}
    )
    assert config.legend_image_option == "disabled"

    config = LayerConfig().updated_from_cfg({"noLegendImage": "False"})
    assert config.legend_image_option == "hide_at_startup"


def test_from_dict():
    """Values from the UI are cast to the type of each option."""
    config = LayerConfig.from_dict(
        {
            "popup": "True",
            "popupMaxFeatures": "8",
            "minScale": 500.0,
            "maxScale": "not a number",
            "legend_image_option": ("disabled", "Label", "Tooltip", "Icon"),
            "title": 42,
            "group_visibility": "",
            "name": "not an option",
        }
    )
    assert config.popup is True
    assert config.popupMaxFeatures == 8
    assert config.minScale == 500
    # Same fallback as before the typed model
    assert config.maxScale == 1
    assert config.legend_image_option == "disabled"
    assert config.title == "42"
    assert config.group_visibility == []

    # Round trip with the dictionary
    assert LayerConfig.from_dict(config.to_dict()) == config


def test_write_types():
    """Booleans are written with the legacy strings, except a few ones."""
    cfg = LayerConfig(popup=True, group_visibility=["admins"]).to_cfg(LwcVersions.latest())
    assert cfg["popup"] == "True"
    assert cfg["toggled"] == "True"
    assert cfg["children_lizmap_features_table"] is False
    assert cfg["popup_allow_download"] is True
    assert cfg["popupMaxFeatures"] == 10
    assert cfg["group_visibility"] == ["admins"]


def test_write_removed_options():
    """Some options are not written when they are not used."""
    cfg = LayerConfig().to_cfg(LwcVersions.latest())
    for key in (
        "metatileSize",
        "cacheExpiration",
        "externalWmsToggle",
        "sourceRepository",
        "sourceProject",
    ):
        assert key not in cfg, key
    assert cfg["clientCacheExpiration"] == 300

    cfg = LayerConfig(
        metatileSize="5,5",
        cached=True,
        cacheExpiration=10,
        clientCacheExpiration=-1,
        externalWmsToggle=True,
        sourceRepository="repository",
        sourceProject="project",
    ).to_cfg(LwcVersions.latest())
    assert cfg["metatileSize"] == "5,5"
    assert cfg["cacheExpiration"] == 10
    assert "clientCacheExpiration" not in cfg
    assert cfg["externalWmsToggle"] == "True"
    assert cfg["sourceRepository"] == "repository"
    assert cfg["sourceProject"] == "project"

    # Both are needed for an embedded layer
    cfg = LayerConfig(sourceProject="project").to_cfg(LwcVersions.latest())
    assert "sourceProject" not in cfg


def test_write_popup_source():
    """A Lizmap HTML popup without any template is written as an automatic popup."""
    cfg = LayerConfig(popup=True, popupSource="lizmap").to_cfg(LwcVersions.latest())
    assert cfg["popupSource"] == "auto"

    cfg = LayerConfig(popup=True, popupSource="lizmap", popupTemplate="<p></p>").to_cfg(LwcVersions.latest())
    assert cfg["popupSource"] == "lizmap"

    # The popup is not enabled
    cfg = LayerConfig(popupSource="lizmap").to_cfg(LwcVersions.latest())
    assert cfg["popupSource"] == "lizmap"


def test_write_exclude_from_single_wms():
    """The exclusion from the single WMS is only written since Lizmap Web Client 3.11."""
    config = LayerConfig(excludeFromSingleWMS=True)
    assert "excludeFromSingleWMS" not in config.to_cfg(LwcVersions.Lizmap_3_10)
    assert config.to_cfg(LwcVersions.Lizmap_3_11)["excludeFromSingleWMS"] == "True"


def test_write_version_range():
    """An option can be written only for a range of Lizmap Web Client target versions."""

    @dataclass
    class VersionedConfig(LayerConfig):
        """Configuration with options depending on the target version."""

        new_option: bool = option(False, proper_boolean=True, min_version=LwcVersions.Lizmap_3_10)
        old_option: bool = option(False, proper_boolean=True, max_version=LwcVersions.Lizmap_3_8)

    config = VersionedConfig()

    cfg = config.to_cfg(LwcVersions.Lizmap_3_8)
    assert "new_option" not in cfg
    assert "old_option" in cfg

    cfg = config.to_cfg(LwcVersions.Lizmap_3_10)
    assert "new_option" in cfg
    assert "old_option" not in cfg

    cfg = config.to_cfg(LwcVersions.Lizmap_3_9)
    assert "new_option" not in cfg
    assert "old_option" not in cfg
