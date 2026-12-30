# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["faster-whisper>=1.1", "imageio-ffmpeg>=0.6"]
# ///
"""Turn a long video into a Short. Everything here runs on your own computer, and your video is never changed.

    uv run shorts.py check                     is everything ready?
    uv run shorts.py words "my video.mp4"      type out every word, with its time
    uv run shorts.py look "my video.mp4" 12 95 save pictures from these seconds, to choose what to show
    uv run shorts.py make shorts/my-video/plan.json    make the Short
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT = HERE / 'font' / 'luckiest-guy.ttf'
WIDE, TALL, FPS = 1080, 1920, 30
LETTERS = 16      # the most letters in one subtitle at full size
COLOURS = {'yellow': 'FFC83C', 'white': 'FFFFFF', 'blue': '5ABEFF', 'green': '82E15A', 'pink': 'FF82CD', 'orange': 'FFA03C'}
SWEAR = re.compile(r"^(mother|bull|horse|dip|dumb|jack|god)?-?(fuck|shit|cunt|bitch|bastard|wank|twat|bollock|arse|asshole|piss|dickhead"
                   r"|bellend|slut|whore)|^(ass|asses|dick|dicks|cock|cocks|prick|pricks|knobhead|tits)$", re.I)


# Where a picture goes: how big it is made, and where it is put. Clear of the subtitles and of the buttons in the apps
PLACES = {'top': ('scale=860:560:force_original_aspect_ratio=decrease', '(W-w)/2:230'),
          'middle': ('scale=900:760:force_original_aspect_ratio=decrease', '(W-w)/2:(1220-h)/2+60'),
          'full': (f'scale={WIDE}:{TALL}:force_original_aspect_ratio=increase,crop={WIDE}:{TALL}', '0:0')}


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


def subtitles(words):
    """[[start, end, text]]: a few words at a time, with a new one at a pause or at the end of a sentence."""
    groups = []
    for start, end, word in words:
        last = groups[-1] if groups else None
        if (last and start - last[1] < 0.6 and len(last[2]) + 1 + len(word) <= LETTERS and not re.search(r'[.?!,]$', last[2])):
            last[1], last[2] = end, f'{last[2]} {word}'
        else:
            groups.append([start, end, word])
    for one, following in zip(groups, groups[1:]):     # stay up until the next one, if that is soon
        one[1] = following[0] if following[0] - one[1] < 0.4 else one[1] + 0.2
    return [[s, e, re.sub(r'(?<!\.)[.,]$', '', text)] for s, e, text in groups]


def snap(start, end, words):
    """Move a cut that lands inside a word to the edge of that word."""
    for a, b, _ in words:
        if a < start < b:
            start = a
        if a < end < b:
            end = b
    return start, end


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


def framing(crop):
    """The filter that makes the picture tall. crop is "middle", "left", "right", "whole", or 0 to 100 from left to right."""
    if crop == 'whole':
        return (f'split[a][b];[a]scale={WIDE}:{TALL}:force_original_aspect_ratio=increase,crop={WIDE}:{TALL},boxblur=30:2[back];'
                f'[b]scale={WIDE}:{TALL}:force_original_aspect_ratio=decrease[front];[back][front]overlay=(W-w)/2:(H-h)/2')
    place = {'left': 0, 'middle': 50, 'right': 100}.get(crop, crop)
    if isinstance(place, bool) or not isinstance(place, (int, float)) or not 0 <= place <= 100:
        raise Problem(f'"crop" has to be "middle", "left", "right", "whole" or a number from 0 to 100, not {crop!r}')
    return f'scale={WIDE}:{TALL}:force_original_aspect_ratio=increase,crop={WIDE}:{TALL}:(iw-ow)*{place / 100}:(ih-oh)/2'


def graphics(clip, start, end, number):
    """What to show on top of a clip: ([[start, end, words]], [[start, end, picture, place]]), timed from the start of the clip."""
    big, pictures = [], []
    for item in clip.get('show', []):
        at, seconds = item.get('at'), item.get('for', 2)
        if not isinstance(at, (int, float)) or not start - 0.5 <= at < end:
            raise Problem(f'Clip {number}: "at" in "show" is a second of the video, between {start:.1f} and {end:.1f}')
        if not isinstance(seconds, (int, float)) or seconds <= 0 or bool(item.get('words')) == bool(item.get('picture')):
            raise Problem(f'Clip {number}: each "show" needs "at", and "words" or "picture" (not both). "for" is how many seconds')
        begin = max(0, at - start)
        finish = min(begin + seconds, end - start)
        if item.get('words'):
            big.append([begin, finish, item['words']])
            continue
        picture, place = find(item['picture']), item.get('place', 'top')
        if picture.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
            raise Problem(f'A picture has to be a .png or a .jpg: {picture}')
        if place not in PLACES:
            raise Problem(f'"place" has to be one of {", ".join(PLACES)}, not {place!r}')
        pictures.append([begin, finish, picture, place])
    return big, pictures


def layers(pictures, first):
    """The filters that put pictures on [base], and end in [seen]. first is the number of the first picture among the inputs."""
    chain, under = '', 'base'
    for i, (start, end, _, place) in enumerate(pictures):
        size, spot = PLACES[place]
        chain += (f"[{first + i}:v]{size},format=rgba[pic{i}];"
                  f"[{under}][pic{i}]overlay={spot}:enable='between(t,{start:.3f},{end:.3f})'[on{i}];")
        under = f'on{i}'
    return f'{chain}[{under}]null[seen];'


def clock(seconds):
    hundredths = max(0, round(seconds * 100))
    return f'{hundredths // 360000}:{hundredths // 6000 % 60:02}:{hundredths // 100 % 60:02}.{hundredths % 100:02}'


def styled(lines, colour, big=()):
    """The subtitles, and any big words, as an .ass file."""
    if colour not in COLOURS:
        raise Problem(f'"colour" has to be one of {", ".join(COLOURS)}, not {colour!r}')
    red, green, blue = (COLOURS[colour][i:i + 2] for i in (0, 2, 4))
    top = ['[Script Info]', 'ScriptType: v4.00+', f'PlayResX: {WIDE}', f'PlayResY: {TALL}', 'WrapStyle: 0', 'ScaledBorderAndShadow: yes', '',
           '[V4+ Styles]', 'Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, '
           'Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
           f'Style: Say,Luckiest Guy,100,&H00{blue}{green}{red},&H00101010,&H80000000,0,1,9,3,2,60,60,620,1',
           'Style: Big,Luckiest Guy,150,&H00FFFFFF,&H00101010,&H80000000,0,1,12,5,8,60,60,260,1', '',
           '[Events]', 'Format: Layer, Start, End, Style, Text']
    for start, end, text in lines:
        text = re.sub(r'[{}\\\r\n]', '', ' '.join(star(w) for w in text.split())).upper()
        size = '' if len(text) <= LETTERS + 2 else r'{\fs%d}' % max(56, 100 * (LETTERS + 2) // len(text))
        top.append(f'Dialogue: 0,{clock(start)},{clock(end)},Say,{size}{text}')
    for start, end, text in big:
        text = re.sub(r'[{}\\\r\n]', '', ' '.join(star(w) for w in text.split())).upper()
        pop = r'{\fad(60,80)\fscx70\fscy70\t(0,120,\fscx100\fscy100)}'
        top.append(f'Dialogue: 1,{clock(start)},{clock(end)},Big,{pop}{text}')
    return '\n'.join(top) + '\n'


# ---------------------------------------------------------------- the commands

def folder(video):
    name = re.sub(r'[^\w-]+', '-', Path(video).stem.lower()).strip('-') or 'video'
    path = HERE / 'shorts' / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def find(video):
    path = Path(video).expanduser()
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


def words_command(args):
    video = find(args.video)
    length, sound = about(video)
    if not sound:
        raise Problem('This video has no sound, so there are no words to find.')
    out = folder(video)
    saved = out / 'words.json'
    if saved.exists() and not args.again:
        old = json.loads(saved.read_text(encoding='utf-8'))
        if old['video'] == stamp(video) and old['model'] == args.model:
            print(f'Done before: {out / "words.txt"}\nTo do it again, add --again')
            return
    from faster_whisper import WhisperModel
    print(f'Getting the "{args.model}" speech model. The first time, it is downloaded, which can take a few minutes.', flush=True)
    model = WhisperModel(args.model, device='cuda' if args.gpu else 'cpu', compute_type='int8')
    with tempfile.TemporaryDirectory() as temp:
        wav = Path(temp) / 'sound.wav'
        run('-i', video, '-map', '0:a:0', '-ac', 1, '-ar', 16000, wav)
        print(f'Listening to {length / 60:.0f} minutes of sound. You can leave it to it.', flush=True)
        heard, info = model.transcribe(samples(wav), word_timestamps=True, vad_filter=True, language=args.language)
        lines, words, told = [], [], 0
        for part in heard:
            lines.append(f'{part.start:.1f}-{part.end:.1f}  {part.text.strip()}')
            words += [[round(w.start, 2), round(w.end, 2), w.word.strip()] for w in part.words]
            if part.end > told + 60:
                told = part.end
                print(f'  {part.end / 60:.0f} of {length / 60:.0f} minutes', flush=True)
    if not words:
        raise Problem('No talking was found in this video.')
    (out / 'words.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    saved.write_text(json.dumps({'video': stamp(video), 'model': args.model, 'words': words}, ensure_ascii=False), encoding='utf-8')
    print(f'{len(words)} words, language: {info.language}\n{out / "words.txt"}')


def look_command(args):
    video = find(args.video)
    length, _ = about(video)
    out = folder(video)
    for second in args.seconds:
        if not 0 <= second < length:
            raise Problem(f'The video is {length:.0f} seconds long, so there is no second {second:g}')
        picture = out / f'look-{second:g}.jpg'
        run('-ss', second, '-i', video, '-frames:v', 1, '-vf', 'scale=960:-2', picture)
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


def make_command(args):
    path = Path(args.plan).resolve()
    plan = read_plan(path)
    video = find(plan['video'])
    length, sound = about(video)
    if not sound:
        raise Problem('This video has no sound.')
    saved = folder(video) / 'words.json'
    if not saved.exists():
        raise Problem(f'First run: uv run shorts.py words "{video}"')
    saved = json.loads(saved.read_text(encoding='utf-8'))
    if saved['video'][1] != video.stat().st_size:
        raise Problem(f'The video has changed since it was typed out. Run: uv run shorts.py words "{video}" --again')
    every, total, beeped, parts = saved['words'], 0, 0, []
    target = path.with_name('short.mp4')
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        shutil.copy(FONT, temp / FONT.name)
        for number, clip in enumerate(plan['clips'], 1):
            if clip['to'] > length + 0.5:
                raise Problem(f'Clip {number} ends at {clip["to"]:g}, but the video is only {length:.0f} seconds long')
            start, end = snap(clip['from'], min(clip['to'], length), every)
            here = [[a - start, b - start, w] for a, b, w in every if start <= (a + b) / 2 <= end]
            quiet = bleeps(here) if plan.get('bleep', True) else []
            lines = subtitles(correct(here, {**plan.get('fix', {}), **clip.get('fix', {})}))
            big, pictures = graphics(clip, start, end, number)
            (temp / 'clip.ass').write_text(styled(lines, plan.get('colour', 'yellow'), big), encoding='utf-8')
            print(f'\nClip {number}: {start:.1f} to {end:.1f}', flush=True)
            for a, _, text in lines:
                print(f'  {total + a:5.1f}  {" ".join(star(w) for w in text.split())}')
            for a, _, what, *_ in sorted(big + pictures, key=lambda one: one[0]):
                print(f'  {total + a:5.1f}  [on screen: {what.name if isinstance(what, Path) else what}]')
            when = '+'.join(f'between(t,{a:.3f},{b:.3f})' for a, b in quiet) or '0'
            graph = (f"[0:v:0]{framing(clip.get('crop', 'middle'))},fps={FPS},setsar=1[base];{layers(pictures, 1)}"
                     f"[seen]ass=clip.ass:fontsdir=.,format=yuv420p[v];"
                     f"[0:a:0]aresample=48000,aformat=channel_layouts=stereo,volume=0:enable='{when}'[talk];"
                     f"sine=f=1000:r=48000:d={end - start:.3f},aformat=channel_layouts=stereo,volume=0.4,"
                     f"volume=0:enable='not({when})'[beep];[talk][beep]amix=inputs=2:duration=first:normalize=0[a]")
            part = f'{number}.mkv'
            stills = [arg for p in pictures for arg in ('-loop', 1, '-framerate', FPS, '-t', f'{end - start:.3f}', '-i', p[2])]
            run('-ss', f'{start:.3f}', '-t', f'{end - start:.3f}', '-i', video, *stills, '-filter_complex', graph, '-map', '[v]', '-map', '[a]',
                '-t', f'{end - start:.3f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', 19, '-c:a', 'pcm_s16le', part, cwd=temp)
            parts.append(part)
            total, beeped = total + end - start, beeped + len(quiet)
        (temp / 'parts.txt').write_text(''.join(f"file '{p}'\n" for p in parts), encoding='utf-8')
        # -14 LUFS is about how loud most Shorts are
        run('-f', 'concat', '-i', 'parts.txt', '-c:v', 'copy', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-ar', 48000, '-c:a', 'aac',
            '-b:a', '192k', '-map_metadata', -1, '-movflags', '+faststart', 'short.mp4', cwd=temp)
        shutil.copy(temp / 'short.mp4', target)
    sheet = path.with_name('look.jpg')
    run('-i', target, '-vf', f'fps={10 / total:.5f},scale=216:-2,tile=5x2', '-frames:v', 1, sheet)
    print(f'\n{total:.0f} seconds, {beeped} bleeped\n{target}\n{sheet}')
    if total > 60:
        print('NOTE: over a minute. Most good Shorts are 35 to 50 seconds. What can go?')
    print('Now watch it all the way through, with the sound on, before you post it.')


def check_command(args):
    import faster_whisper  # noqa: F401  only to see that it is there
    if not FONT.exists():
        raise Problem(f'The font is missing: {FONT}. Download the whole folder again.')
    filters = subprocess.run([ffmpeg(), '-hide_banner', '-filters'], capture_output=True, text=True, errors='replace').stdout
    if not re.search(r'\bass\b', filters):
        raise Problem('This video tool cannot draw subtitles. Please open an issue and say which computer you have.')
    print('Everything is ready.')


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='Turn a long video into a Short, on your own computer.')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('check', help='is everything ready?').set_defaults(do=check_command)
    words = commands.add_parser('words', help='type out every word, with its time')
    words.add_argument('video')
    words.add_argument('--model', default='small', help='tiny and base are quicker, medium and large-v3-turbo hear better')
    words.add_argument('--language', help='such as en, if it guesses wrong')
    words.add_argument('--gpu', action='store_true', help='quicker, but needs an Nvidia card with CUDA set up')
    words.add_argument('--again', action='store_true', help='do it again')
    words.set_defaults(do=words_command)
    look = commands.add_parser('look', help='save pictures from the video')
    look.add_argument('video')
    look.add_argument('seconds', nargs='+', type=float)
    look.set_defaults(do=look_command)
    make = commands.add_parser('make', help='make the Short from a plan')
    make.add_argument('plan')
    make.set_defaults(do=make_command)
    args = parser.parse_args(argv)
    try:
        args.do(args)
    except Problem as problem:
        sys.exit(f'PROBLEM: {problem}')


if __name__ == '__main__':
    main()
