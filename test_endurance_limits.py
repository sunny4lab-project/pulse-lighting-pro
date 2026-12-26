"""The memory limit of the hour-long runs: a page that needs more is not growth, a leak on a single page is."""
import unittest

import measure_endurance as me
import qualification as q

NEED = {"Live": 505, "Visualizer": 780}


def hour(leak=lambda page, minute: 0, pages=NEED):
    names = [page for _caption, page in me.PAGES]
    found = []
    for n in range(720):
        minute, page = n / 12, names[n // 2 % len(names)]
        found.append([minute, page, pages.get(page, 505) + n % 3 + leak(page, minute)])
    return {"minutes": 60, "memory": found}


class MemoryTests(unittest.TestCase):
    def test_going_from_page_to_page_is_no_growth(self):
        self.assertLessEqual(me.memory_growth(hour())[1], 2)

    def test_a_steady_leak_is_found(self):
        self.assertGreater(me.memory_growth(hour(lambda _page, minute: minute * 1.2))[1], q.MEMORY_GROWTH_MB)

    def test_a_leak_on_one_page_is_found_and_named(self):
        page, growth = me.memory_growth(hour(lambda page, minute: minute * 1.2 if page == "Patch" else 0))
        self.assertEqual(page, "Patch")
        self.assertGreater(growth, q.MEMORY_GROWTH_MB)

    def test_no_readings_is_no_pass(self):
        one = hour()
        one["memory"] = [m for m in one["memory"] if m[0] < 40]
        self.assertIsNone(me.memory_growth(one)[1])
        self.assertIsNone(me.memory_growth({"minutes": 60, "memory": []})[1])


if __name__ == "__main__":
    unittest.main()
