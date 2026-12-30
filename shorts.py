# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["faster-whisper>=1.1", "imageio-ffmpeg>=0.6", "opencv-python-headless>=4.10"]
# ///
"""Turn a long video into a Short. Everything here runs on your own computer, and your video is never changed.

    uv run shorts.py check                     is everything ready?
    uv run shorts.py words "my video.mp4"      type out every word, with its time
    uv run shorts.py look "my video.mp4" 12 95 save pictures from these seconds, to choose what to show
    uv run shorts.py make shorts/my-video/plan.json    make the Short
    uv run shorts.py make shorts/my-video/plan-*.json  make several, one from each plan
    uv run shorts.py twice shorts/my-video/plan.json   is anything said twice, with a pause between?
"""
import argparse
import ctypes
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = HERE / 'font' / 'luckiest-guy.ttf'
WIDE, TALL, FPS = 1080, 1920, 30
FACE = 640        # how tall the face is, when it goes above the rest
LETTERS = 16      # the most letters in one subtitle at full size
COLOURS = {'yellow': 'FFC83C', 'white': 'FFFFFF', 'blue': '5ABEFF', 'green': '82E15A', 'pink': 'FF82CD', 'orange': 'FFA03C',
           'black': '101010'}
SWEAR = re.compile(r"^(mother|bull|horse|dip|dumb|jack|god)?-?(fuck|shit|cunt|bitch|bastard|wank|twat|bollock|arse|asshole|piss|dickhead"
                   r"|bellend|slut|whore)|^(ass|asses|dick|dicks|cock|cocks|prick|pricks|knobhead|tits)$", re.I)


# Where a picture goes: how big it is made, and where it is put. Clear of the subtitles and of the buttons in the apps
PLACES = {'top': ('scale=860:560:force_original_aspect_ratio=decrease', '(W-w)/2', '510-h/2'),
          'middle': ('scale=900:640:force_original_aspect_ratio=decrease', '(W-w)/2', '780-h/2'),
          'full': (f'scale={WIDE}:{TALL}:force_original_aspect_ratio=increase,crop={WIDE}:{TALL}', '(W-w)/2', '(H-h)/2')}
MOVES = ('pop', 'slide', 'drop', 'shake', 'still')
ON_CARD, PROBLEM = 'SHORTS_ON_CARD', 4     # set in the program that listens on the graphics card, and how it ends when the video is the problem
PICTURES = ('.png', '.jpg', '.jpeg', '.gif', '.apng')
SOUNDS = HERE / 'sounds'
STYLES = HERE / 'styles'
# The fonts for subtitles: the name in the font, its file, and how wide its letters are next to the first one
FONTS = {'chunky': ('Luckiest Guy', FONT.name, 1), 'plain': ('Poppins Bold', 'poppins-bold.ttf', 0.8), 'tall': ('Anton', 'anton.ttf', 0.6)}
# How the subtitles and the picture look when there is no style. A style, or the plan itself, can change any of these
PLAIN = {'font': 'chunky', 'colour': 'yellow', 'outline': 'black', 'thickness': 9, 'box': False, 'size': 100, 'place': 'low', 'words': None,
         'crop': 'middle'}
# Where a picture goes under a face, when the subtitles are in the middle of the screen
UNDER = ('scale=860:380:force_original_aspect_ratio=decrease', '(W-w)/2', '1310-h/2')


class Problem(Exception):
    """Something the person can put right. Shown without a traceback."""


# ---------------------------------------------------------------- words

def bare(word):
    return re.sub(r"[^\w'-]", '', word.lower())


def swears(word):
    return bool(SWEAR.search(re.sub(r"[^a-z-]", '', word.lower())))


def star(word):
    """FUCKING is F***ING, and SHIT is S**T"""
    if not swears(word):
        return word
    before, middle, after = re.match(r'(\W*)([\w-]+)(.*)', word).groups()
    tail = 3 if middle.lower().endswith('ing') and len(middle) > 5 else 1
    return before + middle[0] + '*' * (len(middle) - 1 - tail) + middle[-tail:] + after


def correct(words, fix):
    """Put right what was heard wrong. fix is {"what was heard": "what was said"}, and "" takes it out of the subtitles."""
    for heard, said in fix.items():
        want, out, i = [bare(w) for w in heard.split()], [], 0
        while i < len(words):
            piece = words[i:i + len(want)]
            if want and [bare(w[2]) for w in piece] == want:
                if said:
                    out.append([piece[0][0], piece[-1][1], said])
                i += len(want)
            else:
                out.append(words[i])
                i += 1
        words = out
    return words


def subtitles(words, most=None):
    """[[start, end, text]]: a few words at a time, with a new one at a pause or at the end of a sentence."""
    groups = []
    for start, end, word in words:
        last = groups[-1] if groups else None
        if (last and start - last[1] < 0.6 and len(last[2]) + 1 + len(word) <= LETTERS and not re.search(r'[.?!,]$', last[2])
                and (not most or len(f'{last[2]} {word}'.split()) <= most)):
            last[1], last[2] = end, f'{last[2]} {word}'
        else:
            groups.append([start, end, word])
    for one, following in zip(groups, groups[1:]):     # stay up until the next one, if that is soon
        one[1] = following[0] if following[0] - one[1] < 0.4 else one[1] + 0.2
    return [[s, e, re.sub(r'(?<!\.)[.,]$', '', text)] for s, e, text in groups]


def snap(start, end, words):
    """Move a cut that lands inside a word to the nearest edge of that word."""
    for a, b, _ in words:
        if a < start < b:
            start = a if start - a <= b - start else b
        if a < end < b:
            end = b if b - end <= end - a else a
    return start, end


def said_twice(texts):
    """Which pieces start with two or more words that the piece before ends with, or nearly ends with: [(number of the piece, the words)]"""
    found = []
    for number, (one, two) in enumerate(zip(texts, texts[1:]), 1):
        before, after = [bare(w) for w in one.split()][-6:], [bare(w) for w in two.split()]
        for many in (5, 4, 3, 2):
            if len(after) >= many and any(before[at:at + many] == after[:many] for at in range(len(before))):
                found.append((number, ' '.join(after[:many])))
                break
    return found


def pieces(sound, rate=16000):
    """Where there is sound between the pauses, as [start, end] in seconds."""
    import numpy
    step = rate // 50
    loud = numpy.sqrt((sound[:len(sound) // step * step].reshape(-1, step) ** 2).mean(1))
    if not loud.size or loud.max() < 0.001:
        return []
    found = []
    for at in numpy.flatnonzero(loud > loud.max() * 0.03) / 50:
        if found and at - found[-1][1] < 0.3:
            found[-1][1] = at + 0.02
        else:
            found.append([at, at + 0.02])
    return [[max(0, a - 0.1), b + 0.1] for a, b in found if b - a > 0.15]


def bleeps(words):
    """[(from, until)] for each swear. The time of a word often stops before the word does, so it is covered for half a second."""
    out = []
    for i, (start, end, word) in enumerate(words):
        if any(swears(part) for part in word.split()):
            limit = words[i + 1][0] - 0.03 if i + 1 < len(words) else start + 9
            out.append((max(0, start - 0.05), max(end, min(start + 0.5, limit)) + 0.03))
    return out


# ---------------------------------------------------------------- pictures

def ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        found = shutil.which('ffmpeg')
        if not found:
            raise Problem('Start it with "uv run shorts.py", not with "python shorts.py": uv fetches what it needs.')
        return found


def run(*args, cwd=None):
    done = subprocess.run([ffmpeg(), '-nostdin', '-hide_banner', '-v', 'error', '-y', *map(str, args)], cwd=cwd,
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if done.returncode:
        raise Problem('The video tool stopped:\n' + done.stderr.strip()[-1500:])


def about(video):
    """How long a video is, in seconds, and whether it has sound."""
    said = subprocess.run([ffmpeg(), '-nostdin', '-hide_banner', '-i', str(video)], capture_output=True, text=True,
                          encoding='utf-8', errors='replace').stderr
    length = re.search(r'Duration: (\d+):(\d+):([\d.]+)', said)
    if not length or 'Video:' not in said:
        raise Problem(f'This does not look like a video: {video}')
    hours, minutes, seconds = length.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds), 'Audio:' in said


def colours(video):
    """The start of the filters. New phones film in HDR, which turns grey on a normal screen unless it is converted."""
    said = subprocess.run([ffmpeg(), '-nostdin', '-hide_banner', '-i', str(video)], capture_output=True, text=True,
                          encoding='utf-8', errors='replace').stderr
    if not re.search(r'Video:.*(arib-std-b67|smpte2084)', said):
        return ''
    # smaller first, because this is slow work, but never smaller than a Short needs
    return (f"fps={FPS},scale=-2:'min(ih,{TALL})',zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
            'zscale=t=bt709:m=bt709:r=tv,format=yuv420p,')


def framing(crop, tall=TALL):
    """The filter that makes the picture tall. crop is "middle", "left", "right", "whole", or 0 to 100 from left to right."""
    if crop == 'whole':
        return (f'split[a][b];[a]scale={WIDE}:{tall}:force_original_aspect_ratio=increase,crop={WIDE}:{tall},boxblur=30:2[back];'
                f'[b]scale={WIDE}:{tall}:force_original_aspect_ratio=decrease[front];[back][front]overlay=(W-w)/2:(H-h)/2')
    place = {'left': 0, 'middle': 50, 'right': 100}.get(crop, crop)
    if isinstance(place, bool) or not isinstance(place, (int, float)) or not 0 <= place <= 100:
        raise Problem(f'"crop" has to be "middle", "left", "right", "whole" or a number from 0 to 100, not {crop!r}')
    return f'scale={WIDE}:{tall}:force_original_aspect_ratio=increase,crop={WIDE}:{tall}:(iw-ow)*{place / 100}:(ih-oh)/2'


def measured(box, what):
    """A box is [left, top, width, height] in percent of the video. This gives it as shares of 1."""
    if (not isinstance(box, list) or len(box) != 4 or any(isinstance(n, bool) or not isinstance(n, (int, float)) for n in box)
            or min(box) < 0 or min(box[2:]) < 1 or box[0] + box[2] > 100.01 or box[1] + box[3] > 100.01):
        raise Problem(f'{what} is [left, top, width, height] in percent of the video, such as [70, 5, 25, 10], not {box}')
    return [n / 100 for n in box]


def arranged(crop, face):
    """The filters from [safe] to [tall]. With a face, that goes on top, and the rest of the video under it."""
    if not face:
        return f'[safe]{framing(crop)}[tall];'
    left, top, width, height = measured(face, '"face"')
    return (f'[safe]split[cam][rest];[cam]crop=iw*{width:.4f}:ih*{height:.4f}:iw*{left:.4f}:ih*{top:.4f},'
            f'scale={WIDE}:{FACE}:force_original_aspect_ratio=increase,crop={WIDE}:{FACE},setsar=1[head];'
            f'[rest]{framing(crop, TALL - FACE)},setsar=1[body];[head][body]vstack[tall];')


def graphics(clip, start, end, number, beside=None):
    """What to add to a clip, timed from its start: ([[start, end, words, move]], [[start, end, picture, place, move]], [[start, sound, volume]])"""
    big, pictures, noises = [], [], []
    for item in clip.get('show', []):
        at, seconds = item.get('at'), item.get('for', 2)
        words, picture, noise = item.get('words'), item.get('picture'), item.get('sound')
        if not isinstance(at, (int, float)) or not start - 0.5 <= at < end:
            raise Problem(f'Clip {number}: "at" in "show" is a second of the video, between {start:.1f} and {end:.1f}')
        if not isinstance(seconds, (int, float)) or seconds <= 0 or (words and picture) or not (words or picture or noise):
            raise Problem(f'Clip {number}: each "show" needs "at", and "words", "picture" or "sound". Words and a picture need one each. '
                          '"for" is how many seconds')
        place = item.get('place', 'top')
        move = item.get('move', 'still' if place == 'full' else 'pop')
        if place not in PLACES or move not in MOVES:
            raise Problem(f'Clip {number}: "place" is one of {", ".join(PLACES)}, and "move" is one of {", ".join(MOVES)}')
        begin = max(0, at - start)
        finish = min(begin + seconds, end - start)
        if words:
            big.append([begin, finish, words, move])
        if picture:
            picture = find(picture, beside)
            if picture.suffix.lower() not in PICTURES:
                raise Problem(f'A picture has to be one of {", ".join(PICTURES)}: {picture}')
            pictures.append([begin, finish, picture, place, move])
        if noise:
            volume = item.get('volume', 50)
            if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not 0 <= volume <= 100:
                raise Problem(f'Clip {number}: "volume" is a number from 0 to 100')
            ours = SOUNDS / f'{noise}.wav'
            if not ours.is_file() and not Path(noise).suffix:
                raise Problem(f'There is no sound called "{noise}". There is: {", ".join(sorted(s.stem for s in SOUNDS.glob("*.wav")))}')
            noises.append([begin, ours if ours.is_file() else find(noise, beside), volume])
    return big, pictures, noises


def source(picture, length):
    """How a picture is opened, so that it lasts for the whole clip."""
    kind = {'.gif': ['-ignore_loop', 0], '.apng': ['-f', 'apng']}.get(picture.suffix.lower(), ['-loop', 1, '-framerate', FPS])
    return [*kind, '-t', f'{length:.3f}', '-i', picture]


def layers(pictures, first, face=None):
    """The filters that put pictures on [base], and end in [seen]. first is the number of the first picture among the inputs."""
    chain, under = '', 'base'
    for i, (start, end, picture, place, move) in enumerate(pictures):
        size, x, y = UNDER if place == 'under' else PLACES[place]
        if face and place not in ('full', 'under'):
            y = '925-h/2'       # between the face and the subtitles
        since = f'(t-{start:.3f})'
        if move == 'pop':
            grow = f'min(1,0.6+0.4*max(0,{since})/0.13)'
            size += f",scale=w='max(2,iw*{grow})':h='max(2,ih*{grow})':eval=frame"
        elif move == 'slide':
            x += f'-W*pow(1-min(1,max(0,{since})/0.35),3)'
        elif move == 'drop':
            y += f'-H*pow(1-min(1,max(0,{since})/0.35),3)'
        elif move == 'shake':
            x += f'+16*sin(55*{since})'
        # one that moves by itself starts when it is shown. The others are there all along, and only become visible
        when = f'setpts=PTS-STARTPTS+{start:.3f}/TB,' if picture.suffix.lower() in ('.gif', '.apng') else ''
        chain += (f"[{first + i}:v]{when}fps={FPS},format=rgba,{size}[pic{i}];"
                  f"[{under}][pic{i}]overlay=x='{x}':y='{y}':enable='between(t,{start:.3f},{end:.3f})'[on{i}];")
        under = f'on{i}'
    return f'{chain}[{under}]null[seen];'


def size(video, start, filters):
    """How wide and tall the picture is after some filters, the right way up."""
    first = subprocess.run([ffmpeg(), '-nostdin', '-v', 'error', '-ss', f'{start:.3f}', '-i', str(video), '-frames:v', '1', '-vf', filters, '-c:v', 'pgm',
                            '-f', 'image2pipe', '-'], capture_output=True).stdout
    found = re.match(rb'P5\s+(\d+)\s+(\d+)', first)
    if not found:
        raise Problem(f'There is no picture at {start:.1f} seconds')
    return int(found[1]), int(found[2])


def frames(video, start, length):
    """Every picture of a part of the video, small and grey, to see where things are."""
    import numpy
    where = ['-ss', f'{start:.3f}', '-t', f'{length:.3f}', '-i', video]
    wide, tall = size(video, start, 'scale=960:-2')
    command = [ffmpeg(), '-nostdin', '-v', 'error', *map(str, where), '-vf', f'fps={FPS},scale={wide}:{tall}', '-pix_fmt', 'gray', '-f', 'rawvideo', '-']
    with subprocess.Popen(command, stdout=subprocess.PIPE) as reading:
        while len(data := reading.stdout.read(wide * tall)) == wide * tall:
            yield numpy.frombuffer(data, numpy.uint8).reshape(tall, wide)


class Follower:
    """Follows what is in a box from one picture to the next, also when it slowly grows, shrinks or turns."""

    def __init__(self, picture, box):
        tall, wide = picture.shape
        self.x, self.y = box[0] * wide, box[1] * tall
        self.w, self.h = max(8, box[2] * wide), max(8, box[3] * tall)
        self.first = self.last = self.cut(picture)
        self.first_w, self.size, self.speed, self.lost, self.missed = self.w, 1.0, (0, 0), False, 0

    def cut(self, picture):
        x, y = max(0, round(self.x)), max(0, round(self.y))
        return picture[y:max(y, round(self.y + self.h)), x:max(x, round(self.x + self.w))].copy()

    def search(self, picture, look, sizes):
        """The best place for `look` near where it should be now: (how alike, x, y, size)"""
        import cv2
        import numpy

        def letters(grey):
            """Only what is thin and bright, such as a name over a game, whatever is behind it"""
            return cv2.morphologyEx(grey, cv2.MORPH_TOPHAT, numpy.ones((7, 7), numpy.uint8))

        best = (-1, self.x, self.y, 1)
        near_x, near_y = max(24, self.w * 0.6), max(24, self.h * 0.6)
        guess_x, guess_y = self.x + self.speed[0], self.y + self.speed[1]
        for size in sizes:
            wide, tall = round(look.shape[1] * size), round(look.shape[0] * size)
            left, top = max(0, int(guess_x - near_x)), max(0, int(guess_y - near_y))
            area = picture[top:int(guess_y + tall + near_y), left:int(guess_x + wide + near_x)]
            if min(wide, tall) < 6 or area.shape[0] < tall or area.shape[1] < wide:
                continue
            sized = cv2.resize(look, (wide, tall))
            alike, thin = (numpy.nan_to_num(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED), nan=0, posinf=0, neginf=0)
                           for a, b in ((area, sized), (letters(area), letters(sized))))
            alike = numpy.maximum(alike, (alike + thin) / 2) - (0.01 if size != sizes[1] else 0)    # as big as it was, unless it is clear
            down, across = numpy.indices(alike.shape)       # of two that are as good, the nearer one
            far = numpy.hypot((across + left - guess_x) / near_x, (down + top - guess_y) / near_y)
            y, x = numpy.unravel_index(numpy.argmax(alike - 0.1 * far), alike.shape)
            if alike[y, x] - 0.1 * far[y, x] > best[0]:
                best = (float(alike[y, x] - 0.1 * far[y, x]), float(x + left), float(y + top), size)
        return best

    def step(self, picture):
        """Where it is in the next picture, as shares of the picture: left, top, width, height."""
        tall, wide = picture.shape
        if not self.lost:
            # what it looked like at first does not drift away. What it looked like last copes with turning
            sure, x, y, size = self.search(picture, self.first, [self.size * n for n in (0.97, 1, 1.03)])
            if sure < 0.75:
                again = self.search(picture, self.last, (0.98, 1, 1.02))
                if again[0] > sure + 0.05:
                    sure, x, y, size = *again[:3], self.size * again[3]
            if sure > 0.45:
                self.speed = (0.5 * self.speed[0] + 0.5 * (x - self.x), 0.5 * self.speed[1] + 0.5 * (y - self.y))
                self.h, self.w = self.h * size / self.size, self.w * size / self.size
                self.x, self.y, self.size, self.missed = x, y, size, 0
                if sure < 0.9 and 0 <= x and 0 <= y and x + self.w <= wide and y + self.h <= tall:
                    self.last = self.cut(picture)
            else:       # hidden for a moment: carry on the way it was going, with a bigger box
                self.x, self.y, self.missed = self.x + self.speed[0], self.y + self.speed[1], self.missed + 1
                self.lost = self.missed > FPS // 3
        # some room round it, and more when it moves fast or cannot be seen well
        more = 0.12 + 0.05 * self.missed
        side, above = self.w * more + 3 + abs(self.speed[0]) / 2, self.h * more + 3 + abs(self.speed[1]) / 2
        return (self.x - side) / wide, (self.y - above) / tall, (self.w + 2 * side) / wide, (self.h + 2 * above) / tall


def follow(pictures, box, first, last, seen):
    """Where the box is in the pictures from `first` to `last`. `seen` is the one that it was measured in: ({number: box}, [numbers where it was lost])"""
    places, lost = {}, []
    for way in (range(seen, last + 1), range(seen - 1, first - 1, -1)):
        follower = Follower(pictures[seen], box)
        for number in way:
            places[number] = follower.step(pictures[number])
            if follower.lost:
                lost.append(number)
                break
        if follower.lost:       # stay where it was last seen, until the end
            for number in range(number, last + 1) if way.step > 0 else range(number, first - 1, -1):
                places[number] = places[lost[-1]]
    return places, lost


def mask(video, blurs, start, end, clip_start, to):
    """Save a video that is white where something has to be blurred. Returns the seconds of the video where something was lost."""
    import numpy
    pictures, lost = list(frames(video, start, end - start)), []
    tall, wide = pictures[0].shape
    boxes = [[] for _ in pictures]
    for blur, moves in blurs:
        box = measured(blur.get('box'), 'A "box" to blur')
        begin, finish = blur.get('from', start), blur.get('to', end)
        if not all(isinstance(n, (int, float)) for n in (begin, finish)) or begin >= finish:
            raise Problem('"from" and "to" of a blur are seconds of the video, with "to" after "from"')
        if finish <= start or begin >= end:
            continue
        top_number = len(pictures) - 1
        first, last = (min(top_number, max(0, round((n - start) * FPS))) for n in (begin, finish))
        if blur.get('follow', moves):
            seen = blur.get('from', clip_start)     # the second that the box was measured at
            if seen < start - 0.05:
                raise Problem(f'A blur that follows has to start inside its clip. Measure the box at {clip_start:g} seconds, and leave out "from"')
            places, gone = follow(pictures, box, first, last, min(last, max(first, round((seen - start) * FPS))))
            lost += [start + number / FPS for number in gone]
        else:
            places = {number: box for number in range(first, last + 1)}
        for number, (x, y, w, h) in places.items():
            boxes[number].append([max(0, round(n)) for n in (y * tall, (y + h) * tall, x * wide, (x + w) * wide)])
    with subprocess.Popen([ffmpeg(), '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', f'{wide}x{tall}', '-r', str(FPS), '-i', '-',
                           '-c:v', 'ffv1', str(to)], stdin=subprocess.PIPE) as writing:
        for here in boxes:
            white = numpy.zeros((tall, wide), numpy.uint8)
            for top, bottom, left, right in here:
                white[top:bottom, left:right] = 255
            writing.stdin.write(white.tobytes())
    if writing.returncode:
        raise Problem('The video tool stopped while it made the blur.')
    return lost


def hide(number, wide, tall, start=''):
    """The filters that blur the video where the mask is white, from [0:v:0] to [safe]. number is the mask, among the inputs."""
    # made small and big again, so that nothing can be read in it, whatever size the video is.
    # Both count their pictures from 0, so that the blur is never a picture early or late
    count = f'settb=1/{FPS},setpts=N'
    return (f"[0:v:0]{start}fps={FPS},{count},format=yuv420p,split[keep][soft];"
            f"[soft]scale=48:-2:flags=area,gblur=sigma=0.8,scale={wide}:{tall}:flags=bicubic[big];"
            f"[{number}:v]{count},format=gray,scale={wide}:{tall}[white];[big][white]alphamerge[over];[keep][over]overlay=eof_action=repeat[safe];")


def loudness(*source, cwd=None):
    """How loud a sound is, in LUFS: (all of it, its loudest moment). -70 is silence."""
    said = subprocess.run([ffmpeg(), '-nostdin', '-hide_banner', '-nostats', *map(str, source), '-map', '0:a:0', '-af', 'apad=pad_dur=0.5,ebur128',
                           '-f', 'null', '-'], cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace').stderr
    every, moments = re.findall(r'\bI:\s*(-?[\d.]+) LUFS', said), re.findall(r'\bM:\s*(-?[\d.]+)', said)
    return max(-70, float(every[-1])) if every else -70, max([-70, *map(float, moments)])


def under(voice, noises):
    """The sounds, with how much to turn each one up or down, in dB. At volume 50 its loudest moment is 12 dB under the talking, and at 100 it is 6."""
    return [[start, sound, voice - 12 + 20 * math.log10(volume / 50) - loudness('-i', sound)[1]] for start, sound, volume in noises if volume]


def noise_filters(noises, first, length):
    """The filters that add sounds to [voice], and end in [a]."""
    chain, names = '', ''
    for i, (start, _, gain) in enumerate(noises):
        chain += (f'[{first + i}:a:0]aresample=48000,aformat=channel_layouts=stereo,volume={gain:.1f}dB,'
                  f'adelay={round(start * 1000)}:all=1,atrim=end={length:.3f}[n{i}];')
        names += f'[n{i}]'
    return f'{chain}[voice]{names}amix=inputs={len(noises) + 1}:duration=first:normalize=0[a]'


def clock(seconds):
    hundredths = max(0, round(seconds * 100))
    return f'{hundredths // 360000}:{hundredths // 6000 % 60:02}:{hundredths // 100 % 60:02}.{hundredths % 100:02}'


def looked(plan):
    """How this plan looks: the plain look, then its style on top, then what the plan says itself."""
    look, name = dict(PLAIN), plan.get('style')
    if name is not None:
        names = sorted(path.stem for path in STYLES.glob('*.md'))
        file = str(name).strip().lower().replace(' ', '-')
        if file not in names:
            raise Problem(f'There is no style called "{name}". There is: {", ".join(names)}')
        # a style is words for the AI to follow, with one block of settings in it for this tool
        block = re.search(r'^```json\s*$(.*?)^```', (STYLES / f'{file}.md').read_text(encoding='utf-8-sig'), re.M | re.S)
        try:
            settings = json.loads(block[1] if block else '')
        except json.JSONDecodeError:
            settings = None
        if not isinstance(settings, dict) or set(settings) - set(PLAIN):
            raise Problem(f'styles/{file}.md needs one ```json block, with only these settings: {", ".join(PLAIN)}')
        look.update(settings)
    look.update({key: plan[key] for key in PLAIN if key in plan})
    for key, choices in (('font', FONTS), ('colour', COLOURS), ('outline', COLOURS), ('place', ('low', 'middle'))):
        if look[key] not in tuple(choices):
            raise Problem(f'"{key}" has to be one of {", ".join(choices)}, not {look[key]!r}')
    for key, least, most in (('size', 60, 300), ('thickness', 0, 20), ('words', 1, 8)):
        number = look[key]
        if not (key == 'words' and number is None) and (not isinstance(number, int) or isinstance(number, bool) or not least <= number <= most):
            raise Problem(f'"{key}" has to be a whole number from {least} to {most}, not {number!r}')
    framing(look['crop'])
    return look


def styled(lines, colour, big=(), face=None, look=PLAIN):
    """The subtitles, and any big words, as an .ass file."""
    if colour not in COLOURS:
        raise Problem(f'"colour" has to be one of {", ".join(COLOURS)}, not {colour!r}')
    y = FACE + 60 if face else 260      # big words stay off the face
    text_colour, edge = ('&H00' + ''.join(COLOURS[name][i:i + 2] for i in (4, 2, 0)) for name in (colour, look['outline']))
    font, _, wider = FONTS[look['font']]
    most, room = look['size'], round((LETTERS + 2) * 100 / (look['size'] * wider))      # how many letters fit at full size
    box, shadow = (3, 0) if look['box'] else (1, 3)
    align = 5 if look['place'] == 'middle' else 2
    top = ['[Script Info]', 'ScriptType: v4.00+', f'PlayResX: {WIDE}', f'PlayResY: {TALL}', 'WrapStyle: 0', 'ScaledBorderAndShadow: yes', '',
           '[V4+ Styles]', 'Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, '
           'Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
           f'Style: Say,{font},{most},{text_colour},{edge},&H80000000,0,{box},{look["thickness"]},{shadow},{align},60,60,620,1',
           f'Style: Big,{font},{round(150 / wider ** 0.7)},&H00FFFFFF,&H00101010,&H80000000,0,1,12,5,8,60,60,{y},1', '',
           '[Events]', 'Format: Layer, Start, End, Style, Text']
    for start, end, text in lines:
        text = re.sub(r'[{}\\\r\n]', '', ' '.join(star(w) for w in text.split())).upper()
        size = '' if len(text) <= room else r'{\fs%d}' % max(56, most * room // len(text))
        top.append(f'Dialogue: 0,{clock(start)},{clock(end)},Say,{size}{text}')
    for start, end, text, move in big:
        text = re.sub(r'[{}\\\r\n]', '', ' '.join(star(w) for w in text.split())).upper()
        moves = {'pop': r'\fscx60\fscy60\t(0,130,\fscx100\fscy100)',
                 'slide': rf'\move(-700,{y},540,{y},0,250)',
                 'drop': rf'\move(540,-300,540,{y},0,250)',
                 'shake': ''.join(rf'\t({ms},{ms + 50},\frz{4 if ms % 100 else -4})' for ms in range(0, round((end - start) * 1000), 50)),
                 'still': ''}
        top.append(f'Dialogue: 1,{clock(start)},{clock(end)},Big,{{\\fad(60,80){moves[move]}}}{text}')
    return '\n'.join(top) + '\n'


# ---------------------------------------------------------------- the commands

def folder(video):
    name = re.sub(r'[^\w-]+', '-', Path(video).stem.lower()).strip('-') or 'video'
    path = HERE / 'shorts' / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def find(name, beside=None):
    """The full path of a file. One in a plan can also be named from the folder that the plan is in."""
    path = Path(name).expanduser()
    if beside and not path.is_file():
        path = beside / path
    if not path.is_file():
        raise Problem(f'There is no file here: {path}')
    return path.resolve()


def stamp(video):
    return [str(video), video.stat().st_size, int(video.stat().st_mtime)]


def samples(wav):
    """The sound as numbers. The speech library can open files too, but a new version of what it uses for that broke it."""
    import numpy
    with wave.open(str(wav)) as sound:
        return numpy.frombuffer(sound.readframes(sound.getnframes()), numpy.int16).astype(numpy.float32) / 32768


def time_left(done, length, spent):
    """How much longer the listening takes, in words. `done` and `length` are seconds of the video, `spent` is seconds of waiting."""
    minutes = math.ceil((length - done) * spent / done / 60)
    return 'nearly done' if minutes < 2 else f'about {minutes} minutes left'


def card():
    """The name of the Nvidia graphics card and its memory in MB, or None. The speech library cannot use any other make."""
    try:
        said = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader,nounits'],
                              capture_output=True, text=True, errors='replace', timeout=30)
        name, memory = said.stdout.splitlines()[0].rsplit(',', 1)
        return name.strip(), int(memory)
    except (OSError, subprocess.TimeoutExpired, IndexError, ValueError):
        return None


def nvidia_parts():
    """Let the speech library find the Nvidia parts that uv fetched."""
    for place in sys.path:
        for found in sorted(Path(place or '.').glob('nvidia/*/bin')):               # Windows
            os.add_dll_directory(str(found.resolve()))
            os.environ['PATH'] = f'{found.resolve()}{os.pathsep}{os.environ["PATH"]}'
        for found in sorted(Path(place or '.').glob('nvidia/*/lib/lib*.so.*')):     # Linux
            ctypes.CDLL(str(found), mode=ctypes.RTLD_GLOBAL)


def on_the_card(args, video):
    """Listen on the graphics card, in a program of its own: it needs more parts, and a card that will not do can end the program. True if it worked."""
    if not card():
        print('There is no Nvidia card here that can be used, so this uses the processor.', flush=True)
        return False
    command = [os.environ.get('UV') or 'uv', 'run', '--with', 'nvidia-cublas-cu12==12.*', '--with', 'nvidia-cudnn-cu12==9.*',
               str(HERE / 'shorts.py'), 'words', str(video), '--gpu', '--again']
    for name in ('model', 'language'):
        if getattr(args, name):
            command += [f'--{name}', getattr(args, name)]
    print('Using the graphics card. The first time, about 3 GB is downloaded.', flush=True)
    try:
        ended = subprocess.run(command, env={**os.environ, ON_CARD: '1'}).returncode
    except OSError:
        ended = None
    if ended == PROBLEM:        # it has said what is wrong with the video, and the processor would find the same
        sys.exit(1)
    if ended != 0:
        print('The graphics card did not work, so this starts again on the processor.', flush=True)
    return ended == 0


def words_command(args):
    video = find(args.video)
    length, sound = about(video)
    if not sound:
        raise Problem('This video has no sound, so there are no words to find.')
    out = folder(video)
    saved = out / 'words.json'
    if saved.exists() and not args.again:
        old = json.loads(saved.read_text(encoding='utf-8'))
        if old['video'] == stamp(video) and args.model in (None, old['model']):
            print(f'Done before: {out / "words.txt"}\nTo do it again, add --again')
            return
    if args.gpu and ON_CARD in os.environ:
        found = card()
        try:
            return listen(video, length, args.language, True, args.model or ('turbo' if found and found[1] > 3500 else 'small'))
        except Problem as problem:
            print(f'PROBLEM: {problem}', file=sys.stderr)
            sys.exit(PROBLEM)
    if not (args.gpu and on_the_card(args, video)):
        listen(video, length, args.language, False, args.model or 'small')


def listen(video, length, language, on_card, name):
    if on_card:
        nvidia_parts()
    from faster_whisper import WhisperModel
    print(f'Getting the "{name}" speech model. The first time, it is downloaded, which can take a few minutes.', flush=True)
    model = WhisperModel(name, device='cuda' if on_card else 'cpu', compute_type='int8_float16' if on_card else 'int8')
    with tempfile.TemporaryDirectory() as temp:
        wav = Path(temp) / 'sound.wav'
        run('-i', video, '-map', '0:a:0', '-ac', 1, '-ar', 16000, wav)
        print(f'Listening to {length / 60:.0f} minutes of sound. '
              + ('' if on_card else 'On an older computer that can take as long as the video. ')
              + 'You can do something else, but keep the computer awake.', flush=True)
        heard, info = model.transcribe(samples(wav), word_timestamps=True, vad_filter=True, language=language)
        began = time.monotonic()       # it has looked for the talking first, in all of the video, which would make the first guesses far too long
        lines, words, told = [], [], 0
        for part in heard:
            lines.append(f'{part.start:.1f}-{part.end:.1f}  {part.text.strip()}')
            words += [[round(w.start, 2), round(w.end, 2), w.word.strip()] for w in part.words]
            if part.end > told + 60:
                told = part.end
                print(f'  {part.end / 60:.0f} of {length / 60:.0f} minutes, {time_left(part.end, length, time.monotonic() - began)}', flush=True)
    if not words:
        raise Problem('No talking was found in this video.')
    out = folder(video)
    (out / 'words.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (out / 'words.json').write_text(json.dumps({'video': stamp(video), 'model': name, 'words': words}, ensure_ascii=False), encoding='utf-8')
    print(f'{len(words)} words, language: {info.language}\n{out / "words.txt"}')


def look_command(args):
    video = find(args.video)
    length, _ = about(video)
    print('This video is {:.1f} seconds long, {} wide and {} tall'.format(length, *size(video, 0, 'null')))
    out = folder(video)
    for second in args.seconds:
        if not 0 <= second < length:
            raise Problem(f'The video is {length:.0f} seconds long, so there is no second {second:g}')
        picture = out / f'look-{second:g}.jpg'
        run('-ss', second, '-i', video, '-frames:v', 1, '-vf',
            colours(video) + 'scale=960:-2' + (',drawgrid=w=iw/10:h=ih/10:c=yellow@0.7' if args.grid else ''), picture)
        print(picture)


def read_plan(path):
    try:
        plan = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise Problem(f'There is no plan here: {path}')
    except json.JSONDecodeError as error:
        raise Problem(f'The plan has a typing mistake on line {error.lineno}: {error.msg}')
    if not plan.get('video') or not plan.get('clips'):
        raise Problem('The plan needs "video" and at least one of "clips". See plan-example.json')
    for number, clip in enumerate(plan['clips'], 1):
        if not all(isinstance(clip.get(key), (int, float)) for key in ('from', 'to')) or not 0 <= clip['from'] < clip['to']:
            raise Problem(f'Clip {number} needs "from" and "to" in seconds, with "to" after "from"')
    return plan


def outputs(plan):
    """The Short and the pictures of it, named after the plan, so that one never replaces another."""
    if plan.stem == 'plan':
        return plan.with_name('short.mp4'), plan.with_name('look.jpg')
    name = 'short-' + plan.stem.removeprefix('plan-')
    return plan.with_name(f'{name}.mp4'), plan.with_name(f'look-{name}.jpg')     # look-12.jpg is a picture from "look"


def make_command(args):
    plans = []
    for name in args.plan:
        # Windows leaves a * for the program to fill in. A [ is only part of a name
        found = sorted(glob.glob(name.replace('[', '[[]'))) if '*' in name else [name]
        if not found:
            raise Problem(f'There is no plan here: {name}')
        plans += found
    if len(plans) == 1:
        return make_short(plans[0])
    wrong = []
    for plan in plans:
        print(f'\n---- {plan}', flush=True)
        try:
            make_short(plan)
        except Exception as error:      # the others are still made
            if not isinstance(error, Problem):
                traceback.print_exc()
            wrong.append(f'{plan}: {error}')
    if wrong:
        raise Problem(f'{len(wrong)} of {len(plans)} were not made.\n' + '\n'.join(wrong))


def make_short(plan_file):
    path = Path(plan_file).resolve()
    plan = read_plan(path)
    look = looked(plan)
    video = find(plan['video'], path.parent)
    length, sound = about(video)
    subtitled, saved = plan.get('subtitles', True), folder(video) / 'words.json'
    if saved.exists():
        saved = json.loads(saved.read_text(encoding='utf-8'))
    elif subtitled:
        raise Problem(f'First run: uv run shorts.py words "{video}"\nIf nobody talks in it, or it has subtitles already, put "subtitles": false in the plan')
    else:       # nothing to bleep or to move the cuts to
        saved = {'video': stamp(video), 'words': []}
        print('NOTE: the words were not typed out, so nothing is bleeped.')
    if saved['video'][1] != video.stat().st_size:
        raise Problem(f'The video has changed since it was typed out. Run: uv run shorts.py words "{video}" --again')
    every, total, beeped, parts, warnings = saved['words'], 0, 0, [], []
    (target, sheet), tidy = outputs(path), colours(video)
    voice = -24
    if any(item.get('sound') for clip in plan['clips'] for item in clip.get('show', [])):
        # how loud the talking is in all of the clips together, because the finished Short is turned up or down as a whole
        heard = [(clip['to'] - clip['from'], loudness('-ss', clip['from'], '-t', clip['to'] - clip['from'], '-i', video)[0]) for clip in plan['clips']]
        power = sum(long * 10 ** (loud / 10) for long, loud in heard) / sum(long for long, _ in heard)
        voice = 10 * math.log10(power) if power > 1e-6 else voice
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        shutil.copy(FONT.parent / FONTS[look['font']][1], temp)
        for number, clip in enumerate(plan['clips'], 1):
            if clip['to'] > length + 0.5:
                raise Problem(f'Clip {number} ends at {clip["to"]:g}, but the video is only {length:.0f} seconds long')
            start, end = snap(clip['from'], min(clip['to'], length), every)
            here = [[a - start, b - start, w] for a, b, w in every if start <= (a + b) / 2 <= end]
            quiet = bleeps(here) if plan.get('bleep', True) else []
            lines = subtitles(correct(here, {**plan.get('fix', {}), **clip.get('fix', {})}), look['words'])
            lines = lines if subtitled else []
            big, pictures, noises = graphics(clip, start, end, number, path.parent)
            noises = under(voice, noises)
            face = clip.get('face', plan.get('face'))
            clip.setdefault('crop', look['crop'])
            if look['place'] == 'middle':       # pictures keep out of the way of subtitles in the middle
                for picture in pictures:
                    if picture[3] != 'full':
                        picture[3] = 'under' if face else 'top'
            long = end - start
            # one for the whole video is something that stays put, such as a chat window. One in a clip follows what is in it
            blurs = [(blur, False) for blur in plan.get('blur', [])] + [(blur, True) for blur in clip.get('blur', [])]
            covers = 1 + len(pictures) + len(noises)
            for second in mask(video, blurs, start, end, clip['from'], temp / 'mask.mkv') if blurs else []:
                warnings.append(f'Clip {number}: the blur lost what it was following at {second:.1f} seconds of the long video, and stayed there. '
                                f'It may only have left the picture, so look at that moment. If it can still be seen, add another blur with "from": {second:.1f}')
            (temp / 'clip.ass').write_text(styled(lines, look['colour'], big, face, look), encoding='utf-8')
            print(f'\nClip {number}: {start:.1f} to {end:.1f}', flush=True)
            for a, _, text in lines:
                print(f'  {total + a:5.1f}  {" ".join(star(w) for w in text.split())}')
            extras = [(a, f'on screen: {words}') for a, _, words, _ in big] + [(a, f'on screen: {p.name}') for a, _, p, *_ in pictures]
            for a, what in sorted(extras + [(a, f'sound: {s.stem}') for a, s, _ in noises]):
                print(f'  {total + a:5.1f}  [{what}]')
            when = '+'.join(f'between(t,{a:.3f},{b:.3f})' for a, b in quiet) or '0'
            graph = (f"{hide(covers, *size(video, start, tidy + 'null'), tidy) if blurs else f'[0:v:0]{tidy}null[safe];'}{arranged(clip.get('crop', 'middle'), face)}[tall]fps={FPS},setsar=1[base];{layers(pictures, 1, face)}"
                     f"[seen]ass=clip.ass:fontsdir=.,format=yuv420p[v];"
                     f"{'[0:a:0]' if sound else 'anullsrc=r=48000,'}aresample=48000,aformat=channel_layouts=stereo,volume=0:enable='{when}'[talk];"
                     f"sine=f=1000:r=48000:d={long:.3f},aformat=channel_layouts=stereo,volume=0.4,"
                     f"volume=0:enable='not({when})'[beep];[talk][beep]amix=inputs=2:duration=first:normalize=0[voice];"
                     + noise_filters(noises, 1 + len(pictures), long))
            part = f'{number}.mkv'
            more = [arg for p in pictures for arg in source(p[2], long)] + [arg for n in noises for arg in ('-i', n[1])]
            more += ['-i', 'mask.mkv'] if blurs else []
            run('-ss', f'{start:.3f}', '-t', f'{long:.3f}', '-i', video, *more, '-filter_complex', graph, '-map', '[v]', '-map', '[a]',
                '-t', f'{long:.3f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', 19, '-c:a', 'pcm_s16le', part, cwd=temp)
            parts.append(part)
            total, beeped = total + long, beeped + len(quiet)
        (temp / 'parts.txt').write_text(''.join(f"file '{p}'\n" for p in parts), encoding='utf-8')
        # -14 LUFS is about how loud most Shorts are
        now = loudness('-f', 'concat', '-i', 'parts.txt', cwd=temp)[0]
        louder = min(20, -14 - now) if now > -60 else 0      # silence stays silence
        run('-f', 'concat', '-i', 'parts.txt', '-c:v', 'copy', '-af', f'volume={louder:.1f}dB,alimiter=limit=0.8:level=false', '-ar', 48000, '-c:a', 'aac',
            '-b:a', '192k', '-map_metadata', -1, '-movflags', '+faststart', 'short.mp4', cwd=temp)
        shutil.copy(temp / 'short.mp4', target)
    run('-i', target, '-vf', f'fps={10 / total:.5f},scale=216:-2,tile=5x2', '-frames:v', 1, sheet)
    print(f'\n{total:.0f} seconds, {beeped} bleeped\n{target}\n{sheet}')
    for warning in warnings:
        print(f'WARNING: {warning}')
    if total > 60:
        print('NOTE: over a minute. Most good Shorts are 35 to 50 seconds. What can go?')
    print('Now watch it all the way through, with the sound on, before you post it.')


def twice_command(args):
    """In a long recording the speech model writes a start that is said twice down once. So here each piece between two pauses is heard on its own."""
    path = Path(args.plan).resolve()
    plan = read_plan(path)
    video = find(plan['video'], path.parent)
    if not about(video)[1]:
        raise Problem('This video has no sound, so nothing is said twice.')
    import numpy
    from faster_whisper import WhisperModel
    saved = folder(video) / 'words.json'
    every = json.loads(saved.read_text(encoding='utf-8'))['words'] if saved.exists() else []
    model, found, total, quiet = WhisperModel('small', device='cpu', compute_type='int8'), 0, 0, numpy.zeros(8000, numpy.float32)
    with tempfile.TemporaryDirectory() as temp:
        for number, clip in enumerate(plan['clips'], 1):
            start, end = snap(clip['from'], clip['to'], every)
            wav = Path(temp) / f'{number}.wav'
            run('-ss', start, '-t', end - start, '-i', video, '-map', '0:a:0', '-ac', 1, '-ar', 16000, wav)
            sound = samples(wav)
            cuts = pieces(sound)
            texts = [' '.join(part.text.strip() for part in model.transcribe(
                numpy.concatenate([quiet, sound[int(a * 16000):int(b * 16000)], quiet]), language=args.language, condition_on_previous_text=False)[0]) for a, b in cuts]
            for at, words in said_twice(texts):
                found += 1
                print(f'Clip {number}, {total + cuts[at][0]:.1f} seconds into the Short, {start + cuts[at][0]:.1f} in the video: "{words}" twice?\n  {texts[at - 1]} | {texts[at]}', flush=True)
            total += end - start
    print(f'{found} to listen to. Some are meant.' if found else 'Nothing is said twice.')


def check_command(args):
    import cv2  # noqa: F401  only to see that they are there
    import faster_whisper  # noqa: F401
    if not FONT.exists():
        raise Problem(f'The font is missing: {FONT}. Download the whole folder again.')
    filters = subprocess.run([ffmpeg(), '-hide_banner', '-filters'], capture_output=True, text=True, errors='replace').stdout
    if not re.search(r'\bass\b', filters):
        raise Problem('This video tool cannot draw subtitles. Please open an issue and say which computer you have.')
    if 'zscale' not in filters:
        print('NOTE: HDR video, from newer phones, cannot be converted on this computer. Film with HDR off.')
    print('Everything is ready.')
    found = card()
    if found:
        print(f'Graphics card: {found[0]}. It can listen several times faster, with --gpu, after a download of about 3 GB, once.')
    else:
        print('Graphics card: no Nvidia one, so listening uses the processor. It cannot use AMD, Intel or Apple ones.')


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='Turn a long video into a Short, on your own computer.')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('check', help='is everything ready?').set_defaults(do=check_command)
    words = commands.add_parser('words', help='type out every word, with its time')
    words.add_argument('video')
    words.add_argument('--model', help='small is the usual, and turbo with --gpu. tiny and base are quicker, medium and turbo hear better')
    words.add_argument('--language', help='such as en, if it guesses wrong')
    words.add_argument('--gpu', action='store_true', help='use an Nvidia graphics card: quicker, and hears better. Fetches what it needs, about 3 GB, once')
    words.add_argument('--again', action='store_true', help='do it again')
    words.set_defaults(do=words_command)
    look = commands.add_parser('look', help='save pictures from the video')
    look.add_argument('video')
    look.add_argument('seconds', nargs='+', type=float)
    look.add_argument('--grid', action='store_true', help='draw lines, 10 percent apart, to find the box of a face, or of what to blur')
    look.set_defaults(do=look_command)
    make = commands.add_parser('make', help='make the Short from a plan, or one from each of several')
    make.add_argument('plan', nargs='+')
    make.set_defaults(do=make_command)
    twice = commands.add_parser('twice', help='is anything in a plan said twice, with a pause between?')
    twice.add_argument('plan')
    twice.add_argument('--language', help='such as en, if it guesses wrong')
    twice.set_defaults(do=twice_command)
    args = parser.parse_args(argv)
    try:
        args.do(args)
    except Problem as problem:
        sys.exit(f'PROBLEM: {problem}')


if __name__ == '__main__':
    main()
