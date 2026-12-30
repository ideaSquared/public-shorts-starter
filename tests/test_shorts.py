"""uv run --no-project --with imageio-ffmpeg --with opencv-python-headless --with pillow python -m unittest discover -s tests

No speech model is needed: the words are made up here.
"""
import array
import contextlib
import io
import json
import shutil
import subprocess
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

    def test_a_start_that_is_said_again_after_a_pause_is_found(self):
        self.assertEqual(shorts.said_twice(['It is free.', 'Bread rises,', 'bread rises in the warm.']), [(2, 'bread rises')])
        self.assertEqual(shorts.said_twice(['We tried it and it did...', 'It did that twice.']), [(1, 'it did')])
        self.assertEqual(shorts.said_twice(['I bake it.', 'It cools.', 'And we eat it.', 'And you?', '']), [])

    def test_sound_is_split_at_the_pauses(self):
        import numpy
        talk, pause, breath = numpy.full(16000, 0.2, numpy.float32), numpy.zeros(8000, numpy.float32), numpy.zeros(1600, numpy.float32)
        found = shorts.pieces(numpy.concatenate([talk, breath, talk, pause, talk]))
        self.assertEqual([[round(float(a), 1), round(float(b), 1)] for a, b in found], [[0, 2.2], [2.5, 3.7]])
        self.assertEqual(shorts.pieces(pause), [])

    def test_the_wait_is_said_in_minutes(self):
        self.assertEqual(shorts.time_left(600, 7800, 150), 'about 30 minutes left')
        self.assertEqual(shorts.time_left(7700, 7800, 1900), 'nearly done')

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
        # one that only touches the word before or after leaves it out
        self.assertEqual(shorts.snap(1.9, 4.1, [[1, 2, 'hello'], [4, 5, 'there']]), (2, 4))

    def test_subtitle_text_cannot_carry_commands(self):
        self.assertNotIn(r'{\b1}', shorts.styled([[0, 1, r'{\b1}hi']], 'yellow'))


class Card(unittest.TestCase):
    """Which part of the computer listens. No speech model and no graphics card is needed"""
    def words(self, *extra, ended=0, found=('Some card', 8192), env=None, wrong=None):
        with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(io.StringIO()) as said, contextlib.redirect_stderr(io.StringIO()):
            video = Path(temp) / 'a.mp4'
            video.write_bytes(b'x')
            with mock.patch.object(shorts, 'about', lambda v: (60, True)), mock.patch.object(shorts, 'folder', lambda v: Path(temp)), \
                    mock.patch.object(shorts, 'card', lambda: found), mock.patch.object(shorts, 'listen', side_effect=wrong) as self.listen, \
                    mock.patch.dict(shorts.os.environ, env or {}), \
                    mock.patch.object(shorts.subprocess, 'run', return_value=mock.Mock(returncode=ended)) as self.program:
                shorts.main(['words', str(video), *extra])
        return said.getvalue()

    def used(self):
        return self.listen.call_args.args[-2:]

    def test_the_processor_is_the_usual(self):
        self.words()
        self.program.assert_not_called()
        self.assertEqual(self.used(), (False, 'small'))

    def test_the_card_listens_in_a_program_of_its_own(self):
        self.words('--gpu', '--language', 'en')
        command = self.program.call_args.args[0]
        self.assertEqual(command[-2:], ['--language', 'en'])
        self.assertIn('nvidia-cudnn-cu12==9.*', command)
        self.listen.assert_not_called()

    def test_that_program_uses_the_better_model_if_it_fits(self):
        for memory, model in ((8192, 'turbo'), (2048, 'small')):
            self.words('--gpu', found=('Some card', memory), env={shorts.ON_CARD: '1'})
            self.program.assert_not_called()
            self.assertEqual(self.used(), (True, model))

    def test_the_processor_takes_over(self):
        self.assertIn('no Nvidia card', self.words('--gpu', found=None))
        self.assertEqual(self.used(), (False, 'small'))
        for ended in (1, 3221226505, -6):       # an error, and a crash on Windows and on Linux
            self.assertIn('starts again on the processor', self.words('--gpu', ended=ended))
            self.assertEqual(self.used(), (False, 'small'))

    def test_a_problem_with_the_video_is_not_tried_twice(self):
        with self.assertRaises(SystemExit) as end:
            self.words('--gpu', env={shorts.ON_CARD: '1'}, wrong=shorts.Problem('No talking'))
        self.assertEqual(end.exception.code, shorts.PROBLEM)
        with self.assertRaises(SystemExit):
            self.words('--gpu', ended=shorts.PROBLEM)
        self.listen.assert_not_called()

    def test_no_nvidia_card_is_not_an_error(self):
        for answer in (FileNotFoundError(), mock.Mock(stdout=''), mock.Mock(stdout='NVIDIA-SMI has failed')):
            with mock.patch.object(shorts.subprocess, 'run', side_effect=[answer]):
                self.assertIsNone(shorts.card())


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
        with self.assertRaisesRegex(shorts.Problem, 'boing'):       # it says which sounds there are
            shorts.graphics({'show': [{'at': 2, 'sound': 'bang'}]}, 1, 5, 1)
        with self.assertRaisesRegex(shorts.Problem, 'percent'):
            shorts.measured([90, 0, 20, 10], 'A box')
        with self.assertRaisesRegex(shorts.Problem, 'face'):
            shorts.arranged('middle', 'top left')

    def test_the_examples_are_good_plans(self):
        for path in (shorts.HERE / 'plan-example.json', *shorts.HERE.glob('examples/*/plan.json')):
            for number, clip in enumerate(shorts.read_plan(path)['clips'], 1):
                shorts.framing(clip['crop'])
                shorts.graphics(clip, clip['from'], clip['to'], number, path.parent)
                for blur in clip.get('blur', []):
                    shorts.measured(blur['box'], 'A box')


class Styles(unittest.TestCase):
    LINES = [[0, 1, 'just three of'], [1, 2, 'them, supercalifragilistic']]

    def ass(self, plan):
        look = shorts.looked(plan)
        return shorts.styled(self.LINES, look['colour'], [[0, 1, 'Nope', 'pop']], None, look)

    def test_no_style_looks_as_it_always_has(self):
        before = shorts.styled(self.LINES, 'yellow', [[0, 1, 'Nope', 'pop']])
        self.assertEqual(self.ass({}), before)
        self.assertIn('Style: Say,Luckiest Guy,100,&H003CC8FF,&H00101010,&H80000000,0,1,9,3,2,60,60,620,1\n', before)
        self.assertIn('Style: Big,Luckiest Guy,150,&H00FFFFFF,&H00101010,&H80000000,0,1,12,5,8,60,60,260,1\n', before)
        self.assertIn(r'{\fs69}THEM, SUPERCALIFRAGILISTIC', before)

    def test_every_style_works_and_keeps_the_safe_parts(self):
        names = [path.stem for path in shorts.STYLES.glob('*.md')]
        self.assertGreaterEqual(len(names), 4)
        for name in names:
            look = shorts.looked({'style': name})
            self.assertTrue((shorts.FONT.parent / shorts.FONTS[look['font']][1]).is_file(), name)
            said = shorts.styled(shorts.subtitles([[0, 1, 'Oh'], [1, 2, r'{\b1}'], [2, 3, 'shit.']], look['words']), look['colour'], look=look)
            self.assertNotIn(r'{\b1}', said, name)
            self.assertIn('S**T', said, name)
            self.assertNotIn('SHIT', said, name)
            self.assertNotIn('S**T.', said, name)
            self.assertIn(',60,60,620,1', said, name)      # clear of the buttons in the apps

    def test_the_plan_wins_over_the_style(self):
        self.assertEqual(shorts.looked({'style': 'Podcast clip'})['colour'], 'white')
        look = shorts.looked({'style': 'podcast-clip', 'colour': 'pink', 'crop': 20})
        self.assertEqual((look['colour'], look['crop'], look['font']), ('pink', 20, 'plain'))

    def test_a_few_words_at_a_time(self):
        words = [[n, n + 1, w] for n, w in enumerate('a b c d e'.split())]
        self.assertEqual([line[2] for line in shorts.subtitles(words, 2)], ['a b', 'c d', 'e'])

    def test_every_font_is_the_one_that_is_drawn(self):
        for name, (_, file, _) in shorts.FONTS.items():
            with tempfile.TemporaryDirectory() as temp:
                shutil.copy(shorts.FONT.parent / file, temp)      # if it is not found, another one is used, without saying so
                (Path(temp) / 'a.ass').write_text(shorts.styled([[0, 1, 'Hi']], 'yellow', look={**shorts.PLAIN, 'font': name}), encoding='utf-8')
                said = subprocess.run([shorts.ffmpeg(), '-v', 'verbose', '-f', 'lavfi', '-i', 'color=s=320x180:d=0.1', '-vf',
                                       'ass=a.ass:fontsdir=.', '-f', 'null', '-'], cwd=temp, capture_output=True, text=True,
                                      encoding='utf-8', errors='replace').stderr
                picked = [line.lower() for line in said.splitlines() if 'fontselect:' in line]
                self.assertTrue(picked and Path(file).stem.split('-')[0] in picked[0].split('->')[1].replace('luckiestguy', 'luckiest'), said[-2000:])

    def test_mistakes_in_styles_are_explained(self):
        with self.assertRaisesRegex(shorts.Problem, 'gaming-with-facecam, podcast-clip'):
            shorts.looked({'style': '../README'})
        for key, value in (('size', 900), ('words', 0), ('place', 'top'), ('font', 'comic'), ('outline', 'red')):
            with self.assertRaisesRegex(shorts.Problem, key):
                shorts.looked({key: value})
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'STYLES', Path(temp)):
            for text in ('no settings', '```json\n{"color": "white"}\n```\n', '```json\n{"size": \n```\n'):
                (Path(temp) / 'mine.md').write_text(text, encoding='utf-8')
                with self.assertRaisesRegex(shorts.Problem, 'styles/mine.md'):
                    shorts.looked({'style': 'mine'})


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


class Several(unittest.TestCase):
    def test_each_plan_has_its_own_names(self):
        for plan, short, look in (('plan', 'short.mp4', 'look.jpg'), ('plan-bad-luck', 'short-bad-luck.mp4', 'look-short-bad-luck.jpg'),
                                  ('plan-12', 'short-12.mp4', 'look-short-12.jpg'), ('cats', 'short-cats.mp4', 'look-short-cats.jpg')):
            self.assertEqual([p.name for p in shorts.outputs(Path(f'{plan}.json'))], [short, look])

    def test_a_bad_plan_does_not_stop_the_others(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            video = Path(temp) / 'long [1].mp4'
            shorts.run('-f', 'lavfi', '-i', 'testsrc2=s=640x360:r=30:d=4', '-f', 'lavfi', '-i', 'sine=f=220:d=4', '-shortest', video)
            video = video.resolve()
            out = shorts.folder(video)
            (out / 'words.json').write_text(json.dumps({'video': shorts.stamp(video), 'model': 'small', 'words': []}), encoding='utf-8')
            for name, start, end in (('plan-first', 0, 1), ('plan-oops', 2, 90), ('plan-second', 2, 4)):
                (out / f'{name}.json').write_text(json.dumps({'video': str(video), 'clips': [{'from': start, 'to': end}]}), encoding='utf-8')
            said = io.StringIO()
            with contextlib.redirect_stdout(said), self.assertRaises(SystemExit) as stopped:
                shorts.main(['make', str(out / 'plan-*.json')])      # as Windows passes it on
            self.assertRegex(str(stopped.exception.code), r'1 of 3 were not made[\s\S]*plan-oops\.json: Clip 1 ends at 90')
            self.assertEqual(sorted(p.name for p in out.glob('short*.mp4')), ['short-first.mp4', 'short-second.mp4'])
            self.assertAlmostEqual(shorts.about(out / 'short-first.mp4')[0], 1, delta=0.15)
            self.assertAlmostEqual(shorts.about(out / 'short-second.mp4')[0], 2, delta=0.15)
            self.assertTrue((out / 'look-short-first.jpg').exists() and (out / 'look-short-second.jpg').exists())
            with self.assertRaisesRegex(SystemExit, 'no plan here'):
                shorts.main(['make', str(out / 'nothing-*.json')])


class Phones(unittest.TestCase):
    def test_hdr_from_a_phone_keeps_its_colours(self):
        with tempfile.TemporaryDirectory() as temp:
            normal, phone = Path(temp) / 'normal.mp4', Path(temp) / 'phone.mp4'
            shorts.run('-f', 'lavfi', '-i', 'color=0xC08060:s=320x180:r=30:d=0.3,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709', normal)
            shorts.run('-i', normal, '-vf', 'zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt2020:t=arib-std-b67:m=bt2020nc:r=tv,format=yuv420p10le',
                       '-c:v', 'libx265', '-x265-params', 'log-level=none:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc', phone)
            self.assertEqual(shorts.colours(normal), '')
            self.assertIn('tonemap', shorts.colours(phone))
            shorts.run('-i', phone, '-frames:v', 1, '-vf', shorts.colours(phone) + 'scale=1:1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', Path(temp) / 'dot')
            red, green, blue = (Path(temp) / 'dot').read_bytes()
            self.assertTrue(red > 1.3 * green > 1.3 * 1.3 * blue, (red, green, blue))      # it was 192, 128, 96


class Extras(unittest.TestCase):
    """One picture with sharp black and white stripes, and one second of silence at a time"""

    def make(self, temp, clip, sound='anullsrc=r=48000:cl=stereo'):
        video = Path(temp) / 'stripes.mp4'
        shorts.run('-f', 'lavfi', '-i', 'color=white:s=1280x720:r=30:d=3', '-f', 'lavfi', '-i', sound, '-vf',
                   'drawgrid=w=8:h=720:t=4:c=black', '-t', 3, video)
        video = video.resolve()
        out = shorts.folder(video)
        (out / 'words.json').write_text(json.dumps({'video': shorts.stamp(video), 'model': 'small', 'words': [[0, .2, 'hi']]}), encoding='utf-8')
        (out / 'plan.json').write_text(json.dumps({'video': str(video), 'clips': [{'from': 0, 'to': 3, **clip}]}), encoding='utf-8')
        with contextlib.redirect_stdout(io.StringIO()):
            shorts.main(['make', str(out / 'plan.json')])
        return out / 'short.mp4'

    def pixels(self, short, second, box):
        dots = short.with_name('dots')
        shorts.run('-ss', second, '-i', short, '-frames:v', 1, '-vf', f'crop={box}', '-f', 'rawvideo', '-pix_fmt', 'gray', dots)
        return dots.read_bytes()

    def test_blur_hides_what_is_in_the_box_and_only_then(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            short = self.make(temp, {'blur': [{'box': [40, 40, 20, 20], 'from': 1, 'to': 2}]})
            spread = {when: max(p) - min(p) for when in (0.5, 1.5, 2.5) for p in [self.pixels(short, when, '120:120:480:900')]}
            self.assertGreater(spread[0.5], 150)
            self.assertLess(spread[1.5], 40)
            self.assertGreater(spread[2.5], 150)

    def test_blur_follows_what_moves_and_says_when_it_is_lost(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            shorts.run('-f', 'lavfi', '-i', 'testsrc2=s=160x90', '-frames:v', 1, temp / 'plate.png')
            # it goes across and down, gets bigger, and is taken away after three seconds
            shorts.run('-f', 'lavfi', '-i', 'testsrc=s=1280x720:r=30:d=4', '-loop', 1, '-t', 4, '-i', temp / 'plate.png', '-filter_complex',
                       "[0]hue=s=0,gblur=sigma=3[a];[1]scale=w='160*(1+t/6)':h=-2:eval=frame[b];[a][b]overlay=x='100+220*t':y='100+90*t':enable='lt(t,3)'", temp / 'v.mp4')
            pictures = list(shorts.frames(temp / 'v.mp4', 0, 4))
            box = shorts.measured([100 / 12.8, 100 / 7.2, 160 / 12.8, 90 / 7.2], '')
            places, lost = shorts.follow(pictures, box, 0, len(pictures) - 1, 0)
            for number in range(0, 88):
                t, (x, y, w, h) = number / 30, places[number]
                left, top, size = 100 + 220 * t, 100 + 90 * t, 1 + t / 6
                self.assertTrue(x * 1280 <= left + 4 and y * 720 <= top + 4 and (x + w) * 1280 >= left + 160 * size - 4
                                and (y + h) * 720 >= top + 90 * size - 4, (number, places[number]))
                self.assertLess(w * h, 0.06)
            self.assertEqual(len(lost), 1)
            self.assertTrue(88 < lost[0] < 105, lost)

    def test_blur_is_never_a_picture_early_or_late(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            video = Path(temp) / 'fast.mkv'     # 60 pictures a second, and something white that moves 6 percent of the width in each of ours
            shorts.run('-f', 'lavfi', '-i', 'color=black:s=1280x720:r=60:d=3', '-f', 'lavfi', '-i', 'color=white:s=20x60:r=60:d=3', '-f', 'lavfi', '-i',
                       'sine=f=220:r=48000', '-filter_complex', "[0][1]overlay=x='mod(floor(t*30+0.01)*80,1200)':y=330", '-t', 3, video)
            pictures = list(shorts.frames(video, 1.013, 1.5))
            white = [[int((p > 128).any(axis=0).nonzero()[0].min()) / 960] for p in pictures]
            real = shorts.follow
            places = {n: (x - 0.01, 0.42, 0.04, 0.16) for n, (x,) in enumerate(white)}
            out = shorts.folder(video)
            (out / 'words.json').write_text(json.dumps({'video': shorts.stamp(video), 'model': 'small', 'words': []}), encoding='utf-8')
            (out / 'plan.json').write_text(json.dumps({'video': str(video), 'clips': [
                {'from': 1.013, 'to': 2.513, 'crop': 'whole', 'blur': [{'box': [1, 1, 5, 5]}]}]}), encoding='utf-8')
            with mock.patch.object(shorts, 'follow', lambda *_: (places, [])), contextlib.redirect_stdout(io.StringIO()):
                shorts.main(['make', str(out / 'plan.json')])
            self.assertIs(shorts.follow, real)
            made = shorts.frames(out / 'short.mp4', 0, 1.4)
            brightest = [int(p.max()) for p in made]
            self.assertLess(max(brightest), 200, brightest)     # sharp, it is 235 or more. Spread out by the blur, it is much darker

    def test_every_move_and_a_moving_picture(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            moving = Path(temp) / 'moving.apng'     # black for half a second, then grey
            shorts.run('-f', 'lavfi', '-i', 'color=black:s=400x300:r=10:d=1', '-vf', "drawbox=c=gray:t=fill:enable='gte(t,0.5)'", '-f', 'apng', moving)
            show = [{'at': 1, 'picture': 'moving.apng', 'for': 1.8, 'place': 'middle', 'move': 'still'}]
            show = [{**show[0], 'picture': str(moving)}] + [{'at': 0.1, 'words': 'Hi', 'for': 0.5, 'move': move} for move in shorts.MOVES]
            show += [{'at': 0.1, 'picture': str(moving), 'for': 0.5, 'move': move} for move in shorts.MOVES]
            short = self.make(temp, {'show': show})
            early, late = (sum(p) / len(p) for when in (1.2, 1.8) for p in [self.pixels(short, when, '100:100:490:730')])
            self.assertLess(early, 40)
            self.assertTrue(90 < late < 170, late)

    def test_a_face_goes_on_top_and_graphics_stay_off_it(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            picture = Path(temp) / 'grey.png'
            shorts.run('-f', 'lavfi', '-i', 'color=gray:s=430x280', '-frames:v', 1, picture)
            # the corner is blurred, so a face from there is an even grey, and the rest of the video still has its stripes
            short = self.make(temp, {'face': [0, 75, 25, 25], 'crop': 'right', 'blur': [{'box': [0, 70, 30, 30]}],
                                     'show': [{'at': 1, 'picture': str(picture), 'for': 1, 'move': 'still'}]})
            head, body = (self.pixels(short, 0.5, box) for box in ('900:560:90:40', '900:560:90:645'))
            self.assertLess(max(head) - min(head), 60)
            self.assertGreater(max(body) - min(body), 150)
            covered, face = (self.pixels(short, 1.5, box) for box in ('700:400:190:725', '900:560:90:40'))
            self.assertLess(max(covered) - min(covered), 30)
            self.assertLess(max(face) - min(face), 60)

    def test_a_style_puts_the_words_in_the_middle_and_pictures_above_them(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            picture = Path(temp) / 'grey.png'
            shorts.run('-f', 'lavfi', '-i', 'color=gray:s=400x400', '-frames:v', 1, picture)
            video = Path(temp) / 'black.mp4'
            shorts.run('-f', 'lavfi', '-i', 'color=black:s=1280x720:r=30:d=2', '-f', 'lavfi', '-i', 'sine=f=220:d=2', '-shortest', video)
            video = video.resolve()
            out = shorts.folder(video)
            (out / 'words.json').write_text(json.dumps({'video': shorts.stamp(video), 'model': 'small', 'words': [[0, 2, 'MMMM']]}), encoding='utf-8')
            (out / 'plan.json').write_text(json.dumps({'video': str(video), 'style': 'rant', 'clips': [
                {'from': 0, 'to': 2, 'show': [{'at': 0, 'picture': str(picture), 'place': 'middle', 'move': 'still'}]}]}), encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()):
                shorts.main(['make', str(out / 'plan.json')])
            words, between, above, below = (max(self.pixels(out / 'short.mp4', 1, box)) for box in
                                            ('600:120:240:900', '600:30:240:805', '100:100:490:460', '600:200:240:1200'))
            self.assertGreater(words, 235)      # white, as the style says: yellow is darker than this in grey
            self.assertLess(between, 60)
            self.assertTrue(80 < above < 180, above)
            self.assertLess(below, 60)

    def test_sounds_stay_under_the_voice_however_quiet_it_is(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            for voice in (0.8, 0.05):
                show = {'at': 1.5, 'sound': 'fail', 'volume': 100}
                short = self.make(temp, {'show': [show]}, f"sine=f=220:r=48000,volume='if(lt(t,1.4),{voice},0)':eval=frame")
                talking, effect = shorts.loudness('-t', 1.2, '-i', short)[1], shorts.loudness('-ss', 1.5, '-i', short)[1]
                self.assertTrue(3 < talking - effect < 12, (voice, talking, effect))

    def test_a_finished_short_only_gets_what_is_added(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            video, plan = Path(temp) / 'finished.mp4', Path(temp) / 'plan.json'     # tall, silent, and never typed out
            shorts.run('-f', 'lavfi', '-i', 'color=0x204060:s=1080x1920:r=30:d=3', video)
            wanted = {'video': str(video), 'clips': [{'from': 0, 'to': 3, 'show': [{'at': 1.5, 'words': 'Hi', 'for': 1, 'sound': 'ding'}]}]}
            plan.write_text(json.dumps(wanted), encoding='utf-8')
            with self.assertRaisesRegex(SystemExit, 'subtitles'):
                shorts.main(['make', str(plan)])
            plan.write_text(json.dumps({**wanted, 'subtitles': False}), encoding='utf-8')
            with contextlib.redirect_stdout(io.StringIO()):
                shorts.main(['make', str(plan)])
            short = Path(temp) / 'short.mp4'
            before, during = (self.pixels(short, when, '900:300:90:200') for when in (0.8, 2))
            self.assertLess(max(before) - min(before), 20)
            self.assertGreater(max(during) - min(during), 150)
            self.assertGreater(shorts.loudness('-ss', 1.5, '-i', short)[1], shorts.loudness('-t', 1, '-i', short)[1] + 20)

    def test_a_sound_is_heard_when_it_should_be(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(shorts, 'HERE', Path(temp)):
            short = self.make(temp, {'show': [{'at': 1.5, 'sound': 'ding'}]})
            loud = []
            for start in (0.5, 1.5):
                shorts.run('-ss', start, '-t', 0.8, '-i', short, '-ac', 1, '-ar', 8000, '-f', 's16le', short.with_name('sound'))
                loud.append(max(abs(n) for n in array.array('h', short.with_name('sound').read_bytes())))
            self.assertLess(loud[0], 300)
            self.assertGreater(loud[1], 3000)


if __name__ == '__main__':
    unittest.main()
