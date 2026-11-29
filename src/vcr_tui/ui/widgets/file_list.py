# Copyright (c) 2026 Kyle King
"""Widget listing the discovered cassette files."""

from pathlib import Path
from typing import Any

from rich.text import Text
from textual.message import Message
from textual.widgets import OptionList
from textual.widgets.option_list import Option

from vcr_tui.ui.widgets.vim_list import VimOptionList


class FileSelected(Message):
    """Posted when the user picks a file from the list."""

    def __init__(self, file_path: Path) -> None:
        """Carry the chosen file path."""
        self.file_path = file_path
        super().__init__()


class FileListWidget(VimOptionList):
    """File list with display-only substring filtering (case-insensitive, on name)."""

    def __init__(self, **kwargs: Any) -> None:
        """Set up the empty list with no filter."""
        super().__init__(**kwargs)
        self._files: list[Path] = []
        self._filter: str | None = None
        self._root: Path | None = None
        self._empty_message = ''

    @property
    def filter(self) -> str | None:
        """The active filter, or None when unfiltered."""
        return self._filter

    def set_files(
        self, files: list[Path], root: Path | None = None, empty_message: str = ''
    ) -> None:
        """Replace the full set of files, shown relative to root, and reapply the filter."""
        self._files = files
        self._root = root
        self._empty_message = empty_message
        self._apply_filter()

    def set_filter(self, text: str | None) -> None:
        """Set the display filter; None or '' clears it (full set is kept)."""
        self._filter = text or None
        highlighted_id = None
        if self.highlighted is not None:
            option = self.get_option_at_index(self.highlighted)
            highlighted_id = option.id if option else None
        self._apply_filter()
        if highlighted_id is not None:
            for index, file_path in enumerate(self._visible_files()):
                if str(file_path) == highlighted_id:
                    self.highlighted = index
                    break

    def _visible_files(self) -> list[Path]:
        if self._filter is None:
            return self._files
        needle = self._filter.casefold()
        return [f for f in self._files if needle in f.name.casefold()]

    def _apply_filter(self) -> None:
        self.clear_options()
        visible = self._visible_files()
        self.set_class(not visible, '-empty')
        if not visible:
            self.add_option(Option(Text(self._placeholder()), disabled=True))
        for file_path in visible:
            self.add_option(Option(self._label(file_path), id=str(file_path)))

    def _placeholder(self) -> str:
        if self._files and self._filter:
            return f"No files match '{self._filter}'. Press esc to clear the filter."
        return self._empty_message

    def _label(self, file_path: Path) -> Text:
        label = Text(file_path.name)
        parent = file_path.parent
        if self._root is not None and parent != self._root:
            label.append(f'  {parent.relative_to(self._root)}', style='dim')
        return label

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        """Post FileSelected when a file is chosen."""
        if event.option.id:
            file_path = Path(event.option.id)
            self.post_message(FileSelected(file_path))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        """Post FileSelected as the highlight moves."""
        if event.option.id:
            file_path = Path(event.option.id)
            self.post_message(FileSelected(file_path))
