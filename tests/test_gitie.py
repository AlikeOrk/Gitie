# -*- coding: utf-8 -*-
"""Тесты для Gitie. Их тоже можно скормить питомцу:

    gitie test -- python3 -m unittest discover -s tests -v
"""

import importlib.machinery
import importlib.util
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOADER = importlib.machinery.SourceFileLoader("gitie_mod", str(ROOT / "gitie"))
SPEC = importlib.util.spec_from_loader("gitie_mod", LOADER)
gitie = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(gitie)


def fresh_state(**overrides):
    st = gitie._merge_defaults({})
    now = time.time()
    st["born"] = now
    st["last_seen"] = now
    st.update(overrides)
    return st


class TempHome(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home, self.old_state, self.old_color = gitie.HOME, gitie.STATE, gitie.COLOR
        gitie.HOME = Path(self.tmp.name)
        gitie.STATE = gitie.HOME / "state.json"
        gitie.COLOR = False

    def tearDown(self):
        gitie.HOME, gitie.STATE, gitie.COLOR = self.old_home, self.old_state, self.old_color
        self.tmp.cleanup()


class TestDecay(unittest.TestCase):
    def test_two_hours_without_code(self):
        now = time.time()
        st = fresh_state(satiety=100.0, mood=100.0, energy=100.0, last_seen=now - 7200)
        gitie.apply_decay(st, now)
        self.assertAlmostEqual(st["satiety"], 100 - 8.4, places=3)
        self.assertLess(st["mood"], 100)
        self.assertLess(st["energy"], 100)

    def test_long_absence_restores_energy(self):
        now = time.time()
        st = fresh_state(satiety=50.0, mood=50.0, energy=10.0, last_seen=now - 8 * 3600)
        gitie.apply_decay(st, now)
        self.assertGreater(st["energy"], 60)

    def test_values_never_go_negative(self):
        now = time.time()
        st = fresh_state(satiety=1.0, mood=1.0, energy=1.0, last_seen=now - 100 * 3600)
        gitie.apply_decay(st, now)
        self.assertEqual(st["satiety"], 0)
        self.assertEqual(st["mood"], 0)
        self.assertGreaterEqual(st["energy"], 0)

    def test_vacation_pet_does_not_get_hungry(self):
        now = time.time()
        st = fresh_state(vacation=True, satiety=50.0, mood=50.0, energy=50.0,
                         last_seen=now - 100 * 3600)
        gitie.apply_decay(st, now)
        self.assertEqual(st["satiety"], 50.0)
        self.assertEqual(st["mood"], 50.0)
        self.assertEqual(st["energy"], 50.0)
        self.assertEqual(st["last_seen"], now)


class TestEvents(TempHome):
    def test_commit_feeds_and_counts(self):
        st = fresh_state()
        result = gitie.apply_event(st, "commit", repo=self.tmp.name, commit_hash="abc1234")
        self.assertIsNotNone(result)
        self.assertGreater(st["satiety"], 65)
        self.assertEqual(st["counters"]["commits"], 1)
        self.assertEqual(st["xp"], 12)
        self.assertEqual(st["streak"], 1)
        self.assertIn("abc1234", st["last_event"]["text"])

    def test_same_commit_is_not_fed_twice(self):
        st = fresh_state()
        gitie.apply_event(st, "commit", repo=self.tmp.name, commit_hash="abc1234")
        before = st["satiety"]
        xp_before = st["xp"]
        result = gitie.apply_event(st, "commit", repo=self.tmp.name, commit_hash="abc1234")
        self.assertIsNone(result)
        self.assertLessEqual(st["satiety"], before)
        self.assertEqual(st["xp"], xp_before)
        self.assertEqual(st["counters"]["commits"], 1)

    def test_push_is_a_big_meal(self):
        st = fresh_state()
        gitie.apply_event(st, "push", repo=self.tmp.name)
        self.assertAlmostEqual(st["satiety"], 89.0, delta=0.01)
        self.assertEqual(st["counters"]["pushes"], 1)

    def test_failing_tests_make_pet_sad(self):
        st = fresh_state(mood=60.0)
        gitie.apply_event(st, "test-fail", repo=self.tmp.name, label="pytest")
        self.assertLess(st["mood"], 60)
        self.assertEqual(st["counters"]["fails"], 1)
        self.assertIn("pytest", st["last_event"]["text"])

    def test_satiety_is_capped(self):
        st = fresh_state(satiety=98.0)
        gitie.apply_event(st, "push", repo=self.tmp.name)
        self.assertEqual(st["satiety"], 100)


class TestProgress(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(gitie.level_for(0), 1)
        self.assertEqual(gitie.level_for(39), 1)
        self.assertEqual(gitie.level_for(40), 2)
        self.assertEqual(gitie.level_for(160), 3)
        self.assertEqual(gitie.level_for(10 ** 9), 42)

    def test_plural(self):
        self.assertEqual(gitie.plural(1, "день", "дня", "дней"), "день")
        self.assertEqual(gitie.plural(3, "день", "дня", "дней"), "дня")
        self.assertEqual(gitie.plural(11, "день", "дня", "дней"), "дней")
        self.assertEqual(gitie.plural(22, "день", "дня", "дней"), "дня")


class TestSprite(unittest.TestCase):
    def test_all_lines_same_width(self):
        st = fresh_state(xp=5000)
        for expr in ("idle", "happy", "eat", "sad", "critical", "sleep", "love"):
            for phase in range(8):
                lines = gitie.sprite(st, phase, expr)
                self.assertEqual(len(lines), 6)
                for line in lines:
                    self.assertEqual(len(line), 11, (expr, phase, line))

    def test_sleep_shows_z(self):
        st = fresh_state()
        self.assertIn("z", "".join(gitie.sprite(st, 0, "sleep")))

    def test_render_contains_name(self):
        st = fresh_state(name="Плюшкин")
        self.assertIn("Плюшкин", gitie.render(st, now=time.time()))


class TestPlayLayout(unittest.TestCase):
    def test_fits_every_terminal_size(self):
        st = fresh_state(xp=500, streak=4)
        st["last_event"] = {"text": "очень длинный коммит " * 6, "ts": time.time()}
        for cols in (1, 2, 3, 5, 8, 10, 14, 15, 20, 21, 30, 40, 52, 80, 120):
            for rows in (1, 2, 3, 5, 8, 9, 12, 16, 24, 40):
                lines, top, footer = gitie.build_play(st, 0, None, cols, rows, 0)
                self.assertLessEqual(len(lines) + top, rows, (cols, rows))
                for line in lines:
                    self.assertLessEqual(gitie.display_width(line), max(1, cols - 1),
                                         (cols, rows, line))
                if footer:
                    self.assertLessEqual(gitie.display_width(footer), cols - 1,
                                         (cols, rows, footer))

    def test_narrow_terminal_uses_short_text(self):
        st = fresh_state(xp=500, streak=4)
        lines, _, _ = gitie.build_play(st, 0, None, 16, 7, 0)
        text = gitie.ANSI_RE.sub("", "\n".join(lines))
        self.assertIn("Gitie 68%", text)
        self.assertNotIn("стрик", text)
        self.assertNotIn("Сытость", text)

    def test_footer_only_when_it_fits(self):
        st = fresh_state()
        _, _, footer = gitie.build_play(st, 0, None, 20, 8, 0)
        self.assertIsNotNone(footer)
        self.assertLessEqual(gitie.display_width(footer), 19)
        _, _, footer = gitie.build_play(st, 0, None, 14, 10, 0)
        self.assertIsNone(footer)
        _, _, footer = gitie.build_play(st, 0, None, 40, 7, 0)
        self.assertIsNone(footer)

    def test_vacation_overrides_expression(self):
        st = fresh_state(vacation=True)
        lines, _, _ = gitie.build_play(st, 0, "love", 80, 24, 0)
        text = "\n".join(lines)
        self.assertIn("☀", text)
        self.assertIn("в отпуске", text)

    def test_truncate_display_keeps_ansi(self):
        text = gitie.red("abcdef")
        cut = gitie.truncate_display(text, 3)
        self.assertEqual(gitie.display_width(cut), 3)
        self.assertIn("abc", cut)

    def test_ellipsize_adds_ellipsis(self):
        text = gitie.red("abcdef")
        cut = gitie.ellipsize(text, 4)
        self.assertEqual(gitie.display_width(cut), 4)
        self.assertTrue(cut.endswith("…"))
        self.assertIn("abc", cut)


class TestStorage(TempHome):
    def test_roundtrip(self):
        st = fresh_state(name="Тестик", xp=123)
        gitie.save_state(st)
        loaded = gitie.load_state()
        self.assertEqual(loaded["name"], "Тестик")
        self.assertEqual(loaded["xp"], 123)
        self.assertTrue(gitie.STATE.exists())

    def test_broken_state_recovers(self):
        gitie.STATE.write_text("{не json", encoding="utf-8")
        loaded = gitie.load_state()
        self.assertEqual(loaded["name"], "Gitie")

    def test_name_is_limited(self):
        import argparse
        import contextlib
        import io
        st = fresh_state()
        gitie.save_state(st)
        with contextlib.redirect_stdout(io.StringIO()):
            rc = gitie.cmd_name(argparse.Namespace(name="  ОченьДлинноеИмяПитомца  "))
        self.assertEqual(rc, 0)
        self.assertEqual(len(gitie.load_state()["name"]), 18)

    def test_vacation_and_back(self):
        import argparse
        import contextlib
        import io
        gitie.save_state(fresh_state(satiety=42.0))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gitie.cmd_vacation(argparse.Namespace()), 0)
        self.assertTrue(gitie.load_state()["vacation"])

        resting = gitie.load_state()
        frozen_satiety = resting["satiety"]
        resting["last_seen"] = time.time() - 999999
        gitie.save_state(resting)
        loaded = gitie.load_state()
        gitie.apply_decay(loaded)
        self.assertEqual(loaded["satiety"], frozen_satiety)

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gitie.cmd_back(argparse.Namespace()), 0)
        self.assertFalse(gitie.load_state()["vacation"])

    def test_old_pause_field_migrates(self):
        st = gitie._merge_defaults({"paused": True})
        self.assertTrue(st["vacation"])
        self.assertNotIn("paused", st)


class TestTestCommand(TempHome):
    def _run(self, code: str) -> int:
        import argparse
        import contextlib
        import io
        import sys

        with contextlib.redirect_stdout(io.StringIO()):
            return gitie.cmd_test(argparse.Namespace(
                command=[sys.executable, "-c", code], label=None))

    def test_passing_tests_feed(self):
        rc = self._run("print('ok')")
        self.assertEqual(rc, 0)
        st = gitie.load_state()
        self.assertEqual(st["counters"]["tests"], 1)
        self.assertEqual(st["counters"]["fails"], 0)
        self.assertEqual(st["last_event"]["kind"], "test-pass")

    def test_failing_tests_upset_pet(self):
        rc = self._run("raise SystemExit(1)")
        self.assertEqual(rc, 1)
        st = gitie.load_state()
        self.assertEqual(st["counters"]["fails"], 1)
        self.assertEqual(st["last_event"]["kind"], "test-fail")


if __name__ == "__main__":
    unittest.main()
