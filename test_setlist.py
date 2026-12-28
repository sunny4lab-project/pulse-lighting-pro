"""An order of service from a pasted list."""
import unittest

import setlist

SCENES = [("Welcome", (1, 0)), ("Offering", (1, 1)), ("Sermon", (1, 2)), ("Altar call", (1, 3)), ("Worship", (1, 4))]


class Setlist(unittest.TestCase):
    def test_a_usual_list(self):
        found = setlist.read("""
        SUNDAY!!
        1. Welcome 5 min
        2) Way Maker - 68 bpm
        • Great Are You Lord (Key of A)
        10:45 AM Praise Song (128 BPM, 4 min)
        - Offering & announcements
        11:05 - Sermon: "Grace" (35 min)
        Closing prayer 3'
        ---
        """, SCENES)
        rows = [(i["name"], i["minutes"], i["kind"], i["scene"], i["bpm"]) for i in found]
        self.assertEqual(rows, [("SUNDAY!!", 5, None, None, None), ("Welcome", 5, None, (1, 0), None), ("Way Maker", 5, "Worship", None, 68), ("Great Are You Lord (Key of A)", 5, None, None, None),
                                ("Praise Song", 4, "Praise", None, 128), ("Offering & announcements", 5, None, (1, 1), None), ('Sermon: "Grace"', 35, None, (1, 2), None), ("Closing prayer", 3, "Prayer", None, None)])

    def test_songs_with_such_words_in_them_stay_songs(self):
        found = setlist.read("10,000 Reasons 73 bpm\nThe Prayer 70 bpm\nWorship\n7 Years 120 bpm\nBuild My Life 4/4 72bpm")
        self.assertEqual([(i["name"], i["kind"]) for i in found], [("10,000 Reasons", "Worship"), ("The Prayer", "Worship"), ("Worship", None), ("7 Years", "Praise"), ("Build My Life 4/4", "Worship")])

    def test_strange_input(self):
        self.assertEqual(setlist.read(""), [])
        self.assertEqual(setlist.read("---\n***\n12 min\n\x00\x07"), [])
        self.assertEqual(len(setlist.read("Song\n" * 500)), setlist.MOST)
        found = setlist.read("A" * 5000 + "\n\x00B\tC 999 min 999 bpm")
        self.assertEqual([len(i["name"]) for i in found][0], 60)
        self.assertEqual((found[1]["minutes"], found[1]["bpm"]), (600, None))
        import time
        began = time.perf_counter()
        setlist.read(("(" * 280 + "1 ") * 40 + "\n" + " -" * 5000)
        self.assertLess(time.perf_counter() - began, .5)


if __name__ == "__main__":
    unittest.main()
