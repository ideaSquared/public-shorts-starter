"""uv run --no-project --with imageio-ffmpeg python -m unittest discover -s tests

No speech model is needed: the words are made up here.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shorts  # noqa: E402


class Words(unittest.TestCase):
    def test_swears_are_found_and_starred(self):
        for word in 'fucking Shit, bullshit arsehole ass'.split():
            self.assertTrue(shorts.swears(word), word)
        for word in 'class assets shot pass cocktail Scunthorpe Dickens sucks'.split():
            self.assertFalse(shorts.swears(word), word)
        self.assertEqual([shorts.star(w) for w in ('FUCKING', 'Shit,', 'hello')], ['F***ING', 'S**t,', 'hello'])

    def test_a_bleep_covers_the_word_but_not_the_next_one(self):
        (start, end), = shorts.bleeps([[1, 1.1, 'shit'], [1.3, 1.6, 'mate']])
        self.assertLess(start, 1)
        self.assertTrue(1.1 < end <= 1.3)

    def test_correct_changes_and_removes(self):
        words = [[0, 1, 'A'], [1, 2, 'Bridge'], [2, 3, 'lock.'], [3, 4, 'um']]
        self.assertEqual(shorts.correct(words, {'bridge lock': 'bridge look', 'um': ''}), [[0, 1, 'A'], [1, 3, 'bridge look']])

    def test_subtitles_are_short_and_break_at_a_pause(self):
        words = [[0, .2, 'Just'], [.2, .4, 'three'], [.4, .6, 'of'], [.6, .8, 'them'], [.8, 1, 'camping.'], [3, 3.4, 'Wow...']]
        lines = shorts.subtitles(words)
        self.assertEqual([line[2] for line in lines], ['Just three of', 'them camping', 'Wow...'])
        self.assertTrue(all(len(line[2]) <= shorts.LETTERS for line in lines))

    def test_a_cut_inside_a_word_moves_to_its_edge(self):
        self.assertEqual(shorts.snap(1.5, 4.5, [[1, 2, 'hello'], [4, 5, 'there']]), (1, 5))

    def test_subtitle_text_cannot_carry_commands(self):
        self.assertNotIn(r'{\b1}', shorts.styled([[0, 1, r'{\b1}hi']], 'yellow'))


class Plans(unittest.TestCase):
    def plan(self, text):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'plan.json'
            path.write_text(text, encoding='utf-8')
            return shorts.read_plan(path)

    def test_mistakes_are_explained(self):
        for text, says in (('{"video": ', 'typing mistake'), ('{"video": "a.mp4"}', 'clips'),
                           ('{"video": "a.mp4", "clips": [{"from": 5, "to": 2}]}', 'Clip 1')):
            with self.assertRaisesRegex(shorts.Problem, says):
                self.plan(text)
        with self.assertRaisesRegex(shorts.Problem, 'crop'):
            shorts.framing('centre')

    def test_mistakes_in_graphics_are_explained(self):
        for show, says in (({'at': 50, 'words': 'Hi'}, 'between'), ({'at': 2}, 'words'), ({'at': 2, 'picture': 'none.png'}, 'no file')):
            with self.assertRaisesRegex(shorts.Problem, says):
                shorts.graphics({'show': [show]}, 1, 5, 1)

    def test_the_example_is_a_good_plan(self):
        plan = shorts.read_plan(shorts.HERE / 'plan-example.json')
        for clip in plan['clips']:
            shorts.framing(clip['crop'])
            shorts.graphics(clip, clip['from'], clip['to'], 1)


class Making(unittest.TestCase):
    def test_a_short_from_start_to_finish(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            video = Path(temp) / "it's my video.mp4"      # an apostrophe and spaces are common in file names
            shorts.run('-f', 'lavfi', '-i', 'testsrc2=s=1280x720:r=30:d=8', '-f', 'lavfi', '-i', 'sine=f=220:d=8', '-shortest', video)
            video = video.resolve()
            out = shorts.folder(video)
            words = [[1, 1.4, 'Hello'], [1.4, 2, 'there.'], [5, 5.3, 'Oh'], [5.3, 5.6, 'shit']]
            (out / 'words.json').write_text(json.dumps({'video': shorts.stamp(video), 'model': 'small', 'words': words}), encoding='utf-8')
            picture = Path(temp) / 'red square.png'
            shorts.run('-f', 'lavfi', '-i', 'color=red:s=400x400', '-frames:v', 1, picture)
            plan = out / 'plan.json'
            plan.write_text(json.dumps({'video': str(video), 'clips': [
                {'from': 1.2, 'to': 3, 'crop': 'whole', 'show': [{'at': 1.5, 'words': 'Nope', 'for': 1}]},
                {'from': 4.8, 'to': 6, 'crop': 20, 'show': [{'at': 5, 'picture': str(picture), 'for': 0.5, 'place': 'full'}]}]}), encoding='utf-8')
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                shorts.main(['make', str(plan)])
            length, sound = shorts.about(out / 'short.mp4')
            self.assertAlmostEqual(length, 3.2, delta=0.15)
            self.assertTrue(sound)
            colours = []
            for second in (2.3, 2.8):       # while the picture is there, and after it has gone
                shorts.run('-ss', second, '-i', out / 'short.mp4', '-frames:v', 1, '-vf', 'crop=40:40:500:200,scale=1:1',
                           '-f', 'rawvideo', '-pix_fmt', 'rgb24', out / 'dot')
                colours.append(tuple((out / 'dot').read_bytes()))
            self.assertTrue(colours[0][0] > 200 and max(colours[0][1:]) < 60, colours)
            self.assertFalse(colours[1][0] > 200 and max(colours[1][1:]) < 60, colours)
            self.assertIn('[on screen: Nope]', said.getvalue())
            self.assertIn('1 bleeped', said.getvalue())
            self.assertIn('Oh s**t', said.getvalue())
            self.assertTrue((out / 'look.jpg').exists())


if __name__ == '__main__':
    unittest.main()
