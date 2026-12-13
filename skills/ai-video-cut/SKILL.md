---
name: ai-video-cut
description: Edit a talking-head or footage video 100% with code. Cut silence and retakes, add Khmer or English captions, render the MP4 and check it yourself. Use when the user drops footage and says "cut this video", "edit this reel", "make captions", "កាត់វីដេអូនេះ", or asks for a video edit without an editing app.
---

# AI video cut — 100% code

You edit the video with tools in the terminal. No CapCut, no Premiere. The user only checks the result and asks for changes by talking.

## Tools (check they exist first)

```sh
ffmpeg -version | head -1        # cut, join, audio, contact sheet
auto-editor --version            # cut silence
npx hyperframes --version        # captions, text, effects, render (HTML -> MP4)
```

If one is missing, tell the user the install line and stop:
`brew install ffmpeg` · `pip install auto-editor` · `npx skills add heygen-com/hyperframes` (pick Core Skills).

## Folder layout

```
my-video/
  raw/        footage the user dropped in (never edit or delete these)
  work/       everything you make on the way
  final/      final.mp4 + cover.jpg
```

## Steps

1. **Look at the footage.** `ffprobe -v error -show_entries stream=width,height,r_frame_rate,pix_fmt:format=duration -of compact raw/<file>`. Write down size, fps, length.
2. **Cut silence.** `auto-editor raw/<file> --margin 0.2s -o work/01-cut.mp4 --no-open`. Margin 0.2s keeps breaths natural; never go below 0.1s.
3. **Transcribe.** Make audio you can hear: `ffmpeg -y -i work/01-cut.mp4 -vn -c:a aac -b:a 64k -ac 1 work/audio.mp4`. Open `work/audio.mp4` yourself and write `work/transcript.md` with a line per sentence and its start–end time (seconds, 2 decimals). Khmer stays in Khmer script.
4. **Remove retakes.** People say a line, stop, and say it again. When two lines say the same thing, keep the LAST one. List the cuts as `start-end` pairs in `work/cuts.txt`, then cut with ffmpeg (`select`/`aselect` with `between(t,a,b)`, or trim parts and concat). Transcribe the joins again to check no word was cut in half.
5. **Captions and text.** Make a HyperFrames project in `work/hf/` with the cut video as the base clip. One caption per sentence from the transcript, 2 lines max, bottom third, safe area. Khmer text: a Khmer font (Kantumruy Pro or Noto Sans Khmer) and **no letter-spacing**, it breaks Khmer. Only add text the user asked for.
6. **Render.** `npx hyperframes render` to `work/render.mp4`. Then audio: the voice must peak at about **0 dB** (−0.1 dBFS ceiling) in every part. Never loudnorm down to −14 LUFS: that sounds too quiet.
   - Voice chain (before the HyperFrames render, on the cut clip's audio): `highpass=f=90,acompressor=threshold=-22dB:ratio=4:attack=5:release=90:makeup=6,dynaudnorm=f=150:g=7:p=0.95:m=12,alimiter=limit=0.97`, then peak-normalise to −0.1 dB (`volumedetect` for `max_volume`, then `volume=<-0.1 − max>dB`).
   - After the render, raise the mix into a limiter: `ffmpeg -i work/render.mp4 -af "alimiter=limit=0.989" -c:v copy final/final.mp4`.
   - Check: `volumedetect` on each part (hook / body / CTA, or each sentence block). Every part must peak at −0.5 dB or louder. Fix any quiet part, then render again.
   - Use `-pix_fmt yuv420p` if you re-encode video (phones send 10-bit).
7. **Check it yourself before showing.** Contact sheet: `ffmpeg -i final/final.mp4 -vf "fps=1/2,scale=360:-1,tile=4x4" -frames:v 1 work/sheet.jpg` and look at it. Check: captions inside the frame, no cut mid-word, no black frames, sound on all the way. Fix what is wrong, then show the user.
8. **Cover.** Pick the best frame: `ffmpeg -ss <t> -i final/final.mp4 -frames:v 1 final/cover.jpg`.
9. **Clean up.** After the user says OK, delete `work/`. Keep `raw/` and `final/`.

## Rules

- Never touch files in `raw/`.
- Change one thing at a time when the user asks for a fix, then render again.
- If the transcript is unsure about a word, ask the user. Never guess names or numbers.
