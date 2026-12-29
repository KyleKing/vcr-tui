# Copyright (c) 2026 Kyle King
# SPDX-License-Identifier: MIT
"""Widget rendering the formatted preview with syntax highlighting."""

from collections.abc import Callable

from rich.console import Group, RenderableType
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from textual.widgets import Static

from vcr_tui.preview.audit import mask_interaction, mask_text
from vcr_tui.preview.cassette import HttpMessage, Interaction, body_summary, render_text
from vcr_tui.preview.types import PreviewResult

LEXER_MAP = {
    'json': 'json',
    'yaml': 'yaml',
    'html': 'html',
    'xml': 'xml',
    'text': 'text',
    'toml': 'toml',
    'python': 'python',
}

_STATUS_STYLES = (
    (500, 'bold red'),
    (400, 'bold yellow'),
    (300, 'bold cyan'),
    (200, 'bold green'),
)


def status_style(code: int | None) -> str:
    """Pick a style for a status code: green 2xx, cyan 3xx, yellow 4xx, red 5xx."""
    if code is None:
        return 'dim'
    return next((style for floor, style in _STATUS_STYLES if code >= floor), 'dim')


DARK_SYNTAX_THEME = 'monokai'
LIGHT_SYNTAX_THEME = 'default'


class PreviewPanelWidget(Static):
    """Static panel showing a Syntax-rendered preview, one HTTP interaction, a hint, or an error."""

    _result: PreviewResult | None = None
    _build: Callable[[], RenderableType] | None = None
    _copy_text: str | None = None

    @property
    def copy_text(self) -> str | None:
        """The shown preview as text with secrets masked, or None for a hint or error."""
        return self._copy_text

    def on_mount(self) -> None:
        """Re-render the preview when the Textual theme changes."""
        self.app.theme_changed_signal.subscribe(self, lambda _: self._refresh_view())

    def set_preview(self, result: PreviewResult, key_path: str = '') -> None:
        """Render a preview result with the lexer matching its formatter."""
        self._result = result
        self._copy_text = mask_text(result.content, key_path)
        self._show(lambda: self._syntax(result.content, result.formatter, line_numbers=True))

    def set_interaction(self, interaction: Interaction) -> None:
        """Render an interaction: summary line, then request and response sections."""
        self._result = None
        self._copy_text = render_text(mask_interaction(interaction))
        self._show(lambda: self._interaction_view(interaction))

    def show_error(self, message: str) -> None:
        """Show a load failure, bold so it reads without colour."""
        self._result = None
        self._copy_text = None
        self._show(lambda: Text.assemble(('Cannot preview\n', 'bold'), message))

    def show_hint(self, message: str) -> None:
        """Show what to do next when there is nothing to preview."""
        self._result = None
        self._copy_text = None
        self._show(lambda: Text(message, style='dim'))

    def clear_preview(self) -> None:
        """Blank the panel."""
        self._result = None
        self._copy_text = None
        self._build = None
        self.update('')

    def _show(self, build: Callable[[], RenderableType]) -> None:
        self._build = build
        self._refresh_view()

    def _refresh_view(self) -> None:
        if self._build is not None:
            self.update(self._build())

    def _syntax(self, code: str, kind: str, *, line_numbers: bool = False) -> Syntax:
        return Syntax(
            code,
            LEXER_MAP.get(kind, 'text'),
            theme=DARK_SYNTAX_THEME if self.app.current_theme.dark else LIGHT_SYNTAX_THEME,
            line_numbers=line_numbers,
            word_wrap=True,
            background_color=self.app.get_css_variables()['surface'],
        )

    def _interaction_view(self, interaction: Interaction) -> Group:
        title = Text.assemble(
            (interaction.method, 'bold'),
            ' ',
            interaction.uri,
            '  ',
            (interaction.status, status_style(interaction.status_code)),
        )
        parts: list[RenderableType] = [title]
        if interaction.recorded_at:
            parts.append(Text(f'recorded at {interaction.recorded_at}', style='dim'))
        parts.extend(self._message_section('Request', interaction.request))
        parts.extend(self._message_section('Response', interaction.response))
        return Group(*parts)

    def _message_section(self, title: str, message: HttpMessage) -> list[RenderableType]:
        parts: list[RenderableType] = [
            Rule(f'{title} - {body_summary(message.body)}', align='left', style='dim'),
        ]
        if message.headers:
            headers = Table.grid(padding=(0, 1))
            headers.add_column(style='cyan', no_wrap=True)
            headers.add_column()
            for name, values in message.headers.items():
                for value in values:
                    headers.add_row(Text(f'{name}:'), Text(value))
            parts.append(headers)
        if message.body.kind != 'empty':
            parts.extend((Text(''), self._syntax(message.body.text, message.body.kind)))
        return parts
