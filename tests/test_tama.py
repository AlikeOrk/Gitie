# -*- coding: utf-8 -*-
"""Тесты для Кодика. Их тоже можно скормить питомцу:

    tama test -- python3 -m unittest discover -s tests -v
"""

import importlib.machinery
import importlib.util
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOADER = importlib.machinery.SourceFileLoader("tama_mod", str(ROOT / "tama"))
SPEC = importlib.util.spec_from_loader("tama_mod", LOADER)
tama = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(tama)


def fresh_state(**overrides):
    st = tama._merge_defaults({})
    now = time.time()
    st["born"] = now
    st["last_seen"] = now
    st.update(overrides)
    return st


class TempHome(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home, self.old_state, self.old_color = tama.HOME, tama.STATE, tama.COLOR
        tama.HOME = Path(self.tmp.name)
        tama.STATE = tama.HOME / "state.json"
        tama.COLOR = False

    def tearDown(self):
        tama.HOME, tama.STATE, tama.COLOR = self.old_home, self.old_state, self.old_color
        self.tmp.cleanup()


class TestDecay(unittest.TestCase):
    def test_two_hours_without_code(self):
        now = time.time()
        st = fresh_state(satiety=100.0, mood=100.0, energy=100.0, last_seen=now - 7200)
        tama.apply_decay(st, now)
        self.assertAlmostEqual(st["satiety"], 100 - 8.4, places=3)
        self.assertLess(st["mood"], 100)
        self.assertLess(st["energy"], 100)

    def test_long_absence_restores_energy(self):
        now = time.time()
        st = fresh_state(satiety=50.0, mood=50.0, energy=10.0, last_seen=now - 8 * 3600)
        tama.apply_decay(st, now)
        self.assertGreater(st["energy"], 60)

    def test_values_never_go_negative(self):
        now = time.time()
        st = fresh_state(satiety=1.0, mood=1.0, energy=1.0, last_seen=now - 100 * 3600)
        tama.apply_decay(st, now)
        self.assertEqual(st["satiety"], 0)
        self.assertEqual(st["mood"], 0)
        self.assertGreaterEqual(st["energy"], 0)

    def test_vacation_pet_does_not_get_hungry(self):
        now = time.time()
        st = fresh_state(vacation=True, satiety=50.0, mood=50.0, energy=50.0,
                         last_seen=now - 100 * 3600)
        tama.apply_decay(st, now)
        self.assertEqual(st["satiety"], 50.0)
        self.assertEqual(st["mood"], 50.0)
        self.assertEqual(st["energy"], 50.0)
        self.assertEqual(st["last_seen"], now)


class TestEvents(TempHome):
    def test_commit_feeds_and_counts(self):
        st = fresh_state()
        result = tama.apply_event(st, "commit", repo=self.tmp.name, commit_hash="abc1234")
        self.assertIsNotNone(result)
        self.assertGreater(st["satiety"], 65)
        self.assertEqual(st["counters"]["commits"], 1)
        self.assertEqual(st["xp"], 12)
        self.assertEqual(st["streak"], 1)
        self.assertIn("abc1234", st["last_event"]["text"])

    def test_same_commit_is_not_fed_twice(self):
        st = fresh_state()
        tama.apply_event(st, "commit", repo=self.tmp.name, commit_hash="abc1234")
        before = st["satiety"]
        xp_before = st["xp"]
        result = tama.apply_event(st, "commit", repo=self.tmp.name, commit_hash="abc1234")
        self.assertIsNone(result)
        self.assertLessEqual(st["satiety"], before)
        self.assertEqual(st["xp"], xp_before)
        self.assertEqual(st["counters"]["commits"], 1)

    def test_push_is_a_big_meal(self):
        st = fresh_state()
        tama.apply_event(st, "push", repo=self.tmp.name)
        self.assertAlmostEqual(st["satiety"], 89.0, delta=0.01)
        self.assertEqual(st["counters"]["pushes"], 1)

    def test_failing_tests_make_pet_sad(self):
        st = fresh_state(mood=60.0)
        tama.apply_event(st, "test-fail", repo=self.tmp.name, label="pytest")
        self.assertLess(st["mood"], 60)
        self.assertEqual(st["counters"]["fails"], 1)
        self.assertIn("pytest", st["last_event"]["text"])

    def test_satiety_is_capped(self):
        st = fresh_state(satiety=98.0)
        tama.apply_event(st, "push", repo=self.tmp.name)
        self.assertEqual(st["satiety"], 100)


class TestProgress(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(tama.level_for(0), 1)
        self.assertEqual(tama.level_for(39), 1)
        self.assertEqual(tama.level_for(40), 2)
        self.assertEqual(tama.level_for(160), 3)
        self.assertEqual(tama.level_for(10 ** 9), 42)

    def test_plural(self):
        self.assertEqual(tama.plural(1, "день", "дня", "дней"), "день")
        self.assertEqual(tama.plural(3, "день", "дня", "дней"), "дня")
        self.assertEqual(tama.plural(11, "день", "дня", "дней"), "дней")
        self.assertEqual(tama.plural(22, "день", "дня", "дней"), "дня")


class TestSprite(unittest.TestCase):
    def test_all_lines_same_width(self):
        st = fresh_state(xp=5000)
        for expr in ("idle", "happy", "eat", "sad", "critical", "sleep", "love"):
            for phase in range(8):
                lines = tama.sprite(st, phase, expr)
                self.assertEqual(len(lines), 6)
                for line in lines:
                    self.assertEqual(len(line), 11, (expr, phase, line))

    def test_sleep_shows_z(self):
        st = fresh_state()
        self.assertIn("z", "".join(tama.sprite(st, 0, "sleep")))

    def test_render_contains_name(self):
        st = fresh_state(name="Плюшкин")
        self.assertIn("Плюшкин", tama.render(st, now=time.time()))


class TestStorage(TempHome):
    def test_roundtrip(self):
        st = fresh_state(name="Тестик", xp=123)
        tama.save_state(st)
        loaded = tama.load_state()
        self.assertEqual(loaded["name"], "Тестик")
        self.assertEqual(loaded["xp"], 123)
        self.assertTrue(tama.STATE.exists())

    def test_broken_state_recovers(self):
        tama.STATE.write_text("{не json", encoding="utf-8")
        loaded = tama.load_state()
        self.assertEqual(loaded["name"], "Кодик")

    def test_name_is_limited(self):
        import argparse
        import contextlib
        import io
        st = fresh_state()
        tama.save_state(st)
        with contextlib.redirect_stdout(io.StringIO()):
            rc = tama.cmd_name(argparse.Namespace(name="  ОченьДлинноеИмяПитомца  "))
        self.assertEqual(rc, 0)
        self.assertEqual(len(tama.load_state()["name"]), 18)

    def test_vacation_and_back(self):
        import argparse
        import contextlib
        import io
        tama.save_state(fresh_state(satiety=42.0))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tama.cmd_vacation(argparse.Namespace()), 0)
        self.assertTrue(tama.load_state()["vacation"])

        resting = tama.load_state()
        frozen_satiety = resting["satiety"]
        resting["last_seen"] = time.time() - 999999
        tama.save_state(resting)
        loaded = tama.load_state()
        tama.apply_decay(loaded)
        self.assertEqual(loaded["satiety"], frozen_satiety)

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tama.cmd_back(argparse.Namespace()), 0)
        self.assertFalse(tama.load_state()["vacation"])

    def test_old_pause_field_migrates(self):
        st = tama._merge_defaults({"paused": True})
        self.assertTrue(st["vacation"])
        self.assertNotIn("paused", st)


class TestTestCommand(TempHome):
    def _run(self, code: str) -> int:
        import argparse
        import contextlib
        import io
        import sys

        with contextlib.redirect_stdout(io.StringIO()):
            return tama.cmd_test(argparse.Namespace(
                command=[sys.executable, "-c", code], label=None))

    def test_passing_tests_feed(self):
        rc = self._run("print('ok')")
        self.assertEqual(rc, 0)
        st = tama.load_state()
        self.assertEqual(st["counters"]["tests"], 1)
        self.assertEqual(st["counters"]["fails"], 0)
        self.assertEqual(st["last_event"]["kind"], "test-pass")

    def test_failing_tests_upset_pet(self):
        rc = self._run("raise SystemExit(1)")
        self.assertEqual(rc, 1)
        st = tama.load_state()
        self.assertEqual(st["counters"]["fails"], 1)
        self.assertEqual(st["last_event"]["kind"], "test-fail")


if __name__ == "__main__":
    unittest.main()
