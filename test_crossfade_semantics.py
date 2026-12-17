import unittest

from programmer import INTENSITY_ATTRIBUTES, crossfade, transition_time

START = {"H": {"Dimmer": 255, "DimmerFine": 0, "Pan": 200, "PanFine": 0, "Tilt": 40, "TiltFine": 0,
               "Red": 255, "Green": 0, "Zoom": 200}}
END = {"H": {"Dimmer": 0, "DimmerFine": 0, "Pan": 50, "PanFine": 0, "Tilt": 240, "TiltFine": 0,
             "Red": 0, "Green": 255, "Zoom": 20}}


class CrossfadeSemanticsTests(unittest.TestCase):
    def test_falling_non_intensity_uses_fade_in_not_fade_out(self):
        # The defect: Pan, Red and Zoom going DOWN finished with the 1 s fade-out time.
        at_one = crossfade(START, END, 1.0, 4.0, 1.0)["H"]
        self.assertEqual(at_one["Dimmer"], 0)                     # intensity down: 1 s fade-out
        self.assertEqual(at_one["Pan"], round(200 - 150 * .25))  # 1/4 of the way after 1 of 4 s
        self.assertEqual(at_one["Red"], round(255 - 255 * .25))
        self.assertEqual(at_one["Zoom"], round(200 - 180 * .25))
        self.assertEqual(at_one["Tilt"], round(40 + 200 * .25))   # rising: also fade-in
        self.assertEqual(at_one["Green"], round(255 * .25))
        done = crossfade(START, END, 4.0, 4.0, 1.0)["H"]
        self.assertEqual({k: done[k] for k in END["H"]}, END["H"])

    def test_both_directions_for_every_attribute(self):
        for fade_in, fade_out in ((4.0, 1.0), (1.0, 4.0), (0.0, 2.0), (2.0, 0.0)):
            for a, b in ((START, END), (END, START)):
                for key in a["H"]:
                    if key.endswith("Fine"):
                        continue
                    start, end = a["H"][key], b["H"][key]
                    expected = fade_out if key in INTENSITY_ATTRIBUTES and end < start else fade_in
                    self.assertEqual(transition_time(key, start, end, fade_in, fade_out), expected)
                    if expected:
                        half = crossfade(a, b, expected / 2, fade_in, fade_out)["H"][key]
                        self.assertAlmostEqual(half, start + (end - start) / 2, delta=1, msg=(key, fade_in, fade_out))
                    self.assertEqual(crossfade(a, b, expected, fade_in, fade_out)["H"][key], end)

    def test_intensity_up_uses_fade_in_and_16_bit_pairs_follow_their_coarse_rule(self):
        up = crossfade(END, START, 1.0, 2.0, 8.0)["H"]
        self.assertAlmostEqual(up["Dimmer"], 255 * .5, delta=1)    # rising intensity: fade-in
        start = {"H": {"Pan": 255, "PanFine": 255, "Dimmer": 255, "DimmerFine": 255}}
        end = {"H": {"Pan": 0, "PanFine": 0, "Dimmer": 0, "DimmerFine": 0}}
        mid = crossfade(start, end, 1.0, 2.0, 4.0)["H"]
        self.assertAlmostEqual(mid["Pan"] * 256 + mid["PanFine"], 65535 / 2, delta=1)        # 1 of 2 s
        self.assertAlmostEqual(mid["Dimmer"] * 256 + mid["DimmerFine"], 65535 * .75, delta=1)  # 1 of 4 s


if __name__ == "__main__":
    unittest.main()
