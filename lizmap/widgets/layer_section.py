"""Sections of the "Layers" panel: widgets displaying the options of a layer or a group.

A section loads a typed configuration in its widgets, without emitting any signal, so the values of the
previously selected layer are never saved in the newly selected one. It saves the values of its widgets
in a configuration, and reports each change made by the user.
"""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from typing import Any

from qgis.PyQt.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QWidget,
)

from lizmap.config.layer_config import LayerConfig


class OptionBinding:
    """Link between an option of the layer configuration and its widget."""

    def __init__(self, widget: QWidget):
        """Constructor.

        :param widget: The widget displaying the option.
        """
        self.widget = widget

    def value(self) -> Any:
        """The value displayed in the widget.

        :return: The value, with the type of the option.
        """
        raise NotImplementedError

    def set_value(self, value: Any):
        """Display a value in the widget.

        :param value: The value, with the type of the option.
        """
        raise NotImplementedError

    def connect(self, slot: Callable[[], None]):
        """Call a function when the user changes the value.

        :param slot: The function, without any parameter.
        """
        raise NotImplementedError


class ButtonBinding(OptionBinding):
    """A boolean option in a checkbox or a radio button."""

    widget: QAbstractButton

    def value(self) -> bool:
        """The state of the button.

        :return: True if checked.
        """
        return self.widget.isChecked()

    def set_value(self, value: bool):
        """Check or uncheck the button.

        An auto-exclusive radio button can not be unchecked: another radio button of the group must be checked.

        :param value: True to check.
        """
        self.widget.setChecked(bool(value))

    def connect(self, slot: Callable[[], None]):
        """Call a function when the button is toggled.

        :param slot: The function, without any parameter.
        """
        self.widget.toggled.connect(lambda _: slot())


class SpinBoxBinding(OptionBinding):
    """An integer option in a spinbox."""

    widget: QSpinBox

    def value(self) -> int:
        """The value of the spinbox.

        :return: The integer.
        """
        return self.widget.value()

    def set_value(self, value: int):
        """Set the value of the spinbox.

        :param value: The integer.
        """
        self.widget.setValue(int(value))

    def connect(self, slot: Callable[[], None]):
        """Call a function when the edition is finished.

        :param slot: The function, without any parameter.
        """
        self.widget.editingFinished.connect(slot)


class LineEditBinding(OptionBinding):
    """A string option in a line edit."""

    widget: QLineEdit

    def value(self) -> str:
        """The text of the line edit.

        :return: The text.
        """
        return self.widget.text()

    def set_value(self, value: str):
        """Set the text of the line edit.

        :param value: The text.
        """
        self.widget.setText(str(value))

    def connect(self, slot: Callable[[], None]):
        """Call a function when the edition is finished.

        :param slot: The function, without any parameter.
        """
        self.widget.editingFinished.connect(slot)


class ListLineEditBinding(LineEditBinding):
    """A list of strings in a line edit, separated by commas."""

    def value(self) -> list[str]:  # type: ignore[override]
        """The items written in the line edit.

        :return: The items, without the spaces around them.
        """
        text = self.widget.text()
        return [item.strip() for item in text.split(",")] if text else []

    def set_value(self, value: list[str]):  # type: ignore[override]
        """Write the items in the line edit.

        :param value: The items.
        """
        if isinstance(value, str):
            # Not a list in a CFG file edited by hand
            value = [value]
        self.widget.setText(",".join(value))


class PlainTextBinding(OptionBinding):
    """A string option in a multi-line text edit."""

    widget: QPlainTextEdit

    def value(self) -> str:
        """The text of the text edit.

        :return: The text.
        """
        return self.widget.toPlainText()

    def set_value(self, value: str):
        """Set the text of the text edit.

        :param value: The text.
        """
        self.widget.setPlainText(str(value))

    def connect(self, slot: Callable[[], None]):
        """Call a function when the text is changed.

        :param slot: The function, without any parameter.
        """
        self.widget.textChanged.connect(slot)


class ComboBinding(OptionBinding):
    """A string option in a combobox, the value is the data of the item."""

    widget: QComboBox

    def value(self) -> str:
        """The data of the current item.

        :return: The value.
        """
        return self.widget.currentData()

    def set_value(self, value: str):
        """Select the item having this value as data.

        :param value: The value.
        """
        self.widget.setCurrentIndex(self.widget.findData(value))

    def connect(self, slot: Callable[[], None]):
        """Call a function when the current item is changed.

        :param slot: The function, without any parameter.
        """
        self.widget.currentIndexChanged.connect(lambda _: slot())


def binding_for(definition: dict) -> OptionBinding | None:
    """Create the binding of an option, according to its definition.

    :param definition: The definition of the option, from the layer option definitions, with its widget.
    :return: The binding, None if the option has no widget or is not a value (a frame for instance).
    """
    widget = definition.get("widget")
    if widget is None:
        return None

    widget_type = definition["wType"]
    if widget_type in ("checkbox", "radio"):
        return ButtonBinding(widget)
    if widget_type == "spinbox":
        return SpinBoxBinding(widget)
    if widget_type == "text":
        return ListLineEditBinding(widget) if definition["type"] == "list" else LineEditBinding(widget)
    if widget_type == "textarea":
        return PlainTextBinding(widget)
    if widget_type == "list":
        return ComboBinding(widget)
    return None


class LayerSection:
    """Some options of the layer configuration, with their widgets."""

    def __init__(self, bindings: dict[str, OptionBinding]):
        """Constructor.

        :param bindings: The binding of each option, by option name.
        """
        self.bindings = bindings

    def widgets(self) -> list[QWidget]:
        """All widgets of the section, their signals are blocked while loading a configuration.

        :return: The widgets.
        """
        return [binding.widget for binding in self.bindings.values()]

    @contextmanager
    def signals_blocked(self) -> Iterator[None]:
        """Block the signals of all widgets of the section."""
        widgets = self.widgets()
        previous = [widget.blockSignals(True) for widget in widgets]
        try:
            yield
        finally:
            for widget, blocked in zip(widgets, previous):
                widget.blockSignals(blocked)

    def connect(self, slot: Callable[[str], None]):
        """Call a function each time the user changes an option.

        The rules of the section are applied after the function.

        :param slot: The function, with the name of the option as parameter.
        """
        for name, binding in self.bindings.items():
            binding.connect(partial(self._changed, name, slot))

    def _changed(self, name: str, slot: Callable[[str], None]):
        """An option has been changed by the user.

        :param name: The option name.
        :param slot: The function to call with the option name.
        """
        slot(name)
        # The signals are not blocked: an option changed by a rule is saved with its own signal
        self.apply_rules()

    def load(self, config: LayerConfig) -> list[str]:
        """Display a configuration in the widgets, without emitting any signal.

        :param config: The configuration of the layer or the group.
        :return: The options changed by the rules of the section, the caller must save them.
        """
        with self.signals_blocked():
            self.before_load()
            for name, binding in self.bindings.items():
                binding.set_value(getattr(config, name))
            return self.apply_rules()

    def value(self, name: str) -> Any:
        """The value of an option displayed in its widget.

        :param name: The option name.
        :return: The value.
        """
        return self.bindings[name].value()

    def save(self, config: LayerConfig, names: list[str] | None = None) -> LayerConfig:
        """Save the values of the widgets in a configuration.

        :param config: The configuration of the layer or the group, it is not modified.
        :param names: The options to save, all options of the section by default.
        :return: A new configuration, with the values of the widgets.
        """
        names = list(self.bindings.keys()) if names is None else names
        return replace(config, **{name: self.value(name) for name in names})

    def set_enabled(self, enabled: bool, excluded: tuple[str, ...] = ()):
        """Enable or disable the widgets of the section.

        :param enabled: True to enable.
        :param excluded: Options not modified.
        """
        for name, binding in self.bindings.items():
            if name not in excluded:
                binding.widget.setEnabled(enabled)

    def before_load(self):
        """Reset the widgets before loading a configuration, the signals are blocked."""

    def apply_rules(self) -> list[str]:
        """Apply the rules between the options of the section, for instance to disable a widget.

        :return: The options changed by the rules.
        """
        return []


class LayerOptionsSection(LayerSection):
    """All options of the layer configuration, built from the layer option definitions.

    It will be split into smaller sections, one for each group of the panel.
    """

    def __init__(self, definitions: Mapping[str, Any], no_children_radio: QAbstractButton):
        """Constructor.

        :param definitions: The layer option definitions, with their widgets.
        :param no_children_radio: The radio button checked when the children are not displayed in the popup.
        """
        bindings = {}
        for name, definition in definitions.items():
            binding = binding_for(definition)
            if binding is None:
                continue
            bindings[name] = binding
            if definition.get("tooltip"):
                binding.widget.setToolTip(definition["tooltip"])
        super().__init__(bindings)

        self.definitions = definitions
        self.no_children_radio = no_children_radio

    def widgets(self) -> list[QWidget]:
        """All widgets of the section, including the radio button without any option.

        :return: The widgets.
        """
        return [*super().widgets(), self.no_children_radio]

    def before_load(self):
        """Check the radio button "No children", the next option checked in the group unchecks it.

        The relation radio buttons are auto-exclusive: Qt refuses to uncheck the checked one.
        Without this reset, the option of the previously selected layer stays checked.
        """
        self.no_children_radio.setChecked(True)

    def apply_rules(self) -> list[str]:
        """Enable the children of a checkbox, according to its state. A disabled checkbox is unchecked.

        :return: The children checkboxes unchecked by the rules.
        """
        changed = []
        for name, definition in self.definitions.items():
            children = definition.get("children")
            if not children or name not in self.bindings:
                continue

            checked = self.value(name)
            is_enabled = not checked if definition.get("exclusive", False) else checked
            child = self.definitions[children]
            child["widget"].setEnabled(is_enabled)

            if not is_enabled and children in self.bindings and self.value(children):
                self.bindings[children].set_value(False)
                changed.append(children)
        return changed
