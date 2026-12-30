# The farm example

A wide video goes in, and a Short comes out: [watch the finished one](finished.mp4).

| File | What it is |
|---|---|
| `farm.mp4` | The long video. It is only 29 seconds, so that you can try this quickly |
| `plan.json` | Which moments to use, and what to add to them |
| `draw.py` | Draws the two graphics: `licence.png`, which stays still, and `muck.apng`, which counts up |
| `cover-1-kevin.json` and three more | Three covers for the long video, and a tall one for the Short |
| `covers.jpg` | How those look, big and as small as on a phone |
| `finished.mp4` | What came out, made smaller |

What to look for:

- **Big words** that drop in (KEVIN) and shake (OW)
- **A moving graphic**: the bar fills and the number counts up
- **A picture** that slides in: the licence
- **Sounds** on all of them, and one by itself after "twice"
- **A facecam**: in the long video it is a small picture in the corner. In the Short it is on top, with the game below
- **Blur that follows**: the driver's face, all the way across the yard
- **Blur on a sign**: it says CORNFLAKES in the long video
- **A bleep**, with stars in the subtitles

## Make it yourself

In the folder that has `shorts.py`:

```
uv run shorts.py words examples/farm/farm.mp4
uv run shorts.py make examples/farm/plan.json
```

It makes `short.mp4` in this folder. Then change something in `plan.json`, such as `"OW"`, and run the second line again.

For the covers: `uv run cover.py examples/farm/cover-*.json`

Or ask Claude: *"Make the farm example, but blur the pig."*

The farm is from Muck In, a game that we are making, which is still an alpha. The voice is a computer's. The footage is here for you to try this tool with, and is not part of the MIT licence.
