"""The warning before the computer runs out of memory, and undo steps that cost only what was changed."""
import copy
import types
import unittest

import memory_watch as mw
from programmer import ProgrammerHistory


class Warning(unittest.TestCase):
    def test_this_computer_can_be_asked(self):
        self.assertIn(mw.look(), ("", "low", "critical"))
        self.assertEqual([mw.judge(a, 8000) for a in (4000, 481, 479, 201, 199, 0)], ["", "", "low", "low", "critical", "critical"])
        self.assertEqual([mw.judge(a, 1000) for a in (500, 399, 149)], ["", "low", "critical"])          # a small Raspberry Pi

    def watch(self):
        self.now, self.found = 0.0, ""
        return mw.Watch(lambda: self.found)

    def looks(self, watch, number):
        news = []
        for _ in range(number):
            self.now += mw.EVERY_SECONDS
            news.append(watch.check(self.now))
        return news

    def test_a_short_peak_is_no_news_and_the_words_do_not_flicker(self):
        watch = self.watch()
        self.assertEqual(self.looks(watch, 3), [None] * 3)
        self.found = "low"
        self.assertEqual(self.looks(watch, 1), [None])
        self.assertIsNone(watch.check(self.now + 1))                    # not asked again before it is due
        self.found = ""
        self.assertEqual(self.looks(watch, 2), [None] * 2)
        self.found = "low"
        self.assertEqual(self.looks(watch, 3), [None, "low", None])
        self.assertIn("MEMORY LOW", watch.words)
        self.found = "critical"
        self.assertEqual(self.looks(watch, 2), [None, "critical"])
        self.found = ""
        self.assertEqual(self.looks(watch, mw.CLEAR_AFTER), [None] * (mw.CLEAR_AFTER - 1) + [""])
        self.assertEqual(watch.words, "")

    def test_low_saves_soon_and_nearly_full_lets_old_undo_go_and_nothing_else(self):
        watch, history = self.watch(), ProgrammerHistory()
        for step in range(40):
            history.record(({"A": {"Dimmer": step}}, {}), ({"A": {"Dimmer": step + 1}}, {}))
        app = types.SimpleNamespace(memory_watch=watch, history=history, autosave_due=900.0, session_due=0)
        self.found = "low"
        for _ in range(2):
            self.now += mw.EVERY_SECONDS
            mw.tick(app, self.now)
        self.assertEqual((app.autosave_due, app.session_due, len(history.undo_stack)), (self.now, self.now, 40))
        self.found = "critical"
        for _ in range(2):
            self.now += mw.EVERY_SECONDS
            mw.tick(app, self.now)
        self.assertEqual((len(history.undo_stack), history.undo_stack[-1][0]["A"]["Dimmer"]), (mw.KEEP_UNDO, 39))


class Undo(unittest.TestCase):
    def test_a_step_keeps_only_what_changed_and_gives_everything_back(self):
        history, now, before = ProgrammerHistory(), {f"L{n}": {"Dimmer": 0, "Red": n % 256} for n in range(500)}, []
        for step in range(30):
            state = copy.deepcopy(now), {"Heads": step}
            before.append(copy.deepcopy(state))
            now[f"L{step}"]["Dimmer"] = step + 1
            history.record(state, (copy.deepcopy(now), {"Heads": step}))
            state[0]["L0"]["Dimmer"] = 999                              # whoever recorded it may go on using his own tables
            state[1]["Heads"] = 999
        tables = {id(row) for levels, _masters in history.undo_stack for row in levels.values()}
        self.assertLess(len(tables), 500 + 2 * 30)
        current = copy.deepcopy(now), {"Heads": 30}
        for expected in reversed(before):
            current = history.undo(current)
            self.assertEqual(current, expected)
        for expected in before[1:]:
            current = history.redo(current)
            self.assertEqual(current, expected)

    def test_lights_that_came_or_went(self):
        history = ProgrammerHistory()
        history.record(({"A": {"Dimmer": 1}}, {}), ({"A": {"Dimmer": 2}}, {}))
        history.record(({"B": {"Dimmer": 1}, "A": {}}, {}), ({}, {}))
        self.assertEqual([state[0] for state in history.undo_stack], [{"A": {"Dimmer": 1}}, {"B": {"Dimmer": 1}, "A": {}}])


if __name__ == "__main__":
    unittest.main()
