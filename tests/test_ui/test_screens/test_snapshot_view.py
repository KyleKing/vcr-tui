# Copyright (c) 2026 Kyle King
# SPDX-License-Identifier: MIT
"""Syrupy amber files open as a list of named snapshots with their bodies previewed."""

import shutil
from pathlib import Path

from rich.syntax import Syntax

from vcr_tui.app import VCRTUIApp
from vcr_tui.config.defaults import get_default_config
from vcr_tui.ui.screens.main_screen import MainScreen
from vcr_tui.ui.widgets import (
    InteractionListWidget,
    MetadataBarWidget,
    PreviewPanelWidget,
    SnapshotListWidget,
    YAMLViewerWidget,
)

SNAPSHOTS = Path(__file__).parents[3] / 'fixtures' / 'snapshots'


async def test_amber_file_opens_as_snapshot_list(tmp_path: Path) -> None:
    directory = tmp_path / 'tests'
    shutil.copytree(SNAPSHOTS, directory)

    app = VCRTUIApp(directory, get_default_config(), channel='syrupy')
    async with app.run_test() as pilot:
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        screen = pilot.app.screen
        assert isinstance(screen, MainScreen)
        snapshot_list = screen.query_one('#snapshot-list', SnapshotListWidget)

        assert snapshot_list.display
        assert not screen.query_one('#interaction-list', InteractionListWidget).display
        assert not screen.query_one('#yaml-viewer', YAMLViewerWidget).display
        assert snapshot_list.option_count == 3

        await pilot.press('tab', 'j', 'j')
        await pilot.pause()
        assert screen.focused is snapshot_list

        content = screen.query_one('#preview-panel', PreviewPanelWidget).content
        assert isinstance(content, Syntax)
        assert content.code == "'Hello, Ann!'"
        bar = screen.query_one('#metadata-bar', MetadataBarWidget).content
        assert isinstance(bar, str)
        assert 'snapshot: 2/3' in bar
        assert 'name: test_greeting' in bar

        await pilot.press('/', *'report')
        await pilot.pause()
        assert screen.filter_target == MainScreen.SNAPSHOTS_PANE
        assert [s.name for s in snapshot_list._visible_snapshots()] == ['test_report']

        await pilot.press('escape')
        await pilot.pause()
        assert snapshot_list.option_count == 3
        assert screen.focused is snapshot_list


async def test_amber_pane_matches_the_other_lists(tmp_path: Path) -> None:
    """The snapshot list shares the vim keys, masked copy, and literal row text of its siblings."""
    (tmp_path / '__snapshots__').mkdir()
    (tmp_path / '__snapshots__' / 'test_a.ambr').write_text(
        "# name: test_first[red]\n  'plain'\n# ---\n"
        "# name: test_last\n  'Authorization: Bearer abcdefghijklmnop1234'\n# ---\n"
    )

    app = VCRTUIApp(tmp_path, get_default_config(), channel='syrupy')
    async with app.run_test() as pilot:
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        snapshot_list = pilot.app.screen.query_one('#snapshot-list', SnapshotListWidget)
        assert 'test_first[red]' in str(snapshot_list.get_option_at_index(0).prompt)

        await pilot.press('tab', 'G')
        await pilot.pause()
        assert snapshot_list.highlighted == 1
        await pilot.press('y')
        await pilot.pause()
        assert 'abcdefghijklmnop1234' not in pilot.app.clipboard
        assert 'masked' in pilot.app.clipboard

        await pilot.press('escape')
        await pilot.pause()
        assert pilot.app.screen.focused is pilot.app.screen.query_one('#file-list')


async def test_unreadable_amber_file_shows_the_error(tmp_path: Path) -> None:
    (tmp_path / '__snapshots__').mkdir()
    (tmp_path / '__snapshots__' / 'bad.ambr').write_bytes(b'# name: test_a\n  \xff\n# ---\n')

    app = VCRTUIApp(tmp_path, get_default_config(), channel='syrupy')
    async with app.run_test() as pilot:
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        screen = pilot.app.screen
        assert not screen.query_one('#snapshot-list', SnapshotListWidget).display
        assert 'not valid UTF-8' in str(
            screen.query_one('#preview-panel', PreviewPanelWidget).content
        )
