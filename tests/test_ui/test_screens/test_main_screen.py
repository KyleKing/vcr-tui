# Copyright (c) 2026 Kyle King
# SPDX-License-Identifier: MIT
"""Filter binding narrows the file list and escape restores it."""

import re
import shutil
from pathlib import Path

import pytest
from textual.widgets import Input, OptionList
from textual.widgets._header import HeaderTitle

from vcr_tui.app import VCRTUIApp
from vcr_tui.config.defaults import get_default_config
from vcr_tui.ui.screens.help_screen import HelpScreen
from vcr_tui.ui.screens.main_screen import MainScreen
from vcr_tui.ui.widgets import (
    FileListWidget,
    MetadataBarWidget,
    PreviewPanelWidget,
    YAMLViewerWidget,
)

CASSETTES = Path(__file__).parent.parent.parent.parent / 'fixtures' / 'cassettes'


async def test_filter_narrows_list_and_escape_restores(tmp_path: Path) -> None:
    directory = tmp_path / 'cassettes'
    shutil.copytree(CASSETTES, directory)
    (directory / 'other_cassette.yaml').write_text('interactions: []\n', encoding='utf-8')
    initial = sorted(p.name for p in directory.glob('*.yaml'))
    assert len(initial) == 2
    target = 'example_api.yaml'
    assert target in initial

    app = VCRTUIApp(directory, get_default_config())
    async with app.run_test() as pilot:
        screen = pilot.app.screen
        assert isinstance(screen, MainScreen)
        file_list = screen.query_one('#file-list', FileListWidget)

        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        assert [p.name for p in file_list._files] == initial

        await pilot.press('/')
        await pilot.pause()
        assert screen.focused is not None
        assert screen.focused.id == screen.FILTER_INPUT_ID

        await pilot.press(*'example')
        await pilot.pause()
        assert [p.name for p in file_list._visible_files()] == [target]
        assert file_list.option_count == 1

        await pilot.press('escape')
        await pilot.pause()
        assert [p.name for p in file_list._visible_files()] == initial
        assert file_list.option_count == 2
        assert screen.focused is file_list


async def test_escape_backs_out_one_layer_at_a_time_without_quitting(tmp_path: Path) -> None:
    """Key help closes without quitting; escape then leaves the content pane, then idles."""
    directory = tmp_path / 'cassettes'
    shutil.copytree(CASSETTES, directory)

    app = VCRTUIApp(directory, get_default_config())
    async with app.run_test() as pilot:
        screen = pilot.app.screen
        assert isinstance(screen, MainScreen)
        file_list = screen.query_one('#file-list', FileListWidget)
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        assert file_list.filter is None

        await pilot.press('tab')
        await pilot.pause()
        interaction_list = screen.query_one('#interaction-list')
        assert screen.focused is interaction_list

        for close_key in ('?', 'escape', 'q'):
            await pilot.press('?')
            await pilot.pause()
            overlay = pilot.app.screen
            assert isinstance(overlay, HelpScreen)
            await pilot.press(close_key)
            await pilot.pause()
            assert pilot.app.screen is screen
            assert screen.focused is interaction_list

        await pilot.press('escape')
        await pilot.pause()
        assert screen.focused is file_list

        await pilot.press('escape')
        await pilot.pause()
        assert screen.focused is file_list
        assert pilot.app.screen is screen
        assert pilot.app.is_running


async def test_filter_with_viewer_focused_targets_keys(tmp_path: Path) -> None:
    """`/` with the raw YAML viewer focused filters keys, leaving the file list alone."""
    directory = tmp_path / 'cassettes'
    shutil.copytree(CASSETTES, directory)

    app = VCRTUIApp(directory, get_default_config())
    async with app.run_test() as pilot:
        screen = pilot.app.screen
        assert isinstance(screen, MainScreen)
        file_list = screen.query_one('#file-list', FileListWidget)
        yaml_viewer = screen.query_one('#yaml-viewer', YAMLViewerWidget)

        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        initial_files = [p.name for p in file_list._files]
        all_keys = [k.path for k in yaml_viewer._keys]
        assert len(all_keys) > 1

        await pilot.press('v', 'tab')
        await pilot.pause()
        assert screen.focused is yaml_viewer

        await pilot.press('/')
        await pilot.pause()
        assert screen.focused is not None
        assert screen.focused.id == screen.FILTER_INPUT_ID
        assert screen.filter_target == MainScreen.KEYS_PANE

        # Pick a needle matching a strict subset of key paths.
        needle = 'response'
        matching = [p for p in all_keys if needle in p.casefold()]
        assert 0 < len(matching) < len(all_keys)

        await pilot.press(*needle)
        await pilot.pause()
        visible = [k.path for k in yaml_viewer._visible_keys()]
        assert visible == matching
        assert yaml_viewer.option_count == len(matching)
        # The file list is untouched.
        assert [p.name for p in file_list._visible_files()] == initial_files
        assert file_list.option_count == len(initial_files)
        assert file_list.filter is None

        # Escape clears the key filter and refocuses the viewer.
        await pilot.press('escape')
        await pilot.pause()
        assert [k.path for k in yaml_viewer._visible_keys()] == all_keys
        assert screen.focused is yaml_viewer
        filter_input = screen.query_one(f'#{screen.FILTER_INPUT_ID}', Input)
        assert 'files' in filter_input.placeholder
        assert filter_input.border_title == 'Filter: files'


async def test_reload_picks_up_new_files(tmp_path: Path) -> None:
    directory = tmp_path / 'cassettes'
    shutil.copytree(CASSETTES, directory)
    initial = sorted(p.name for p in directory.glob('*.yaml'))

    app = VCRTUIApp(directory, get_default_config())
    async with app.run_test() as pilot:
        screen = pilot.app.screen
        assert isinstance(screen, MainScreen)
        file_list = screen.query_one('#file-list', FileListWidget)

        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        assert [p.name for p in file_list._files] == initial

        new_file = directory / 'zz_added.yaml'
        new_file.write_text('interactions: []\n', encoding='utf-8')

        await pilot.press('r')
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()

        names = [p.name for p in file_list._files]
        assert len(names) == len(initial) + 1
        assert new_file.name in names


async def test_cycle_channel_switches_discovery(tmp_path: Path) -> None:
    """`c` cycles to the next enabled channel and rediscovers off the UI thread.

    The default vcr channel only matches YAML files under a cassettes/
    directory, while the json and yaml channels match any *.json / *.yaml
    file; files outside any cassettes/ directory appear only after switching
    channels.
    """
    directory = tmp_path / 'tree'
    (directory / 'cassettes').mkdir(parents=True)
    (directory / 'cassettes' / 'example_api.yaml').write_text(
        'interactions: []\n',
        encoding='utf-8',
    )
    standalone = directory / 'standalone_doc.yaml'
    standalone.write_text('key: value\n', encoding='utf-8')
    standalone_json = directory / 'standalone_data.json'
    standalone_json.write_text('{"key": "value"}\n', encoding='utf-8')

    app = VCRTUIApp(directory, get_default_config())
    async with app.run_test() as pilot:
        screen = pilot.app.screen
        assert isinstance(screen, MainScreen)
        file_list = screen.query_one('#file-list', FileListWidget)
        header = screen.query_one(HeaderTitle)

        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        assert screen._resolved_channel_name() == 'vcr'
        names = [p.name for p in file_list._files]
        assert standalone.name not in names
        assert standalone_json.name not in names

        await pilot.press('c')
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()

        assert screen.channel == 'json'
        assert 'channel: json' in str(header.content)
        names = [p.name for p in file_list._files]
        assert standalone_json.name in names
        assert standalone.name not in names

        await pilot.press('c')
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()

        assert screen.channel == 'yaml'
        assert 'channel: yaml' in str(header.content)
        names = [p.name for p in file_list._files]
        assert standalone.name in names

        # Selection is kept when the previously selected file survives the
        # channel switch; wrapping back to vcr keeps example_api.yaml, which
        # both channels match.
        assert file_list.highlighted == names.index('example_api.yaml')

        # The syrupy channel only matches __snapshots__/*.ambr, so nothing here.
        await pilot.press('c')
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        assert screen.channel == 'syrupy'
        assert file_list._files == []

        # Cycling wraps back to the first enabled channel.
        await pilot.press('c')
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        assert screen._resolved_channel_name() == 'vcr'
        names = [p.name for p in file_list._files]
        assert file_list.highlighted == names.index('example_api.yaml')
        assert standalone.name not in [p.name for p in file_list._files]


async def test_bracket_keys_step_channels_both_ways(tmp_path: Path) -> None:
    app = VCRTUIApp(tmp_path, get_default_config())
    async with app.run_test() as pilot:
        screen = pilot.app.screen
        assert isinstance(screen, MainScreen)
        await _settled(pilot)
        for key, channel in (('[', 'syrupy'), (']', 'vcr'), (']', 'json'), ('[', 'vcr')):
            await pilot.press(key)
            await _settled(pilot)
            assert screen.channel == channel


MALFORMED = 'interactions:\n- request:\n    uri: [oops\n  bad: : x\n'


async def _settled(pilot) -> None:
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()


async def test_unreadable_cassettes_show_the_error_and_stay_listed(tmp_path: Path) -> None:
    """A malformed first file and a non-UTF-8 later one never kill the app."""
    directory = tmp_path / 'cassettes'
    shutil.copytree(CASSETTES, directory)
    (directory / 'a_malformed.yaml').write_text(MALFORMED, encoding='utf-8')
    (directory / 'z_binary.yaml').write_bytes(b'key: \xff\xfe\n')

    app = VCRTUIApp(directory, get_default_config())
    async with app.run_test() as pilot:
        screen = pilot.app.screen
        assert isinstance(screen, MainScreen)
        file_list = screen.query_one('#file-list', FileListWidget)
        yaml_viewer = screen.query_one('#yaml-viewer', YAMLViewerWidget)
        panel = screen.query_one('#preview-panel', PreviewPanelWidget)
        await _settled(pilot)

        assert [p.name for p in file_list._files] == [
            'a_malformed.yaml',
            'example_api.yaml',
            'z_binary.yaml',
        ]
        assert re.search(r'a_malformed\.yaml:\d+:\d+: ', str(panel.content))
        assert len(yaml_viewer._keys) == 0
        shown_when_malformed = screen.showing_interactions
        assert not shown_when_malformed

        await pilot.press('down')
        await pilot.pause()
        assert yaml_viewer._keys
        assert screen.showing_interactions

        await pilot.press('down')
        await pilot.pause()
        assert 'z_binary.yaml: not valid UTF-8' in str(panel.content)
        assert pilot.app.is_running


async def test_empty_and_no_match_states_say_what_to_do(tmp_path: Path) -> None:
    directory = tmp_path / 'cassettes'
    shutil.copytree(CASSETTES, directory)

    app = VCRTUIApp(directory, get_default_config())
    async with app.run_test() as pilot:
        screen = pilot.app.screen
        assert isinstance(screen, MainScreen)
        file_list = screen.query_one('#file-list', FileListWidget)
        interaction_list = screen.query_one('#interaction-list', OptionList)
        await _settled(pilot)

        await pilot.press('/', *'zzz')
        await pilot.pause()
        assert "No files match 'zzz'" in str(file_list.get_option_at_index(0).prompt)
        await pilot.press('escape')

        await pilot.press('tab', '/', *'zzz')
        await pilot.pause()
        assert "No requests match 'zzz'" in str(interaction_list.get_option_at_index(0).prompt)
        await pilot.press('escape')

        shutil.rmtree(directory)
        await pilot.press('r')
        await _settled(pilot)
        assert file_list._files == []
        assert 'r to rescan' in str(file_list.get_option_at_index(0).prompt)
        assert 'No recorded requests' in str(interaction_list.get_option_at_index(0).prompt)
        assert screen._current_file is None
        assert any('Rescanned: 0 files' in n.message for n in app._notifications)


@pytest.mark.parametrize(
    ('pane', 'keys'),
    [('#file-list', ()), ('#interaction-list', ('tab',)), ('#yaml-viewer', ('v', 'tab'))],
)
async def test_vim_keys_move_every_list(tmp_path: Path, pane: str, keys: tuple[str, ...]) -> None:
    directory = tmp_path / 'cassettes'
    shutil.copytree(CASSETTES, directory)
    shutil.copy(directory / 'example_api.yaml', directory / 'second.yaml')

    app = VCRTUIApp(directory, get_default_config())
    async with app.run_test() as pilot:
        await _settled(pilot)
        await pilot.press(*keys)
        widget = pilot.app.screen.query_one(pane, OptionList)
        assert widget.has_focus
        last = widget.option_count - 1

        positions = []
        for key in ('G', 'g', 'j', 'k'):
            await pilot.press(key)
            await pilot.pause()
            positions.append(widget.highlighted)
        assert positions == [last, 0, 1, 0]


async def test_bracketed_cassette_values_render_literally(tmp_path: Path) -> None:
    directory = tmp_path / 'cassettes'
    directory.mkdir()
    (directory / 'brackets.yaml').write_text(
        'interactions:\n- request:\n    uri: "http://x/[/b]?q=[red]"\n    method: GET\n'
        '  response:\n    body:\n      string: "[/oops]"\n    status:\n      code: 200\n'
        '      message: OK\n',
        encoding='utf-8',
    )

    app = VCRTUIApp(directory, get_default_config())
    async with app.run_test() as pilot:
        await _settled(pilot)
        await pilot.press('tab', 'down')
        await pilot.pause()
        screen = pilot.app.screen
        metadata = screen.query_one('#metadata-bar', MetadataBarWidget)
        assert 'http://x/[/b]?q=[red]' in str(metadata.content)
        assert pilot.app.is_running
