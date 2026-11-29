# Copyright (c) 2026 Kyle King
# SPDX-License-Identifier: MIT
"""Modal listing the keys, read from the bindings that implement them."""

from collections.abc import Sequence
from typing import ClassVar

from rich.table import Table
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static


class HelpScreen(ModalScreen[None]):
    """Key list that fits an 80x24 terminal and closes with ?, escape, or q."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('escape,question_mark,q', 'dismiss', 'Close'),
    ]

    def __init__(self, bindings: Sequence[Binding]) -> None:
        """Keep the bindings to list."""
        super().__init__()
        self.listed = list(bindings)

    def compose(self) -> ComposeResult:
        """Lay out the key table in a scrollable box.

        Yields:
            The scrolling container holding the table.
        """
        table = Table.grid(padding=(0, 2))
        table.add_column(style='bold', no_wrap=True)
        table.add_column(no_wrap=True)
        for binding in self.listed:
            table.add_row(binding.key_display or binding.key, binding.description)
        # Textual handles these two itself, so no binding of ours describes them.
        table.add_row('enter', 'Select row')
        table.add_row('tab', 'Next pane (shift+tab: previous)')
        with VerticalScroll(id='help-scroll'):
            yield Static(table, id='help-table')

    def on_mount(self) -> None:
        """Title the box and focus it so arrow keys scroll."""
        scroll = self.query_one('#help-scroll')
        scroll.border_title = 'Keys'
        scroll.border_subtitle = 'esc closes'
        scroll.focus()
