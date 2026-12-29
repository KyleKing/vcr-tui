# Copyright (c) 2026 Kyle King
# SPDX-License-Identifier: MIT
"""Option list with the vim motion keys every list pane shares."""

from typing import ClassVar

from textual.binding import Binding, BindingType
from textual.widgets import OptionList

VIM_BINDINGS = (
    Binding('j', 'cursor_down', 'Down', show=False),
    Binding('k', 'cursor_up', 'Up', show=False),
    Binding('g', 'first', 'First', show=False),
    Binding('G', 'last', 'Last', show=False),
)


class VimOptionList(OptionList):
    """OptionList that also moves with j/k and jumps with g/G."""

    BINDINGS: ClassVar[list[BindingType]] = [*VIM_BINDINGS]
