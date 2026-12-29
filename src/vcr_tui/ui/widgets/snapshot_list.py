# Copyright (c) 2026 Kyle King
# SPDX-License-Identifier: MIT
"""Widget listing the named snapshots in a syrupy amber file, one row each."""

from typing import Any

from rich.text import Text
from textual.message import Message
from textual.widgets import OptionList
from textual.widgets.option_list import Option

from vcr_tui.preview.amber import AmberSnapshot, format_snapshot_row
from vcr_tui.ui.widgets.vim_list import VimOptionList


class SnapshotSelected(Message):
    """Posted when the user highlights or picks a snapshot."""

    def __init__(self, snapshot: AmberSnapshot) -> None:
        """Carry the selected snapshot."""
        self.snapshot = snapshot
        super().__init__()


class SnapshotListWidget(VimOptionList):
    """Snapshot rows with display-only substring filtering (case-insensitive, on the row)."""

    def __init__(self, **kwargs: Any) -> None:
        """Set up the empty list with no filter."""
        super().__init__(**kwargs)
        self._snapshots: list[AmberSnapshot] = []
        self._filter: str | None = None

    @property
    def filter(self) -> str | None:
        """The active filter, or None when unfiltered."""
        return self._filter

    def set_snapshots(self, snapshots: list[AmberSnapshot]) -> None:
        """Replace the full snapshot list and reapply the filter."""
        self._snapshots = snapshots
        self._apply_filter()

    def set_filter(self, text: str | None) -> None:
        """Set the display filter; None or '' clears it (full set is kept)."""
        self._filter = text or None
        highlighted_id = None
        if self.highlighted is not None:
            highlighted_id = self.get_option_at_index(self.highlighted).id
        self._apply_filter()
        if highlighted_id is not None:
            for index, snapshot in enumerate(self._visible_snapshots()):
                if str(snapshot.index) == highlighted_id:
                    self.highlighted = index
                    break

    def _visible_snapshots(self) -> list[AmberSnapshot]:
        if self._filter is None:
            return self._snapshots
        needle = self._filter.casefold()
        return [s for s in self._snapshots if needle in format_snapshot_row(s).casefold()]

    def _apply_filter(self) -> None:
        self.clear_options()
        visible = self._visible_snapshots()
        self.set_class(not visible, '-empty')
        if not visible:
            self.add_option(Option(Text(self._placeholder()), disabled=True))
        for snapshot in visible:
            self.add_option(Option(Text(format_snapshot_row(snapshot)), id=str(snapshot.index)))

    def _placeholder(self) -> str:
        if self._snapshots and self._filter:
            return f"No snapshots match '{self._filter}'. Press esc to clear the filter."
        return 'No snapshots in this file.'

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        """Post SnapshotSelected when a row is chosen."""
        if snapshot := self._find(event.option.id):
            self.post_message(SnapshotSelected(snapshot))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        """Post SnapshotSelected as the highlight moves."""
        if snapshot := self._find(event.option.id):
            self.post_message(SnapshotSelected(snapshot))

    def _find(self, option_id: str | None) -> AmberSnapshot | None:
        if option_id is None:
            return None
        return next((s for s in self._snapshots if str(s.index) == option_id), None)
