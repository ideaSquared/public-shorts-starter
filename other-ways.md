# Other ways to use it

The easiest way is in the [README](README.md). These two do not need one of the AI apps listed there. Choose one.

## With any chatbot, and any editing app

The chatbot finds the good moments. You cut them yourself.

1. Get your video typed out, with times. Many editing apps can do it.
2. Open [recipe.md](recipe.md), copy all of it, and paste it into your chatbot.
3. Paste the typed-out words after it, and answer its questions.
4. Cut the moments that you picked in your editing app.

## By typing commands yourself

You choose the moments and write them in a small file. The tool makes the Short. It is free, and nothing leaves your computer.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), a free tool that fetches everything else.
2. [Download this kit](https://github.com/ideaSquared/public-shorts-starter/archive/refs/heads/main.zip), unzip it, and open a terminal in that folder.
3. See if everything is ready: `uv run shorts.py check`
4. Type out the words of your video: `uv run shorts.py words "my video.mp4"`
   With an Nvidia graphics card, add `--gpu`. It is much quicker, and downloads about 3 GB the first time.
5. Open `shorts/my-video/words.txt`, and choose your moments.
6. Copy `plan-example.json` to `shorts/my-video/plan.json`, and put in your video and your times. [Every setting is explained here](.claude/skills/make-a-short/SKILL.md#planjson).
7. Make the Short: `uv run shorts.py make shorts/my-video/plan.json`

For more Shorts from the same video, write more plans beside it. `plan-2.json` makes `short-2.mp4`, and nothing is replaced.
To make all of those in one go: `uv run shorts.py make shorts/my-video/plan-*.json`

For covers, write a small file for each, [as explained here](.claude/skills/make-a-cover/SKILL.md#the-plan). Then: `uv run cover.py shorts/my-video/cover-*.json`

If you record with OBS: it listens to the first sound track, so make sure that everybody is on track 1.
