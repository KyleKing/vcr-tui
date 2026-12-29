# Copyright (c) 2026 Kyle King
# SPDX-License-Identifier: MIT
"""Main screen wiring the panes, filtering, and preview flow together."""

from pathlib import Path
from typing import ClassVar

from textual import work
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Footer, Header, Input

from vcr_tui.config import Config
from vcr_tui.preview import Interaction, PreviewEngine, PreviewResult
from vcr_tui.preview.amber import AmberSnapshot
from vcr_tui.preview.audit import AuditReport, audit
from vcr_tui.preview.diff import FileDiff
from vcr_tui.preview.git_source import GitError
from vcr_tui.preview.types import YAMLKey
from vcr_tui.preview.yaml_parser import LoadError
from vcr_tui.ui.screens.audit_screen import AuditScreen
from vcr_tui.ui.screens.diff_screen import DiffScreen
from vcr_tui.ui.screens.help_screen import HelpScreen
from vcr_tui.ui.widgets import (
    FileListWidget,
    FileSelected,
    InteractionListWidget,
    InteractionSelected,
    KeySelected,
    MetadataBarWidget,
    PreviewPanelWidget,
    SnapshotListWidget,
    SnapshotSelected,
    YAMLViewerWidget,
)
from vcr_tui.ui.widgets.vim_list import VIM_BINDINGS

MIN_CHANNELS_TO_CYCLE = 2


class FilesDiscovered(Message):
    """Posted when the background file scan finishes."""

    def __init__(
        self, files: list[Path], error: str | None = None, *, rescan: bool = False
    ) -> None:
        """Carry the discovered files, the scan error if any, and whether the user asked."""
        self.files = files
        self.error = error
        self.rescan = rescan
        super().__init__()


class AuditReady(Message):
    """Posted when the background audit of every cassette finishes."""

    def __init__(self, report: AuditReport) -> None:
        """Carry the finished report."""
        self.report = report
        super().__init__()


class DiffReady(Message):
    """Posted when the background comparison against a git ref finishes."""

    def __init__(
        self,
        diffs: list[FileDiff],
        unreadable: list[tuple[Path, str]],
        error: str | None = None,
    ) -> None:
        """Carry the diffs, unparseable files, or the git error that stopped it."""
        self.diffs = diffs
        self.unreadable = unreadable
        self.error = error
        super().__init__()


_KEY_BINDINGS = (
    Binding('question_mark', 'help', 'Help', key_display='?'),
    Binding('escape', 'back', 'Back', show=False, key_display='esc'),
    Binding('q', 'quit', 'Quit'),
    Binding('r', 'reload_files', 'Rescan'),
    Binding('/', 'filter_panes', 'Filter'),
    Binding('y', 'copy', 'Copy', show=False),
    Binding('c', 'step_channel(1)', 'Channel'),
    Binding(
        'left_square_bracket',
        'step_channel(-1)',
        'Previous channel',
        show=False,
        key_display='[',
    ),
    Binding(
        'right_square_bracket',
        'step_channel(1)',
        'Next channel',
        show=False,
        key_display=']',
    ),
    Binding('v', 'toggle_view', 'Requests/raw'),
    Binding('a', 'audit', 'Audit'),
    Binding('d', 'diff', 'Diff vs HEAD'),
)


# Textual dispatches on public on_*/action_* names, so each handler counts as a public method.
class MainScreen(Screen[None]):  # noqa: PLR0904
    """Primary screen hosting the file, key, preview, and metadata panes."""

    # NOTE: Screen already binds tab/shift+tab to app.focus_next/app.focus_previous;
    # do not override them with a bare 'focus_next' action — that action does not
    # exist on Screen and Tab silently stops moving focus.
    BINDINGS: ClassVar[list[BindingType]] = [*_KEY_BINDINGS]

    FILTER_INPUT_ID = 'filter-input'
    FILES_PANE = 'files'
    KEYS_PANE = 'keys'
    INTERACTIONS_PANE = 'interactions'
    SNAPSHOTS_PANE = 'snapshots'

    def __init__(
        self,
        directory: Path,
        config: Config,
        channel: str | None = None,
    ) -> None:
        """Store the browsing context and build the preview engine."""
        super().__init__()
        self.directory = directory
        self.config = config
        self.channel = channel
        self.engine = PreviewEngine(config)
        self._current_file: Path | None = None
        self._filter_target: str = self.FILES_PANE
        self._interactions: list[Interaction] | None = None
        self._snapshots: list[AmberSnapshot] | None = None
        self._raw_view = False

    @property
    def filter_target(self) -> str:
        """The pane the filter input currently targets."""
        return self._filter_target

    def compose(self) -> ComposeResult:
        """Lay out the header, sidebar, content panes, and footer.

        Yields:
            The widgets of the main screen.
        """
        yield Header()
        with Horizontal(id='main-container'):
            with Vertical(id='sidebar'):
                yield Input(placeholder='Filter files…', id=self.FILTER_INPUT_ID)
                yield FileListWidget(id='file-list')
            with Vertical(id='content-container'):
                yield InteractionListWidget(id='interaction-list')
                yield SnapshotListWidget(id='snapshot-list')
                yield YAMLViewerWidget(id='yaml-viewer')
                yield PreviewPanelWidget(id='preview-panel')
                yield MetadataBarWidget(id='metadata-bar')
        yield Footer()

    def on_mount(self) -> None:
        """Title the screen, start the scan, and focus the file list."""
        self._update_header_title()
        for pane_id, title in (
            ('file-list', 'Files'),
            ('interaction-list', 'Requests'),
            ('snapshot-list', 'Snapshots'),
            ('yaml-viewer', 'Keys'),
            ('preview-panel', 'Preview'),
            ('metadata-bar', 'Metadata'),
        ):
            self.query_one(f'#{pane_id}').border_title = title
        self._aim_filter(self.FILES_PANE)
        self._sync_view()
        self._discover_files()
        self.query_one('#file-list').focus()

    def action_reload_files(self) -> None:
        """Rescan the directory for files."""
        self._discover_files(rescan=True)

    def action_step_channel(self, step: int) -> None:
        """Switch to the next or previous enabled channel and rediscover files."""
        enabled = [ch.name for ch in self.config.channels if ch.enabled]
        if len(enabled) < MIN_CHANNELS_TO_CYCLE:
            self.notify('Only one channel is enabled.')
            return
        current = self._resolved_channel_name()
        index = enabled.index(current) if current in enabled else (-1 if step > 0 else 0)
        self.channel = enabled[(index + step) % len(enabled)]
        self._update_header_title()
        self._discover_files()

    def action_copy(self) -> None:
        """Copy the preview when a content pane has focus, else the selected file's path."""
        text = self.query_one('#preview-panel', PreviewPanelWidget).copy_text
        focused_id = self.focused.id if self.focused is not None else None
        if focused_id in {'interaction-list', 'snapshot-list', 'yaml-viewer'} and text is not None:
            self.app.copy_to_clipboard(text)
            self.notify('Copied the preview with secrets masked')
        elif self._current_file is not None:
            self.app.copy_to_clipboard(str(self._current_file))
            self.notify(f'Copied the path of {self._current_file.name}', markup=False)
        else:
            self.notify('Nothing to copy.', severity='warning')

    def _resolved_channel_name(self) -> str | None:
        channel = self.config.get_channel(self.channel)
        return channel.name if channel is not None else None

    def _update_header_title(self) -> None:
        name = self._resolved_channel_name()
        self.sub_title = f'channel: {name}' if name else None

    @property
    def showing_interactions(self) -> bool:
        """Whether the interaction list (rather than the raw key tree) is shown."""
        return self._interactions is not None and not self._raw_view

    def action_toggle_view(self) -> None:
        """Switch between a cassette's interaction list and its raw YAML keys."""
        self._raw_view = not self._raw_view
        self._sync_view()
        self._show_select_hint()
        self.query_one('#metadata-bar', MetadataBarWidget).clear_metadata()

    def _show_select_hint(self) -> None:
        self.query_one('#preview-panel', PreviewPanelWidget).show_hint(
            'Select a row (enter, or tab to the list) to preview it.'
        )

    def _sync_view(self) -> None:
        """Show the snapshot list, interaction list, or key tree, keeping focus visible."""
        interaction_list = self.query_one('#interaction-list', InteractionListWidget)
        snapshot_list = self.query_one('#snapshot-list', SnapshotListWidget)
        yaml_viewer = self.query_one('#yaml-viewer', YAMLViewerWidget)
        show_snapshots = self._snapshots is not None
        show_interactions = self.showing_interactions
        interaction_list.display = show_interactions
        snapshot_list.display = show_snapshots
        yaml_viewer.display = not (show_interactions or show_snapshots)
        if self.focused in {interaction_list, snapshot_list, yaml_viewer}:
            visible = interaction_list if show_interactions else yaml_viewer
            (snapshot_list if show_snapshots else visible).focus()

    def action_filter_panes(self) -> None:
        """Focus the filter input, aimed at whichever pane currently has focus."""
        focused_id = self.focused.id if self.focused is not None else None
        targets = {
            'yaml-viewer': self.KEYS_PANE,
            'interaction-list': self.INTERACTIONS_PANE,
            'snapshot-list': self.SNAPSHOTS_PANE,
        }
        self._aim_filter(targets.get(focused_id or '', self.FILES_PANE))
        filter_input = self.query_one(f'#{self.FILTER_INPUT_ID}', Input)
        with filter_input.prevent(Input.Changed):
            filter_input.value = self._filtered_pane().filter or ''
        filter_input.focus()

    def _aim_filter(self, target: str) -> None:
        self._filter_target = target
        nouns = {
            self.KEYS_PANE: 'keys',
            self.INTERACTIONS_PANE: 'requests',
            self.SNAPSHOTS_PANE: 'snapshots',
        }
        noun = nouns.get(target, 'files')
        filter_input = self.query_one(f'#{self.FILTER_INPUT_ID}', Input)
        filter_input.placeholder = f'Filter {noun}…'
        filter_input.border_title = f'Filter: {noun}'

    def on_input_changed(self, event: Input.Changed) -> None:
        """Forward filter input changes to the targeted pane."""
        if event.input.id == self.FILTER_INPUT_ID:
            self._set_filter(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Apply the filter and return focus to the pane."""
        if event.input.id == self.FILTER_INPUT_ID:
            self._set_filter(event.value)
            self._filtered_pane().focus()

    def action_help(self) -> None:
        """Open the key list."""
        self.app.push_screen(HelpScreen([*VIM_BINDINGS, *_KEY_BINDINGS]))

    def action_back(self) -> None:
        """Clear a filter, else leave the content pane for the file list. Never quits."""
        focused_id = self.focused.id if self.focused is not None else None
        if focused_id == self.FILTER_INPUT_ID or self._filtered_pane().filter is not None:
            self._clear_filter()
        elif focused_id in {'interaction-list', 'snapshot-list', 'yaml-viewer'}:
            self.query_one('#file-list').focus()

    def _filtered_pane(
        self,
    ) -> FileListWidget | YAMLViewerWidget | InteractionListWidget | SnapshotListWidget:
        if self._filter_target == self.KEYS_PANE:
            return self.query_one('#yaml-viewer', YAMLViewerWidget)
        if self._filter_target == self.INTERACTIONS_PANE:
            return self.query_one('#interaction-list', InteractionListWidget)
        if self._filter_target == self.SNAPSHOTS_PANE:
            return self.query_one('#snapshot-list', SnapshotListWidget)
        return self.query_one('#file-list', FileListWidget)

    def _set_filter(self, value: str | None) -> None:
        self._filtered_pane().set_filter(value)

    def _clear_filter(self) -> None:
        filter_input = self.query_one(f'#{self.FILTER_INPUT_ID}', Input)
        filter_input.value = ''
        self._set_filter(None)
        self._filtered_pane().focus()
        self._aim_filter(self.FILES_PANE)

    @work(thread=True, exclusive=True)
    def _discover_files(self, *, rescan: bool = False) -> None:
        try:
            files = self.engine.discover_files(self.directory, self.channel)
        except OSError as exc:
            self.post_message(FilesDiscovered([], f'{self.directory}: {exc.strerror or exc}'))
            return
        self.post_message(FilesDiscovered(files, rescan=rescan))

    def _empty_files_message(self, error: str | None) -> str:
        if error:
            return f'Cannot scan {error}. Press r to rescan.'
        name = self._resolved_channel_name()
        if name is None:
            return 'No channel is configured. Add one to vcr-tui.toml.'
        enabled = sum(ch.enabled for ch in self.config.channels)
        hint = (
            ' Press c for the next channel, or r to rescan.'
            if enabled > 1
            else ' Press r to rescan.'
        )
        return f"No files match channel '{name}'.{hint}"

    def action_audit(self) -> None:
        """Audit every cassette the current channel discovers, off the UI thread."""
        self.notify('Auditing cassettes…', timeout=2)
        self._run_audit()

    @work(thread=True, exclusive=True, group='audit')
    def _run_audit(self) -> None:
        cassettes, unreadable = self.engine.load_cassettes(self.directory, self.channel)
        self.post_message(AuditReady(audit(cassettes, unreadable=unreadable)))

    DIFF_REF = 'HEAD'

    def action_diff(self) -> None:
        """Compare changed cassettes with HEAD, off the UI thread."""
        self.notify(f'Comparing cassettes with {self.DIFF_REF}…', timeout=2)
        self._run_diff()

    @work(thread=True, exclusive=True, group='diff')
    def _run_diff(self) -> None:
        try:
            diffs, unreadable = self.engine.diff_against(
                self.directory,
                self.DIFF_REF,
                self.channel,
            )
        except GitError as exc:
            self.post_message(DiffReady([], [], error=str(exc)))
            return
        self.post_message(DiffReady(diffs, unreadable))

    def on_diff_ready(self, event: DiffReady) -> None:
        """Open the diff screen, or report why git could not be read."""
        if event.error is not None:
            self.notify(f'git diff failed: {event.error}', severity='error')
            return
        root = self.directory.resolve()
        self.app.push_screen(DiffScreen(event.diffs, root, self.DIFF_REF, event.unreadable))

    def on_audit_ready(self, event: AuditReady) -> None:
        """Open the audit screen once the report is ready."""
        self.app.push_screen(AuditScreen(event.report, self.directory))

    def on_files_discovered(self, event: FilesDiscovered) -> None:
        """Populate the file list once the scan finishes."""
        files = event.files
        file_list = self.query_one('#file-list', FileListWidget)
        file_list.set_files(files, self.directory, self._empty_files_message(event.error))
        if event.rescan:
            self.notify(event.error or f'Rescanned: {len(files)} files')

        if not files:
            self._current_file = None
            self._interactions = None
            self._snapshots = None
            self.query_one('#yaml-viewer', YAMLViewerWidget).set_keys([], 'No file selected.')
            self.query_one('#interaction-list', InteractionListWidget).set_interactions([])
            self.query_one('#snapshot-list', SnapshotListWidget).set_snapshots([])
            self._sync_view()
            self.query_one('#preview-panel', PreviewPanelWidget).show_hint('No file to preview.')
            self.query_one('#metadata-bar', MetadataBarWidget).clear_metadata()
            return

        current = self._current_file
        selected = current if current is not None and current in files else files[0]
        self._current_file = selected
        file_list.highlighted = files.index(selected)
        self._load_keys(selected)

    def _read_file(self, file_path: Path) -> list[YAMLKey]:
        """Store the file's snapshots or interactions and return its raw YAML keys."""
        self._interactions = None
        self._snapshots = None
        self._snapshots = self.engine.get_snapshots(file_path)
        if self._snapshots is not None:
            return []
        keys = self.engine.get_keys(file_path)
        self._interactions = self.engine.get_interactions(file_path)
        return keys

    def _load_keys(self, file_path: Path) -> None:
        yaml_viewer = self.query_one('#yaml-viewer', YAMLViewerWidget)
        try:
            keys = self._read_file(file_path)
        except LoadError as exc:
            yaml_viewer.set_keys([], 'No keys: the file did not load.')
            self.query_one('#preview-panel', PreviewPanelWidget).show_error(str(exc))
            self.query_one('#metadata-bar', MetadataBarWidget).clear_metadata()
        else:
            yaml_viewer.set_keys(keys)
        self.query_one('#snapshot-list', SnapshotListWidget).set_snapshots(self._snapshots or [])
        interaction_list = self.query_one('#interaction-list', InteractionListWidget)
        interaction_list.set_interactions(self._interactions or [])
        self._sync_view()

    def on_file_selected(self, event: FileSelected) -> None:
        """Load the selected file's keys and clear the old preview."""
        self._current_file = event.file_path
        self._show_select_hint()
        self.query_one('#metadata-bar', MetadataBarWidget).clear_metadata()
        self._load_keys(event.file_path)

    def on_key_selected(self, event: KeySelected) -> None:
        """Preview the selected key into the preview and metadata panes."""
        if not self._current_file:
            return

        preview_panel = self.query_one('#preview-panel', PreviewPanelWidget)
        metadata_bar = self.query_one('#metadata-bar', MetadataBarWidget)
        try:
            result = self.engine.preview_key(self._current_file, event.key.path, self.channel)
        except LoadError as exc:
            preview_panel.show_error(str(exc))
            metadata_bar.clear_metadata()
            return

        preview_panel.set_preview(result, event.key.path)
        metadata_bar.set_metadata(result.metadata)

    def on_interaction_selected(self, event: InteractionSelected) -> None:
        """Preview the highlighted interaction's request and response."""
        interaction = event.interaction
        self.query_one('#preview-panel', PreviewPanelWidget).set_interaction(interaction)
        metadata = {
            'interaction': f'{interaction.index + 1}/{len(self._interactions or [])}',
            'status.code': interaction.status_code,
            'request.method': interaction.method,
            'request.uri': interaction.uri,
        }
        self.query_one('#metadata-bar', MetadataBarWidget).set_metadata(metadata)

    def on_snapshot_selected(self, event: SnapshotSelected) -> None:
        """Preview the highlighted snapshot's body."""
        snapshot = event.snapshot
        result = PreviewResult(
            content=snapshot.body,
            formatter='python',
            metadata={},
            source_path=snapshot.name,
            label=snapshot.name,
        )
        self.query_one('#preview-panel', PreviewPanelWidget).set_preview(result)
        metadata = {
            'snapshot': f'{snapshot.index + 1}/{len(self._snapshots or [])}',
            'name': snapshot.name,
            'line': snapshot.line,
        }
        self.query_one('#metadata-bar', MetadataBarWidget).set_metadata(metadata)

    def action_quit(self) -> None:
        """Exit the application."""
        self.app.exit()
