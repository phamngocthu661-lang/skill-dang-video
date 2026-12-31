"""Checks for local profile sessions, tab reuse, and pointer placement."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cli, store, studio, studio_account as ac, studio_controls as controls
from human_actions import HumanActions, LocalError
import visible_cursor as cursor


class SessionTests(unittest.TestCase):
    def test_batch_connection_release(self):
        with patch.object(studio, "ChromeSession") as opening:
            with self.assertRaisesRegex(ValueError, "stop"):
                with studio.batch_connections():
                    with studio.connection("chrome:Profile 87") as a:
                        pass
                    with studio.connection("chrome:Profile 87") as b:
                        self.assertIs(a, b)
                    opening.return_value.__exit__.assert_not_called()
                    raise ValueError("stop")
            opening.assert_called_once()
            opening.return_value.__exit__.assert_called_once()
            self.assertIsNone(studio._batch.get())

    def test_probe_opt_in(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "db"
        with (
            patch.object(store, "DATA", path),
            patch.object(cli.gpm, "refresh", return_value=[]),
            patch.object(controls, "endpoint", return_value=(1122, "/unused", 55)),
            patch.object(controls, "ChromeSession") as open_session,
        ):
            store.init()
            result = cli.dispatch("check_env", cli.parser("check_env").parse_args([]))
            self.assertIsNone(result["local_chrome_connected"])
            self.assertTrue(result["local_chrome_listening"])
            open_session.assert_not_called()
            result = cli.dispatch(
                "check_env", cli.parser("check_env").parse_args(["--probe-chrome"])
            )
            self.assertTrue(result["local_chrome_connected"])
            open_session.assert_called_once()

    def test_working_tab_reuse(self):
        b = MagicMock()
        l = {"profile": "chrome:Profile 87"}
        b._working_tabs = {l["profile"]: "tab"}
        b.evaluate.return_value = {
            "visible": True,
            "focused": True,
            "url": "https://studio.youtube.com/channel/UC" + "x" * 22 + "/videos/short",
            "dialog": False,
            "reauth": False,
        }

        with patch.object(ac.subprocess, "Popen") as popen:
            self.assertEqual(ac.working_tab(b, l), "tab")
            b.evaluate.return_value["dialog"] = True
            with self.assertRaises(LocalError):
                ac.working_tab(b, l)
            b.evaluate.return_value.update(dialog=False, focused=False)
            with self.assertRaises(LocalError):
                ac.working_tab(b, l)
            popen.assert_not_called()
            b.call.assert_not_called()

    def test_switch_by_avatar_only(self):
        t = MagicMock()
        t.progress.return_value = None
        l = {"channel": "UC" + "y" * 22, "name": "channel", "handle": "@channel"}
        with (
            patch.object(ac, "use_item") as menu,
            patch.object(ac, "choose_channel") as choose,
            patch.object(ac, "studio_view") as read,
            patch("studio_account.time.sleep"),
        ):
            self.assertIs(ac.switch_channel(t, l), read.return_value)
            t.click.assert_called_once_with(ac.AVATAR)
            menu.assert_called_once_with(t, ac.SWITCH)
            choose.assert_called_once_with(t, l)
            read.assert_called_once_with(t.browser, t.session, l, l["channel"])
            t.call.assert_not_called()
            t.browser.call.assert_not_called()

    def test_wrong_channel_stops_before_upload(self):
        old, wrong, wanted = ["UC" + a * 22 for a in "abc"]
        ui = MagicMock()
        ui.w = {"url": ac.HOME + "channel/" + old}
        other = MagicMock()
        other.w = {"url": ac.HOME + "channel/" + wrong}
        with (
            patch.object(ac, "working_tab", return_value="sid"),
            patch.object(ac, "studio_view", return_value=ui),
            patch.object(ac, "switch_channel", return_value=other),
            patch.object(ac, "go_to_list") as content,
        ):
            with self.assertRaisesRegex(LocalError, "WRONG_ACCOUNT"):
                ac.from_studio(
                    MagicMock(), {"profile": "chrome:Profile 87", "channel": wanted}
                )
            content.assert_not_called()

    def test_no_switch_on_matching_channel(self):
        ch = "UC" + "a" * 22
        ui = MagicMock()
        ui.w = {"url": ac.HOME + "channel/" + ch + "/videos/short"}
        with (
            patch.object(ac, "working_tab", return_value="sid"),
            patch.object(ac, "studio_view", return_value=ui),
            patch.object(ac, "switch_channel") as change,
        ):
            self.assertIs(
                ac.from_studio(
                    MagicMock(),
                    {"profile": "chrome:Profile 87", "channel": ch, "kind": "short"},
                ),
                ui,
            )
            change.assert_not_called()
            ui.verify_identity.assert_called_once()

    def test_pointer_lifetime(self):
        with cursor.continuous_pointer() as first:
            with cursor.continuous_pointer() as second:
                self.assertIs(first, second)
                self.assertFalse(cursor.g.IsWindowVisible(first.hwnd))
                with cursor.Cursor(998, (0, 0, 1, 100, 100)) as delegate:
                    self.assertEqual(delegate.hwnd, first.hwnd)
                    self.assertIsNone(delegate.start_point())
            first.check()
            self.assertFalse(cursor.g.GetWindowLong(first.hwnd, -20) & 8)
        self.assertFalse(cursor.g.IsWindow(first.hwnd))

    def test_scroll_same_region(self):
        action = HumanActions()
        action._pointer = (33, 70)
        action._cursor = MagicMock()
        action.js = MagicMock(return_value=[33, 70])
        action.guard = MagicMock()
        action.move_to = MagicMock()
        action._mouse = MagicMock()
        with patch("human_actions.time.sleep"):
            action.scroll(400, 325, 80)
            action.move_to.assert_not_called()
            self.assertEqual(action._mouse.call_args.args[:3], ("mouseWheel", 33, 70))
            action.js.return_value = [60, 70]
            action.scroll(400, 325, 80)
            action.move_to.assert_called_once_with(60, 70)

    def test_time_entry_confirmed_by_enter_only(self):

        ui = MagicMock()
        job = {"slot": "2099-01-01T18:15+07:00", "vid": "existing"}
        state = [
            "1 thg 1, 2099",
            "00:00",
            "Lên lịch",
            "false",
            True,
            -420,
            "Múi giờ",
            0,
        ]
        ui.js.side_effect = lambda expr: (
            list(state)
            if "getTimezoneOffset" in expr
            else self.fail("Unexpected post-Enter click")
        )
        ui.locate.return_value = [33, 23]
        with (
            patch.object(studio, "current"),
            patch.object(studio, "Editor") as editor,
            patch("studio.time.sleep"),
        ):
            field = editor.return_value.__enter__.return_value
            field.type_text.side_effect = lambda s: state.__setitem__(1, s)
            studio.schedule(ui, job)
            field.special.assert_called_once_with("Enter", "Enter", 13)
        ui.click.assert_called_once_with(studio.D + "#time-of-day-container input")

    def test_time_suggestions_cover_submit(self):
        ui = MagicMock()
        job = {"slot": "2099-01-01T18:15+07:00", "vid": "existing"}
        state = [
            "1 thg 1, 2099",
            "00:00",
            "Lên lịch",
            "false",
            True,
            -420,
            "Múi giờ",
            0,
        ]
        ui.js.side_effect = lambda expr: (
            list(state)
            if "getTimezoneOffset" in expr
            else "tp-yt-iron-overlay-backdrop" in expr
        )
        ui.locate.side_effect = [[80, 45], None, [100, 140]]
        with (
            patch.object(studio, "current"),
            patch.object(studio, "Editor") as editor,
            patch("studio.time.sleep"),
        ):
            field = editor.return_value.__enter__.return_value
            field.type_text.side_effect = lambda s: state.__setitem__(1, s)
            studio.schedule(ui, job)
            field.special.assert_called_once_with("Enter", "Enter", 13)
        ui.escape.assert_called_once()
        ui.click.assert_called_once_with(studio.D + "#time-of-day-container input")

    def test_padded_clock_and_delayed_button(self):
        ui = MagicMock()
        job = {"slot": "2099-01-01T18:15+07:00", "vid": "existing"}
        state = [
            "1 thg 1, 2099",
            "00:00",
            "Lên lịch",
            "false",
            True,
            -420,
            "Múi giờ",
            0,
        ]
        def read(expr):
            if "getTimezoneOffset" not in expr:
                return "document.activeElement===" in expr
            if state[1].endswith(" ") and not getattr(read, "blurred", False):
                read.reported = True
                return state[:3] + ["true"] + state[4:7] + [1]
            return list(state)

        ui.js.side_effect = read
        ui.locate.side_effect = [[80, 45], None, [100, 140]]
        with (
            patch.object(studio, "current"),
            patch.object(studio, "Editor") as editor,
            patch("studio.time.sleep"),
        ):
            field = editor.return_value.__enter__.return_value
            field.type_text.side_effect = lambda s: state.__setitem__(1, s)
            def keypress(key, code, vk):
                if key == "Enter":
                    state[1] += " "
                elif key == "Tab":
                    read.blurred = True

            field.special.side_effect = keypress
            studio.schedule(ui, job)
            self.assertEqual([c.args for c in field.special.call_args_list], [("Enter", "Enter", 13), ("Tab", "Tab", 9)])
        self.assertTrue(read.reported and read.blurred)
        ui.escape.assert_not_called()
        ui.click.assert_called_once_with(studio.D + "#time-of-day-container input")
