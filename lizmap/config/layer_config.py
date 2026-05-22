"""Typed model of the options of a layer or a group, as written in the CFG file."""

import re

from dataclasses import (
    Field,
    asdict,
    dataclass,
    field,
    fields,
    replace,
)
from typing import Any, get_origin

from lizmap.definitions.definitions import LwcVersions
from lizmap.toolbelt.convert import ambiguous_to_bool, as_boolean

from .layer_options import layerOptionDefinitions


def option(default: Any, **metadata) -> Any:
    """Declare an option of the layer configuration.

    :param default: The default value, not a mutable one.
    :param metadata: How to read and write the option in the CFG file:

        * "read": False if the value is never read from the CFG file, True by default.
        * "qgis_metadata": True if a value from the QGIS layer properties has the priority on the CFG file.
        * "proper_boolean": True to write a JSON boolean, instead of the string "True" or "False".
        * "min_version", "max_version": the range of Lizmap Web Client target versions writing the option.

    :return: The dataclass field.
    """
    return field(default=default, metadata=metadata)


def _kind(option_field: Field) -> Any:
    """The Python type of an option, without the type of the items for a list.

    :param option_field: The dataclass field of the option.
    :return: bool, int, str or list.
    """
    return get_origin(option_field.type) or option_field.type


def _choices(name: str) -> tuple[str, ...]:
    """The allowed values of an option displayed in a combobox.

    :param name: The option name.
    :return: The allowed values, empty if the option is not a combobox.
    """
    definition: dict = layerOptionDefinitions.get(name, {})  # type: ignore[assignment]
    return tuple(item[0] for item in definition.get("list", ()))


def _coerce(option_field: Field, value: Any) -> Any:
    """Cast a value to the type of an option.

    :param option_field: The dataclass field of the option.
    :param value: The value, from the UI or the CFG file.
    :return: The value with the type of the option.
    """
    kind = _kind(option_field)
    if kind is bool:
        return as_boolean(value)

    if kind is int:
        try:
            return int(value)
        except (TypeError, ValueError):
            # Same fallback as before the typed model
            return 1

    if kind is list:
        if isinstance(value, (list, tuple)):
            return [str(item) for item in value]
        # A string is split on commas, as in the UI. Lizmap Web Client needs a list.
        return [item.strip() for item in str(value).split(",")] if value else []

    # A combobox value can be stored with its label, tooltip and icon
    if isinstance(value, tuple):
        value = value[0]
    return str(value)


def _in_version_range(option_field: Field, lwc_version: LwcVersions) -> bool:
    """If an option is written for a Lizmap Web Client target version.

    :param option_field: The dataclass field of the option.
    :param lwc_version: The Lizmap Web Client target version.
    :return: False if the option is not supported by this version.
    """
    min_version = option_field.metadata.get("min_version")
    if min_version and lwc_version < min_version:
        return False

    max_version = option_field.metadata.get("max_version")
    return not (max_version and lwc_version > max_version)


@dataclass
class LayerConfig:
    """Options of a layer or a group, as written in the CFG file.

    The attribute names are the keys of the CFG file. The rules to read and write them are the ones
    of the plugin before this model: any change in the written CFG file must be intended.

    The values depending on the QGIS layer (extent, CRS, styles, external WMS access, etc.)
    are not included, they are computed when the CFG file is written.
    """

    title: str = option("", qgis_metadata=True)
    abstract: str = option("", qgis_metadata=True)
    link: str = option("")
    # The scales come from the layer properties, they are never read from the CFG file
    minScale: int = option(1, read=False)
    maxScale: int = option(1000000000000, read=False)
    toggled: bool = option(True)
    popup: bool = option(False)
    popupSource: str = option("auto")
    popupTemplate: str = option("")
    popupMaxFeatures: int = option(10)
    children_lizmap_features_table: bool = option(False, proper_boolean=True)
    popupDisplayChildren: bool = option(False)
    popup_allow_download: bool = option(True, proper_boolean=True)
    legend_image_option: str = option("hide_at_startup")
    groupAsLayer: bool = option(False)
    baseLayer: bool = option(False)
    displayInLegend: bool = option(True)
    group_visibility: list[str] = field(default_factory=list)
    singleTile: bool = option(True)
    imageFormat: str = option("image/png")
    cached: bool = option(False)
    cacheExpiration: int = option(0)
    metatileSize: str = option("")
    clientCacheExpiration: int = option(300)
    externalWmsToggle: bool = option(False)
    excludeFromSingleWMS: bool = option(False, min_version=LwcVersions.Lizmap_3_11)
    sourceRepository: str = option("")
    sourceProject: str = option("")

    @classmethod
    def from_dict(cls, values: dict) -> "LayerConfig":
        """Create the configuration from a dictionary, the values are cast to the type of each option.

        :param values: The values, other keys are ignored.
        :return: The configuration, with the default value for a missing option.
        """
        return cls(**{f.name: _coerce(f, values[f.name]) for f in fields(cls) if f.name in values})

    def to_dict(self) -> dict:
        """The values of all options, without any rule of the CFG file.

        :return: The values, by option name.
        """
        return asdict(self)

    def updated_from_cfg(self, data: dict, keep_metadata: bool = False) -> "LayerConfig":
        """Read the options of a layer or a group from the CFG file.

        A value missing or not valid in the CFG file keeps the current value.

        :param data: The layer or group from the "layers" section of the CFG file.
        :param keep_metadata: True to keep the title and the abstract from the QGIS layer properties.
        :return: A new configuration, the current one is not modified.
        """
        config = replace(self)
        for option_field in fields(self):
            name = option_field.name
            if not option_field.metadata.get("read", True) or name not in data:
                continue

            value = data[name]
            kind = _kind(option_field)

            # A boolean is always read
            if kind is bool:
                setattr(config, name, as_boolean(value))
                continue

            # An empty value is ignored, except for the popup template
            if value == "" and name != "popupTemplate":
                continue

            if kind is int:
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    continue
            elif kind is list:
                value = _coerce(option_field, value)
            else:
                if keep_metadata and option_field.metadata.get("qgis_metadata"):
                    continue
                choices = _choices(name)
                if choices and value not in choices:
                    continue
                value = str(value)

            setattr(config, name, value)

        # CFG written for LWC 3.5 and before: the legend image was a boolean "noLegendImage".
        # It has the priority over "legend_image_option", as before.
        if "noLegendImage" in data:
            no_legend_image = ambiguous_to_bool(data["noLegendImage"])
            config.legend_image_option = "disabled" if no_legend_image else "hide_at_startup"

        return config

    def to_cfg(self, lwc_version: LwcVersions) -> dict:
        """Write the options of a layer or a group for the CFG file.

        :param lwc_version: The Lizmap Web Client target version.
        :return: The options, with the types expected in the CFG file.
        """
        cfg = {}
        for option_field in fields(self):
            if not _in_version_range(option_field, lwc_version):
                continue

            value = getattr(self, option_field.name)
            if _kind(option_field) is bool and not option_field.metadata.get("proper_boolean"):
                # Legacy format of booleans
                value = str(value)
            elif isinstance(value, list):
                value = list(value)
            cfg[option_field.name] = value

        # Remove the metatile size if it is not valid
        if not re.match(r"\d,\d", self.metatileSize):
            cfg.pop("metatileSize", None)

        # Remove the server cache expiration if the server cache is not enabled
        if not self.cached:
            cfg.pop("cacheExpiration", None)

        # Remove the client cache expiration if it is negative
        if self.clientCacheExpiration < 0:
            cfg.pop("clientCacheExpiration", None)

        # Remove the external WMS toggle if it is not enabled
        if not self.externalWmsToggle:
            cfg.pop("externalWmsToggle", None)

        # Remove the source of an embedded layer if it is not complete
        if not self.sourceRepository or not self.sourceProject:
            cfg.pop("sourceRepository", None)
            cfg.pop("sourceProject", None)

        # A Lizmap HTML popup without any template is an automatic popup
        if "popupSource" in cfg and self.popup and self.popupSource == "lizmap" and not self.popupTemplate:
            cfg["popupSource"] = "auto"

        return cfg
