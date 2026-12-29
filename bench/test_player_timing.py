"""Test output-block timing in reference ticks. No plugins or recordings required."""
import unittest

from player_timing import counts


def note(on=0, end=8000):
    return dict(on=on, lo=on, offHi=end, initial=60, key=60)


def start(t, pitch=60):
    return dict(offset=t, initial=pitch)


class PlayerTiming(unittest.TestCase):
    def test_event_on_boundary_belongs_to_following_block(self):
        self.assertEqual(counts([note()], [start(479)], 480, 0), [1, 1, 1, 1, 0])
        self.assertEqual(counts([note()], [start(480)], 480, 0), [0, 1, 1, 1, 0])
        self.assertEqual(counts([note()], [start(481)], 480, 479), [0, 0, 1, 1, 0])

    def test_move_across_next_pick_and_end(self):
        targets = [note(0, 1050), note(1100, 1200)]
        self.assertEqual(counts(targets, [start(320)], 480, 0), [1, 1, 1, 1, 0])
        self.assertEqual(counts(targets, [start(320)], 480, 165), [0, 0, 0, 0, 0])
        self.assertEqual(counts(targets, [start(320)], 480, 280), [1, 1, 1, 1, 0])

    def test_duplicate_and_wrong_pitch_remain_extra(self):
        for p in (0, 7, 63):
            self.assertEqual(counts([note()], [start(0), start(20), start(40, 61)], 64, p),
                             [1, 1, 1, 1, 2])

    def test_invalid_phase(self):
        for width, phase in [(0, 0), (64, -1), (64, 64), (-1, 1)]:
            with self.assertRaises(ValueError):
                counts([], [], width, phase)


if __name__ == '__main__':
    unittest.main()
