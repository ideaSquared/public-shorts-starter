---
name: make-a-cover
description: Make covers (thumbnails) for a YouTube video or a Short, from the person's own video. Use when somebody says "make a thumbnail", "make a cover", "what picture should I use", "nobody clicks on my video", or says yes when they are offered a cover for a Short made with this kit.
---

# Make a cover

The cover is the picture that people see before they click. This makes three different ones for a long video, and one for a Short.
The person may never have used a terminal. Run the commands for them, say what is happening in plain words, and never ask them to edit a file.
Run everything from the folder that has `shorts.py` and `cover.py`. Their video is only read, never changed.

## Steps

1. **Ready?** `uv run shorts.py check`. If `uv` is missing, or it says something is wrong, follow step 1 of `../make-a-short/SKILL.md`.
2. **What is it?** Ask for the video, its title, and if it is a long video or a Short. If `words.txt` is there already, read it, and do not ask what you can find out.
3. **The idea.** Find the one moment that they would tell a friend about. For a long video choose three from the table below, each a **different reason to click**. For a Short, one.
   Say them in a line each, and go on: it is quicker to see them than to discuss them.
4. **The moments.** `uv run shorts.py look "<video>" <seconds>`, for about ten seconds around each idea, and look at the pictures. Choose a real expression, or the thing itself, sharp and big.
   Not a mouth half open in a word, not eyes closed, and not a picture with subtitles in it. Take it from the long recording, not from a finished Short.
   If no moment is good enough, ask if they have a photo.
5. **The plan.** Write one file for each, such as `cover-1-reaction.json`, in the video's folder in `shorts/`, as below.
   To find a box, `look` with `--grid` draws lines 10 percent apart.
6. **Make them.** `uv run cover.py shorts/<name>/cover-*.json`. A line with `LOOK` says what is probably wrong. Put it right.
7. **Check.** Look at `look-covers.jpg`. Under each cover is how small it is on a phone. There, can you still say who it is, what is happening and what the words are?
   Then open each one big: is a face covered, or cut off? Is there a name, a message, an address or a stranger? Hide it (below), or use another moment.
8. **Show them** the full path of each, what each one tests, which you would pick, and why. Then change what they ask for.
9. **Learn.** When they correct something that will matter next time, add one line to "What we have learned" below, and tell them.

## Which ideas

| Idea | Such as |
|---|---|
| **Before and after**: two pictures that differ at a glance, in colour too | An empty field, and a full farm: DAY 1, DAY 100 |
| **A face reacting** to it, big | Horror, next to: IT EXPLODED |
| **The thing itself**, no face | The bill on the table: £900?! |
| **A gag**: words that the picture contradicts | PERFECTLY FINE, over the crash |

- Three ideas, not one idea in three colours. Three that look alike teach nothing.
- **Three words or fewer**, four at most. Words that they said in the video are a good place to look.
- **Do not repeat the title.** People see the two together: the picture asks, and the title answers, or the other way round.
- One thing fills about half of the picture. Zoom in with `box`: three people close up, not ten far away. Leave out what does not help.
- Words go on the plainest part, clear of the face. In a colour that is not already behind them.
- **It has to be true.** People who feel tricked stop watching. A joke that nobody would take for real is fine. A number has to be right.

## The plan

`examples/farm/` has four, called `cover-` and something.

```
{
  "shape": "wide",
  "video": "C:/Users/me/Videos/my video.mp4",
  "pictures": [{"at": 812.4, "box": [30, 10, 60, 60]}],
  "words": [{"text": "PERFECTLY\nFINE", "box": [4, 8, 46, 60], "colour": "yellow"}]
}
```

Every box is `[left, top, width, height]` in percent. One in `pictures` is of the video, and one in `words` or `stickers` is of the cover.

| Key | What it is |
|---|---|
| `shape` | `wide` for a video, which is the usual, or `tall` for a Short |
| `video` | The full path. On Windows, write it with `/` |
| `pictures` | One, or two for a before and after. `at` is a second of the video. `"picture": "C:/.../me.jpg"` uses a photo instead |
| `box`, in a picture | What has to be seen: it is made as big as fits. Include the empty part where the words go. Leave it out for the whole picture |
| `hide`, in a picture | A list of boxes to blur past reading: `[[70, 5, 25, 10]]` |
| `dim`, in a picture | 0 to 90, to darken it so that the words stand out |
| `colour` | A plain colour behind everything, when there are no `pictures` |
| `words` | `text` is made as big as its `box` allows. `\n` starts a new line, and short lines give bigger letters. `colour` and `outline` can be left out |
| `stickers` | `{"picture": "arrow.png", "box": [40, 30, 20, 20]}`: something of theirs, or an arrow, a circle or a sign that you draw. It goes under the words |
| `font` | `chunky` (cartoon, the usual), `plain` (clean) or `tall` (narrow and heavy) |

The colours: `yellow`, `white`, `blue`, `green`, `pink`, `orange`, `black`, `red` and `navy`.

- **Drawing a sticker**: write a small script beside the plan that saves a .png with a see-through background, 1500 pixels wide or more.
  Run it with `uv run --no-project --with pillow python <script>`. Look at it before you use it. One is enough.
- **Keep clear**: on a wide one, the bottom right, where YouTube puts the length. On a tall one, the top and bottom eighth.
- **If they like how one looks**, use the same font and colours next time, so that people know their videos. Write it in "What we have learned".

## Putting it on

They do this themselves. YouTube's own pages said this on 30 December 2026. If it looks different, read the page again.

- **YouTube, long videos and Shorts**: in YouTube Studio on a computer, open the video or the Short, and upload the file under "Thumbnail". The account has to be [verified](https://support.google.com/youtube/answer/72431).
- **Testing three**: [YouTube can show up to three](https://support.google.com/youtube/answer/13861714), and keeps the one that gets the most watch time. It needs "advanced features", a computer, and up to two weeks.
  It is not for Shorts, private videos, or videos made for kids.
- **Other apps**: look for "cover" when they post. If it only lets them choose a moment of the video, tell them which one is closest.
- **Afterwards**, ask which one won, and write down why in "What we have learned".

## Never

- Change somebody's face or body, or show them somewhere that they were not. Zoom, colours, words and hiding things are fine.
- Use a picture from the internet, a logo or somebody else's cover, unless they may use it. "Like <a creator>" means the general look, such as big words and one face, and never a copy.
- Post it, or upload the picture anywhere.

## What we have learned

