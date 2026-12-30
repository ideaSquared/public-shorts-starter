# Shorts Starter

Turn a long video into a Short. You say what your point is, it finds the moments, **you pick**, and it cuts a tall video with subtitles.

It works with gaming sessions, podcasts, streams, or you talking to your phone.

## Pick your way in

| | You need | It does |
|---|---|---|
| **1. Just the recipe** | Any chatbot, and any editing app | Finds the good moments. You cut them |
| **2. The whole thing** | [Claude Code](https://code.claude.com/docs/en/quickstart), which needs a paid plan | Finds them, cuts them, adds the subtitles, and graphics if you ask |
| **3. No AI chat at all** | To be fine with typing commands | You choose the moments, it does the rest. Free |

### 1. Just the recipe

1. Get your video typed out, with times. Many editing apps can do it.
2. Open [recipe.md](recipe.md), copy all of it, and paste it into your chatbot.
3. Paste the words after it.

### 2. The whole thing

1. Install [Claude Code](https://code.claude.com/docs/en/quickstart).
2. On this page, press the green **Code** button, then **Download ZIP**. Unzip it.
3. Open Claude Code in that folder, and type:

> Make a Short from "C:/Users/me/Videos/my video.mp4". My point is that this game is boring.

It asks before it installs anything, and shows you a list of moments to pick from. Then ask for changes in your own words:

> Put a big NOPE on screen when I say "every raid's the same".

> Show C:/Users/me/Pictures/cat.jpg when I mention the cat.

> Draw a scoreboard that says ME 0, SLUGS 1.

### 3. No AI chat at all

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), a free tool that fetches everything else. Then, in this folder:

```
uv run shorts.py check
uv run shorts.py words "my video.mp4"
```

Read `shorts/my-video/words.txt` and choose your moments. Copy `plan-example.json` to `shorts/my-video/plan.json`, put your times in, and run:

```
uv run shorts.py make shorts/my-video/plan.json
```

## Good to know

- **Your computer:** Windows, Mac or Linux. No special graphics card needed. Typing out the words can take as long as the video itself on an older computer.
- **The first time** it downloads a speech model of about half a gigabyte.
- **Your video stays with you.** The listening and the cutting happen on your computer. If you use a chatbot or Claude, the typed-out words go to that company, and so do any pictures from the video that it looks at.
- **It mishears things.** Read every subtitle. Swearing is bleeped, but only if it was heard, so listen to the end.
- **It cannot blur.** Leave out clips that show names, messages or addresses. Ask your friends before you post them.
- **OBS:** it listens to the first sound track, so make sure that everybody is on track 1.
- **Make it yours.** Every time something annoys you, tell Claude to write it down in the skill. That is the whole trick.

## Help

This is shared as it is. I use my own bigger version, and I cannot promise to answer questions or fix things. You are welcome to copy it and change it.

## Licence

[MIT](LICENSE): do what you like with it, and keep the notice. The font is Luckiest Guy, under the [Apache licence](font/LICENSE.txt).
