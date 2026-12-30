"""Draws the two graphics of the farm example. Copy this to start a drawing of your own.

    uv run --no-project --with pillow python examples/farm/draw.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT = HERE.parents[1] / 'font' / 'luckiest-guy.ttf'
NAVY, YELLOW, GREEN, WHITE = (20, 24, 40, 240), (255, 200, 60), (130, 225, 90), (255, 255, 255)


def board():
    """An empty board, with a see-through background, and the pen to draw on it"""
    picture = Image.new('RGBA', (1000, 460))
    pen = ImageDraw.Draw(picture)
    pen.rounded_rectangle((10, 10, 990, 450), 50, fill=NAVY, outline=YELLOW, width=10)
    return picture, pen


def words(pen, x, y, text, size, colour):
    pen.text((x, y), text, font=ImageFont.truetype(str(FONT), size), fill=colour, anchor='mm')


# One that stays as it is: a .png
picture, pen = board()
words(pen, 500, 140, 'FORKLIFT LICENCE', 88, WHITE)
words(pen, 500, 310, 'NOT FOUND', 140, (255, 112, 84))
picture.save(HERE / 'licence.png')

# One that moves: many pictures, saved as one .apng. The bar fills and the number counts up, then it holds
STEPS = 30
frames = []
for step in range(STEPS + 1):
    done = 1 - (1 - step / STEPS) ** 2       # quick at first, then slower
    picture, pen = board()
    words(pen, 500, 110, 'MUCK MOVED TODAY', 84, WHITE)
    pen.rounded_rectangle((90, 190, 910, 270), 40, fill=(60, 66, 90))
    pen.rounded_rectangle((90, 190, 90 + max(80, 820 * done), 270), 40, fill=GREEN)
    words(pen, 500, 355, f'{round(412 * done)} FORKFULS', 110, YELLOW)
    frames.append(picture)
frames[0].save(HERE / 'muck.apng', format='PNG', save_all=True, append_images=frames[1:], duration=40, loop=1, disposal=1, blend=0)
