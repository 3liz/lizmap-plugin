"""Editable combobox to choose the panel opened at startup at a location of the interface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QComboBox, QWidget

if TYPE_CHECKING:
    from collections.abc import Callable

    from qgis.PyQt.QtGui import QIcon, QStandardItemModel

__copyright__ = "Copyright 2026, 3Liz"
__license__ = "GPL version 3"
__email__ = "info@3liz.org"


@dataclass(frozen=True)
class ComboItem:
    """An item of the combobox.

    :param label: The label displayed.
    :param value: The value: None for the default behaviour, an empty string to keep the location closed,
        or a panel ID.
    :param icon: The icon, if any.
    :param tooltip: The tooltip, if any.
    :param enabled: False if the panel is not configured in the project. It is displayed, but cannot be chosen.
    """

    label: str
    value: str | None
    icon: QIcon | None = None
    tooltip: str | None = None
    enabled: bool = True


class StartupPanelComboBox(QComboBox):
    """Editable combobox to choose the panel opened at startup at a location of the interface.

    The value is None for the default behaviour of Lizmap Web Client, an empty string to keep the location
    closed, or a panel ID. The ID of a panel which is not in the list, added by a module or a script,
    can be typed.

    The items are given by a function, called again each time the list is displayed,
    because they depend on the tools configured in the other panels of the plugin.
    """

    def __init__(self, parent: QWidget | None = None):
        """Constructor.

        :param parent: The parent widget.
        """
        super().__init__(parent)
        self.setEditable(True)
        # A typed panel ID is a value, not a new item of the list
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._items_provider: Callable[[], list[ComboItem]] | None = None

    def set_items_provider(self, provider: Callable[[], list[ComboItem]]):
        """Set the function giving the items of the list, then fill the list.

        :param provider: The function returning the items.
        """
        self._items_provider = provider
        self.refresh()

    def refresh(self):
        """Fill the list again with the items given by the function, keeping the current value."""
        if self._items_provider is None:
            return

        value = self.value()
        self.clear()

        # The model of a QComboBox is a QStandardItemModel, to disable some items
        model = cast("QStandardItemModel", self.model())
        for item in self._items_provider():
            if item.icon:
                self.addItem(item.icon, item.label, item.value)
            else:
                self.addItem(item.label, item.value)
            index = self.count() - 1
            if item.tooltip:
                self.setItemData(index, item.tooltip, Qt.ItemDataRole.ToolTipRole)
            if not item.enabled:
                model.item(index).setEnabled(False)

        self.set_value(value)

    def showPopup(self):
        """Display the list, with the items given by the function at this time."""
        self.refresh()
        super().showPopup()

    def value(self) -> str | None:
        """The value of the combobox.

        :return: None for the default behaviour, an empty string to keep the location closed, or a panel ID,
            chosen in the list or typed.
        """
        text = self.currentText().strip()
        if not text:
            # The text has been removed: default behaviour
            return None

        # An item of the list, or a typed panel ID
        index = self.findText(text)
        if index >= 0:
            return self.itemData(index)
        return text

    def set_value(self, value: str | None):
        """Set the value of the combobox.

        :param value: None for the default behaviour, an empty string to keep the location closed,
            or a panel ID. A panel ID which is not in the list is displayed as typed text.
        """
        for index in range(self.count()):
            if self.itemData(index) == value:
                self.setCurrentIndex(index)
                return

        # Not in the list: a panel ID added by a module or a script, or a tool not in this location anymore
        self.setCurrentIndex(-1)
        self.setEditText(value or "")
