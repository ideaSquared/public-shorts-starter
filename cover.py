# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["imageio-ffmpeg>=0.6", "pillow>=10.1"]
# ///
"""Make covers (thumbnails) for a video or a Short. Everything here runs on your own computer, and your video is never changed.

    uv run cover.py shorts/my-video/cover-*.json     make the covers, and one picture of them all, big and as small as on a phone
"""
import argparse
import glob
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

import shorts
from shorts import Problem

SHAPES = {'wide': (3840, 2160), 'tall': (2160, 3840)}       # what YouTube asks for
COLOURS = {**shorts.COLOURS, 'red': 'E8402F', 'navy': '17233F'}
SMALL = {'wide': (168, 94), 'tall': (106, 188)}             # about as small as people see them
MOST = 4            # words. More cannot be read in the second that somebody looks
READABLE = 0.09     # the least height of the letters, as a share of the shorter side of the cover


def colour(name):
    if name not in COLOURS:
        raise Problem(f'There is no colour called {name!r}. There is: {", ".join(COLOURS)}')
    return '#' + COLOURS[name]


def region(size, box, shape):
    """The part of a picture to use: all of the box, and as little as possible around it, in the shape that is needed."""
    (wide, tall), (left, top, width, height), ratio = size, box, shape[0] / shape[1]
    w = max(width * wide, height * tall * ratio)
    w = min(w, wide, tall * ratio)
    h = w / ratio
    x = min(max(0, (left + width / 2) * wide - w / 2), wide - w)
    y = min(max(0, (top + height / 2) * tall - h / 2), tall - h)
    return x, y, x + w, y + h


def opened(item, beside, temp):
    """A picture: a moment of a video, or a file."""
    if 'picture' in item:
        with Image.open(shorts.find(item['picture'], beside)) as picture:
            return ImageOps.exif_transpose(picture).convert('RGBA')
    video, at = shorts.find(item['video'], beside), item.get('at')
    length, _ = shorts.about(video)
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not 0 <= at < length:
        raise Problem(f'"at" is a second of the video, from 0 to {length:.0f}, not {at!r}')
    frame = temp / 'frame.png'
    shorts.run('-ss', at, '-i', video, '-frames:v', 1, '-vf', shorts.colours(video) + 'null', frame)
    with Image.open(frame) as picture:
        return picture.convert('RGBA')


def photo(item, shape, beside, temp):
    """One picture of the cover, with what is private hidden, filling its part of the cover."""
    picture = opened(item, beside, temp)
    for box in item.get('hide', []):
        left, top, width, height = shorts.measured(box, '"hide"')
        area = tuple(round(n) for n in (left * picture.width, top * picture.height, (left + width) * picture.width, (top + height) * picture.height))
        part = picture.crop(area)       # made of a few big blocks first, so that no letter can be guessed from the blur
        blocks = part.resize((max(1, part.width * 3 // max(part.size)), max(1, part.height * 3 // max(part.size))), Image.Resampling.BOX)
        picture.paste(blocks.resize(part.size, Image.Resampling.BICUBIC), area)
    area = region(picture.size, shorts.measured(item.get('box', [0, 0, 100, 100]), '"box"'), shape)
    picture = picture.resize(shape, Image.Resampling.LANCZOS, box=area).convert('RGB')
    picture = ImageEnhance.Contrast(ImageEnhance.Color(picture).enhance(1.15)).enhance(1.05)       # a small picture looks duller than a big one
    dim = item.get('dim', 0)
    if isinstance(dim, bool) or not isinstance(dim, (int, float)) or not 0 <= dim <= 90:
        raise Problem(f'"dim" is from 0 to 90, not {dim!r}')
    return ImageEnhance.Brightness(picture).enhance(1 - dim / 100)


def backdrop(plan, size, beside, temp):
    """What is behind the words: one picture, two beside each other (above each other on a tall one), or a plain colour."""
    pictures = plan.get('pictures', [])
    if not pictures:
        return Image.new('RGB', size, colour(plan.get('colour', 'yellow')))
    if len(pictures) > 2:
        raise Problem('A cover has one picture, or two for a before and after. More cannot be seen on a phone.')
    pictures = [{**({'video': plan['video']} if 'video' in plan else {}), **item} for item in pictures]
    if not all('picture' in item or 'video' in item for item in pictures):
        raise Problem('Each of "pictures" needs "at", with a "video" in the plan, or a "picture" of its own')
    if len(pictures) == 1:
        return photo(pictures[0], size, beside, temp)
    (wide, tall), lean, line = size, round(min(size) * 0.04), round(min(size) * 0.015)
    across = wide > tall
    part = (wide // 2 + lean, tall) if across else (wide, tall // 2 + lean)
    first, second = (photo(item, part, beside, temp) for item in pictures)
    cover = Image.new('RGB', size)
    cover.paste(first, (0, 0))
    edge = ([(wide // 2 + lean, 0), (wide // 2 - lean, tall)] if across else [(0, tall // 2 + lean), (wide, tall // 2 - lean)])
    mask = Image.new('L', size)
    ImageDraw.Draw(mask).polygon([*edge, (wide, tall), (wide, 0) if across else (0, tall)], fill=255)
    other = Image.new('RGB', size)
    other.paste(second, (wide - part[0], tall - part[1]))
    cover.paste(other, (0, 0), mask)
    ImageDraw.Draw(cover).line(edge, fill='white', width=line)
    return cover


def lettering(text, font, room):
    """The biggest letters that fit in the room, with their outline: (font, outline)."""
    drawing = ImageDraw.Draw(Image.new('L', (1, 1)))
    low, high = 10, 4000
    while high - low > 2:
        size = (low + high) // 2
        letters, line = ImageFont.truetype(str(font), size), round(size * 0.09)
        left, top, right, bottom = drawing.multiline_textbbox((0, 0), text, font=letters, stroke_width=line, spacing=size * 0.04, align='center')
        low, high = (size, high) if right - left <= room[0] and bottom - top <= room[1] else (low, size)
    return ImageFont.truetype(str(font), low), round(low * 0.09)


def write(cover, item, font):
    """Put words in their box, and say how tall the letters are."""
    text = str(item.get('text', '')).strip()
    if not text:
        raise Problem('Each of "words" needs "text"')
    left, top, width, height = shorts.measured(item.get('box'), 'The "box" of the words')
    room = width * cover.width, height * cover.height
    letters, line = lettering(text, font, room)
    layer = Image.new('RGBA', cover.size)
    drawing, how = ImageDraw.Draw(layer), {'font': letters, 'stroke_width': line, 'spacing': letters.size * 0.04, 'align': 'center'}
    a, b, c, d = drawing.multiline_textbbox((0, 0), text, **how)
    place = left * cover.width + (room[0] - (c - a)) / 2 - a, top * cover.height + (room[1] - (d - b)) / 2 - b
    drawing.multiline_text(place, text, fill=colour(item.get('colour', 'white')), stroke_fill=colour(item.get('outline', 'black')), **how)
    shadow = Image.new('RGBA', cover.size)
    shadow.putalpha(layer.getchannel('A').filter(ImageFilter.GaussianBlur(line / 2 + 1)).point(lambda n: n // 2))
    cover.paste(shadow, (0, line // 2), shadow)
    cover.paste(layer, (0, 0), layer)
    a, b, c, d = letters.getbbox('H')
    return d - b


def notes(plan, shape, sizes):
    """What is probably wrong, for somebody to look at."""
    said, words = [], plan.get('words', [])
    count = sum(len(item['text'].split()) for item in words)
    if count > MOST:
        said.append(f'{count} words. {MOST} or fewer can be read at a glance')
    for item, tall in zip(words, sizes):
        name = ' '.join(item['text'].split())
        left, top, width, height = item['box']
        if tall < READABLE * min(SHAPES[shape]):
            said.append(f'"{name}" is too small to read on a phone: give it a bigger box, or put it on two lines')
        if shape == 'wide' and left + width > 82 and top + height > 86:
            said.append(f'"{name}" goes into the bottom right, where YouTube puts the length')
        if shape == 'tall' and (top < 12.5 or top + height > 87.5):
            said.append(f'"{name}" is near the top or bottom, which can be cut off where covers are shown less tall: stay between 12.5 and 87.5')
    return said


def make(path):
    """Make one cover. Gives its shape, its file and the notes about it."""
    try:
        plan = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise Problem(f'There is no plan here: {path}')
    except json.JSONDecodeError as error:
        raise Problem(f'The plan has a typing mistake on line {error.lineno}: {error.msg}')
    shape = plan.get('shape', 'wide')
    if shape not in SHAPES:
        raise Problem(f'"shape" is "wide" for a video, or "tall" for a Short, not {shape!r}')
    if plan.get('font', 'chunky') not in shorts.FONTS:
        raise Problem(f'"font" is one of {", ".join(shorts.FONTS)}')
    font = shorts.FONT.parent / shorts.FONTS[plan.get('font', 'chunky')][1]
    with tempfile.TemporaryDirectory() as temp:
        cover = backdrop(plan, SHAPES[shape], path.parent, Path(temp))
        for item in plan.get('stickers', []):       # under the words
            left, top, width, height = shorts.measured(item.get('box'), 'The "box" of a sticker')
            if not item.get('picture'):
                raise Problem('Each of the "stickers" needs a "picture"')
            sticker = ImageOps.contain(opened({'picture': item['picture']}, path.parent, Path(temp)),
                                       (round(width * cover.width), round(height * cover.height)), Image.Resampling.LANCZOS)
            cover.paste(sticker, (round((left + width / 2) * cover.width - sticker.width / 2),
                                  round((top + height / 2) * cover.height - sticker.height / 2)), sticker)
        sizes = [write(cover, item, font) for item in plan.get('words', [])]
    target = path.with_suffix('.jpg')
    cover.save(target, quality=92)
    return shape, target, notes(plan, shape, sizes)


def sheet(covers, target):
    """All of them beside each other, and under each one how it looks on a phone, where a wide one has its length in the corner."""
    tall = 540
    big = [ImageOps.contain(Image.open(file), (960, tall)) for _, file in covers]
    page = Image.new('RGB', (sum(b.width for b in big) + 20 * (len(big) + 1), tall + 250), '#0f0f0f')
    x = 20
    for (shape, _), picture in zip(covers, big):
        page.paste(picture, (x, 20))
        small = picture.resize(SMALL[shape], Image.Resampling.LANCZOS)
        if shape == 'wide':
            drawing = ImageDraw.Draw(small)
            drawing.rounded_rectangle((132, 78, 164, 91), 3, fill='black')
            drawing.text((136, 79), '12:34', fill='white', font=ImageFont.truetype(str(shorts.FONT.parent / 'poppins-bold.ttf'), 9))
        page.paste(small, (x, tall + 40))
        x += picture.width + 20
    page.save(target, quality=92)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='Make covers for a video or a Short, on your own computer.')
    parser.add_argument('plan', nargs='+', help='such as shorts/my-video/cover-*.json')
    try:
        paths = []
        for name in parser.parse_args(argv).plan:
            found = sorted(glob.glob(name.replace('[', '[[]'))) if '*' in name else [name]     # Windows leaves a * for the program
            if not found:
                raise Problem(f'There is no plan here: {name}')
            paths += [Path(one).resolve() for one in found]
        covers = []
        for path in paths:
            try:
                shape, target, said = make(path)
            except Problem as problem:
                raise Problem(f'{path.name}: {problem}')
            covers.append((shape, target))
            print(target)
            for note in said:
                print(f'  LOOK: {note}')
        together = paths[0].with_name('look-covers.jpg')
        sheet(covers, together)
        print(f'All of them, and how small they are on a phone: {together}')
    except Problem as problem:
        sys.exit(f'PROBLEM: {problem}')


if __name__ == '__main__':
    main()
