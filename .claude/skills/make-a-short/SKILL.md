---
name: make-a-short
description: Turn a long video (gaming session, podcast, stream, phone recording) into a vertical Short with subtitles. Use when somebody says "make a Short", "clip this", "find the good bits", gives you a long video, or wants to change a Short made this way.
---

# Make a Short

The person may never have used a terminal. Run the commands for them, say what is happening in plain words, and never ask them to edit a file.
Run everything from the folder that has `shorts.py`. Their video is only read, never changed.

## Steps

1. **Ready?** Run `uv run shorts.py check`. If `uv` is missing, say what it is (a free tool that fetches the rest) and ask before you install it, with the command from https://docs.astral.sh/uv/getting-started/installation/
   It also says which graphics card there is. If it is an Nvidia one, tell them that it can listen several times faster and hears more words right, but needs one download of about 3 GB. Ask if they want that.
   If yes, add `--gpu` to every `words`. Write their answer in "What we have learned", so that you ask only once. With any other card, or none, do not offer it: it uses the processor.
2. **The point.** Ask what the Short should say, in one sentence: "This game is boring", "My cat hates me". Do not start without it. Also ask if anybody or anything has to stay out. (For several Shorts, the points come in step 4.)
3. **The words.** `uv run shorts.py words "<video>"`, in the background. **Before you start it, tell them that there is a wait**: often a quarter of the length of the video, and as long as the video on an old computer. With `--gpu` it is much shorter, after the download.
   If the card does not work, it says so and starts again on the processor by itself: tell them that it takes longer now.
   They can do something else, but the computer has to stay awake. After a few minutes it prints how long is left: pass that on. It is only done once for each video. Then read all of `words.txt`.
4. **They pick.** Choose about 15 moments by what is said, not by how loud it is: they prove the point, argue with it, or are funny to somebody who was not there.
   Show a numbered list: the time, the words, why it is good. Then STOP and wait for their numbers.
   **Several Shorts** ("give me five from this stream"): group the list by story. Each group is one Short, with its own point, taken from what they say.
   They pick the groups. No moment is in two of them. If only two are good, say so, and do not pad it out to five.
5. **Look.** `uv run shorts.py look "<video>" <seconds>` for each pick, and look at the pictures. Choose the crop, so that what matters is in the tall picture. If there is a facecam, see below.
   Watch for names, addresses, messages and faces that should not be seen. Say what you see, and blur it (below) or leave that clip out.
6. **The plan.** Write `plan.json` in the video's folder in `shorts/`, as below. For several, one each, such as `plan-bad-luck.json`.
   The words are typed out only once. Give each drawing and its script a name of its own.
7. **Make it.** `uv run shorts.py make shorts/<name>/plan.json`. Read the subtitles that it prints. If a line makes no sense, ask what was said. Do not guess.
   For several, `uv run shorts.py make shorts/<name>/plan-*.json` makes them all. If one was not made, put its plan right and make it again.
8. **Check.** If one person talks for most of it, run `uv run shorts.py twice shorts/<name>/plan.json`. It finds a start that is said twice with a pause between ("The best bit... The best bit is"), which `words.txt` shows only once.
   Use another take that is whole. If there is none, end one clip before the first try and start the next clip after it. Some are meant, and it misses some, so ask them to listen for it too.
   Look at `look.jpg`. Then give them the full path of `short.mp4`, and ask them to watch it with the sound on.
   `plan-bad-luck.json` makes `short-bad-luck.mp4` and `look-short-bad-luck.jpg`. Check each one, and give the full path of each.
9. **Learn.** When they correct something that will matter next time, add one line to "What we have learned" below, and tell them.

## A Short that is already cut

They have a finished Short, and only want something added: words, a picture, a sound, a blur. Skip the point and the picks, and keep their cut as it is.

1. `uv run shorts.py look "<video>" 1 5 10` says how long it is. Look at the pictures: has it subtitles already, and what must not be covered?
2. `uv run shorts.py words "<video>"`, if anybody talks in it. You need the times, to put things on the right word, and it is needed for bleeps.
3. One clip, from 0 to the end. If it has subtitles already, or nobody talks, put `"subtitles": false` beside `clips`.
4. Put graphics where their own text is not. The new one is saved as `short.mp4` beside the plan. Theirs is not changed.

It cannot take out what is already in the picture, such as old subtitles, or turn down music that is already mixed in.

## Finding the moments

- **What they marked comes first.** Look in `words.txt` for "clip that": the good bit is just before it. What they say between "start rant" and "end rant" is their opinion, and often the point.
  Leave those words themselves out of the Short.
- **Look at the pictures too**, from about 30 seconds before the line to 30 after. The story usually starts earlier than the line that you noticed, and people come back to a joke, which is often the best end.
- **Would a stranger get it**, who does not know the game or the people? Does the picture show it? A joke told over a menu or a loading screen is weak.
- **Say no when it is no.** Many recordings have three good moments, not 15. "Nothing in this one" is a good answer.
- **Somebody talking to a camera** often says a line twice. Use the last complete one, and cut the looking down before it.

## What makes it good

- One story, with a start, a middle and an end. Ten good moments are ten Shorts, not one.
- 35 to 50 seconds. Open on somebody reacting, not on an introduction.
- The clips can go in a new order, but never so that somebody seems to say something that they did not mean.
- A word that insults a group of people is cut out, not bleeped.
- Somebody is talking within the first half a second. Ask them which moment should open it.
- One point, once. Three moments that show the same thing are enough.
- The picture shows what is said, or plainly says the opposite. "I drove that perfectly fine", over the crash.
- Cut the waiting. A good line with a long gap in it can be two clips, with the gap left out. Never join words from different sentences into something that was not said.
- End on the laugh, or on a question that is easy to answer.

## Graphics and sounds

Offer them after the first version, or when they ask: "put a big NOPE there", "show my cat when I say cat". One or two in a Short.
Each lands on the word that it is about, and shows something that the video does not. All of them go in `show`:

- **Big words**: `{"at": 819.2, "words": "NOPE", "move": "shake", "sound": "bonk"}`. One to three words, and not the same ones as the subtitle.
- **A picture that they have**: `{"at": 819.2, "picture": "C:/.../cat.jpg", "place": "top", "move": "slide"}`. A `.gif` works too.
- **A drawing** (an arrow, a score, a chart, a sticker): draw it yourself as a .png with a see-through background, 1000 pixels wide or more.
  Write a small script beside the plan, and run it with `uv run --no-project --with pillow python <script>`. `font/luckiest-guy.ttf` matches the subtitles.
- **A drawing that moves** (a number counting up, a bar filling): the same, but save about 30 pictures as one `.apng`. `examples/farm/draw.py` shows how.
- **A sound by itself**: `{"at": 819.2, "sound": "record-scratch", "volume": 40}`. The sounds are in `sounds/`, and a file of their own works too.
  It is set from how loud the talking is: 12 dB under it at 50, which is the usual, and 6 dB under at 100.
  Put it just after a word, not on top of it.

Look at every drawing before you use it. Afterwards run `look` on `short.mp4` at those seconds, and see that nothing covers a face or the subtitles.
Do not take a picture or a sound from the internet unless they are allowed to use it. A number or a fact on screen has to be true: ask where it is from.

## Styles

A style is one file in `styles/`. It has a block of settings that `make` follows, for how it looks, and notes for you, for how the Short goes.
When they name one ("make it a rant"), read the whole file before you choose the moments, put `"style": "rant"` in the plan, and follow its notes.
What they ask for wins over the style. With no style, do as this page says.

**Their own style.** They describe it, or give you a finished Short of their own.

- **Described** ("big white words in the middle, one at a time, no sounds"): turn each thing into a setting or a note. Ask only about what would change it.
- **From a video file**: ask if they made it or may use it. Run `look` on a picture every second or two, and `words` on it for the pace
  (`words.json` has the time of every word). Write down what you see: the layout, how long it is, how often it cuts, how many words at a time,
  where they are, their colour and outline, and how graphics and sounds are used.
  Take only that. Never their footage, logo, voice, catchphrase or name. Do not download anybody's video, not even from a link.
- **"Like <a creator>"**: ask what they like about it, or describe the general features and check that you have it right.
  Name the style after the features (`big-middle-words`), never after a person, a channel or a brand.

Then save it as `styles/<name>.md`, in the same shape as the others, with a short name in small letters and hyphens. Show them one still
(make a short plan with one clip, and show `look.jpg`), change what they want, and tell them the name to ask for next time.

The settings in the block. Leave out what stays as usual. The same keys can go in a plan, and there they win.

| Setting | What it can be | Usual |
|---|---|---|
| `font` | `chunky` (cartoon), `plain` (clean) or `tall` (narrow and heavy) | `chunky` |
| `colour` | of the words: `yellow`, `white`, `blue`, `green`, `pink`, `orange` or `black` | `yellow` |
| `outline` | a colour from the same list | `black` |
| `thickness` | of the outline, 0 to 20 | 9 |
| `box` | `true` puts the words on a box in the outline colour | `false` |
| `size` | of the words, 60 to 300. A long line is made smaller to fit | 100 |
| `place` | `low` or `middle` | `low` |
| `words` | the most words at a time, 1 to 8 | as many as fit |
| `crop` | for clips that do not say: `middle`, `left`, `right`, `whole` or 0 to 100 | `middle` |

A font, a place or a colour that is not listed cannot be done. Say so, and use the nearest.

## Facecam

If their face is in a corner of a game or a screen, offer to put it on top, with the rest below. It suits most gaming Shorts.

1. `uv run shorts.py look "<video>" <seconds> --grid` draws lines 10 percent apart. Read the box of the camera off it: left, top, width, height.
   Take the inside of its border. Check it at a few seconds, because some people move their camera.
2. `"face": [2.5, 72.5, 25, 25]`, beside `clips`, is for every clip. `"face": null` in a clip shows that one without it.
3. Choose a `crop` that leaves the small camera out of the part below. Graphics move down by themselves, off the face.

It only works when the face is in the video itself, not in a file of its own.

## Blur

For a name, a message, an address, a number plate or a stranger's face.

1. `look` with `--grid`, as for the facecam, at the second where the blur starts. Read the box off it, close around the thing.
2. `"blur": [{"box": [70, 5, 25, 10], "from": 816, "to": 820}]`, in the clip. It **follows** what is in the box.
   The box has to be right at `from`. Without `from`, measure it at the `from` of the clip. Without `to`, it goes on to the end.
3. Something that stays in the same place on the screen, such as a chat window or a name in the corner: add `"follow": false`.
   Put it beside `clips` to have it in every clip. There it never follows.
4. If `make` warns that it lost something, look at that second. If it can still be seen, or comes back, add another blur from there.
5. Look at `short.mp4` for every half second that something is blurred. It can also follow the wrong thing without a warning.
   Tell them to check too: one picture is enough for somebody to read a name. If it does not hold, leave the clip out.

## Before they post it

Give them these with the finished Short. They check, and they post it.

- **Check first**: every name, face, address or message that can be seen, birthdays, home towns and phone numbers that are said, and who is in it that has not been asked.
- **Facts**: list anything said or shown that could be wrong, such as a number, a date or a price. Open the source and read it. If nothing backs it up, say so. If it holds, offer to show where it is from while it is said, such as "Source: Ofcom, 2026".
- **Listen on a phone speaker**, because that is how many people will hear it.
- **A cover**: ask if they want one. If yes, follow `../make-a-cover/SKILL.md`.
- **Words to post with it**, if they want them: a title, and a first line that does not repeat the Short. It must be true, and in their words, not an advert.
- **Afterwards**, if they come back with how it did: how many watched to the end says more than the views. Write down what worked in "What we have learned".

## Never

- Write their opinion for them, or make a voice that sounds like them.
- Post it, or upload the video anywhere.
- Use somebody else's video without asking if they are allowed to.

## plan.json

`examples/farm/plan.json` is a whole one, with everything in it.

| Key | What it is |
|---|---|
| `video` | The full path, or the name of a file beside the plan. On Windows, write it with `/` |
| `clips` | In the order they play. `from` and `to` are seconds of the video. A cut inside a word moves to the nearest edge of it |
| `crop`, in a clip | `middle` (the usual), `left`, `right`, a number from 0 (left) to 100 (right), or `whole` for the whole picture with a soft background |
| `show`, in a clip | Graphics and sounds, as above. `at` is a second of the video, like `from`. `for` is how many seconds: 2 if left out. `place` of a picture: `top`, `middle`, or `full` for the whole screen. `move`: `pop` (the usual), `slide`, `drop`, `shake` or `still`. `sound`, and `volume` from 0 to 100: 50 if left out |
| `face` | Where the facecam is, as above, to put it on top. Beside `clips`, or in one clip |
| `blur` | What to hide, as above. In a clip it follows, and beside `clips` it stays put |
| `fix` | Words that were heard wrong: `{"bridge lock": "bridge look"}`. `""` leaves them out. For the whole video, or in one clip |
| `colour` | Of the subtitles: `yellow`, `white`, `blue`, `green`, `pink`, `orange` or `black` |
| `subtitles` | `false` draws none, for a video that has them already or where nobody talks |
| `bleep` | `false` leaves swearing in the sound. The subtitles are starred either way |
| `style` | The name of a file in `styles/`, as above. Leave it out for the usual look. What the plan says wins over it |

To bleep a swear, the tool has to have heard it. Tell them to listen for any that it missed.

## What we have learned

