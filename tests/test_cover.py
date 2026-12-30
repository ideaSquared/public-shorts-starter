"""Run together with test_shorts.py: see the line at the top of it."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cover  # noqa: E402
import shorts  # noqa: E402
from PIL import Image  # noqa: E402


class Covers(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()

    def make(self, plan, name='cover-1'):
        file = self.folder / f'{name}.json'
        file.write_text(json.dumps(plan), encoding='utf-8')
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            cover.main([str(file)])
        with Image.open(file.with_suffix('.jpg')) as picture:
            return picture.convert('RGB'), said.getvalue()

    def picture(self, name, colour):
        Image.new('RGB', (1280, 720), colour).save(self.folder / name)
        return {'picture': name}

    def near(self, picture, at, colour):
        got = picture.getpixel((int(at[0] * picture.width), int(at[1] * picture.height)))
        self.assertTrue(all(abs(a - b) < 45 for a, b in zip(got, colour)), (at, got, colour))

    def test_the_box_is_all_in_the_picture_and_as_big_as_fits(self):
        for got, wanted in zip(cover.region((1000, 1000), (.2, .4, .2, .1), (200, 100)), (200, 400, 400, 500)):
            self.assertAlmostEqual(got, wanted)
        for box in ((0, 0, 1, 1), (.9, .9, .1, .1), (0, .5, .1, .5), (.3, 0, .02, .9)):
            for shape in ((1920, 1080), (1080, 1920)):
                left, top, right, bottom = cover.region((1280, 720), box, shape)
                self.assertTrue(left >= 0 and top >= 0 and right <= 1280.01 and bottom <= 720.01, (box, shape))
                self.assertAlmostEqual((right - left) / (bottom - top), shape[0] / shape[1], 3)

    def test_words_stay_in_their_box_whatever_they_are(self):
        for number, text in enumerate(('I', 'UNBELIEVABLE', 'gjpqy', 'WHO SAID\nYES?')):
            picture, _ = self.make({'colour': 'white', 'words': [{'text': text, 'box': [10, 20, 50, 40], 'colour': 'black'}]}, f'cover-{number}')
            dark = picture.convert('L').point(lambda n: 255 if n < 60 else 0).getbbox()
            left, top, right, bottom = (n / of for n, of in zip(dark, picture.size * 2))
            self.assertTrue(left >= .099 and top >= .199 and right <= .601 and bottom <= .601, (text, left, top, right, bottom))
            self.assertTrue(right - left > .45 or bottom - top > .36, f'{text} should fill the box one way')

    def test_a_moment_of_a_video_fills_the_cover(self):
        shorts.run('-f', 'lavfi', '-i', 'color=red:s=640x360:r=30:d=1', '-f', 'lavfi', '-i', 'color=blue:s=640x360:r=30:d=1',
                   '-filter_complex', 'concat', self.folder / 'v.mp4')
        for shape, size in cover.SHAPES.items():
            picture, _ = self.make({'shape': shape, 'video': 'v.mp4', 'pictures': [{'at': 1.5}]})
            self.assertEqual(picture.size, size)
            for at in ((.01, .01), (.5, .5), (.99, .99)):
                self.near(picture, at, (0, 0, 255))
        with self.assertRaisesRegex(SystemExit, 'second of the video'):
            self.make({'video': 'v.mp4', 'pictures': [{'at': 9}]})

    def test_before_and_after_are_beside_each_other_or_above_on_a_tall_one(self):
        both = [self.picture('red.png', 'red'), self.picture('blue.png', 'blue')]
        for shape, corner in (('wide', (.99, .01)), ('tall', (.01, .99))):
            picture, _ = self.make({'shape': shape, 'pictures': both})
            self.near(picture, (.01, .01), (255, 0, 0))
            self.near(picture, (.5, .5), (255, 255, 255))
            self.near(picture, corner, (0, 0, 255))
            self.near(picture, (.99, .99), (0, 0, 255))

    def test_what_is_hidden_cannot_be_read_and_the_rest_stays(self):
        stripes = Image.new('L', (1280, 720))
        stripes.putdata([255 * (x // 8 % 2) for _ in range(720) for x in range(1280)])
        stripes.save(self.folder / 'stripes.png')
        picture, _ = self.make({'pictures': [{'picture': 'stripes.png', 'hide': [[50, 0, 50, 100]]}]})
        shown, hidden = (picture.convert('L').crop((int(a * picture.width), 900, int(b * picture.width), 901)).getextrema()
                         for a, b in ((.1, .4), (.6, .9)))
        self.assertGreater(shown[1] - shown[0], 200)
        self.assertLess(hidden[1] - hidden[0], 25)

    def test_a_sticker_lets_what_is_behind_it_through(self):
        sticker = Image.new('RGBA', (300, 300))
        sticker.paste((0, 0, 255, 255), (0, 0, 300, 100))
        sticker.save(self.folder / 'sticker.png')
        picture, _ = self.make({'colour': 'red', 'stickers': [{'picture': 'sticker.png', 'box': [0, 0, 100, 100]}]})
        self.near(picture, (.5, .1), (0, 0, 255))
        self.near(picture, (.5, .8), (232, 64, 47))

    def test_it_says_what_cannot_be_read_or_is_covered(self):
        _, said = self.make({'words': [{'text': 'this is far too many words', 'box': [60, 80, 39, 18]}]})
        for part in ('6 words', 'too small', 'bottom right'):
            self.assertIn(part, said)
        _, said = self.make({'shape': 'tall', 'words': [{'text': 'HI', 'box': [10, 2, 80, 30]}]})
        self.assertIn('cut off', said)
        _, said = self.make({'words': [{'text': 'WHO SAID\nYES?', 'box': [4, 5, 56, 48]}]})
        self.assertNotIn('LOOK', said)

    def test_a_mistake_in_a_plan_is_said_in_plain_words(self):
        for plan, words in (({'shape': 'square'}, 'shape'), ({'colour': 'mud'}, 'mud'), ({'words': [{'text': 'A'}]}, 'box'),
                            ({'words': [{'box': [0, 0, 50, 50]}]}, 'text'), ({'pictures': [{'at': 3}]}, 'video'),
                            ({'pictures': [{'picture': 'gone.png'}]}, 'no file'), ({'font': 'wobbly'}, 'font'),
                            ({'stickers': [{'box': [0, 0, 50, 50]}]}, 'sticker')):
            with self.assertRaisesRegex(SystemExit, 'PROBLEM.*' + words):
                self.make(plan)


if __name__ == '__main__':
    unittest.main()
