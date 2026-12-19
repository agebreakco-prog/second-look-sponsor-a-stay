"""Build the demo video (1080p, <= 3 min) from live-demo frames (record_demo.js) + narration.wav, and the cover image.
python3 make_video.py   (needs ffmpeg; falls back to the Windows ffmpeg.exe under WSL)
"""
import os, shutil, subprocess
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FR = os.path.join(HERE, "frames")
OUT = os.path.join(HERE, "build")
os.makedirs(OUT, exist_ok=True)
FFMPEG = shutil.which("ffmpeg") or "/mnt/c/ProgramData/chocolatey/bin/ffmpeg.exe"
win = lambda p: subprocess.run(["wslpath", "-w", p], capture_output=True, text=True).stdout.strip() if FFMPEG.endswith(".exe") else p

FONT = "/mnt/c/Windows/Fonts/segoeui.ttf" if os.path.exists("/mnt/c/Windows/Fonts/segoeui.ttf") else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/mnt/c/Windows/Fonts/segoeuib.ttf" if os.path.exists("/mnt/c/Windows/Fonts/segoeuib.ttf") else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
BG, INK, MUTED, ACCENT = (247, 245, 241), (31, 35, 40), (95, 102, 112), (181, 83, 42)
URL = "agebreakco-prog.github.io/second-look-sponsor-a-stay"


def card(path, title, lines, size=(1920, 1080)):
    im = Image.new("RGB", size, BG); d = ImageDraw.Draw(im); W, H = size
    s = W / 1920
    d.rounded_rectangle([int(160 * s), int(200 * s), int(260 * s), int(300 * s)], radius=int(50 * s), fill=ACCENT)
    d.text((int(210 * s), int(250 * s)), "SL", font=ImageFont.truetype(BOLD, int(44 * s)), fill="white", anchor="mm")
    d.text((int(160 * s), int(340 * s)), title, font=ImageFont.truetype(BOLD, int(96 * s)), fill=INK)
    y = int(490 * s)
    for i, ln in enumerate(lines):
        f = ImageFont.truetype(BOLD if i == 0 else FONT, int((52 if i == 0 else 40) * s))
        d.text((int(160 * s), y), ln, font=f, fill=ACCENT if i == 0 else MUTED)
        y += int((90 if i == 0 else 64) * s)
    im.save(path)


def cover():
    W, H = 1280, 640
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    shot = Image.open(os.path.join(FR, "07_doctor_new_cat.png")).convert("RGB")
    shot = shot.crop((0, 0, 1920, 1080)).resize((720, 405))
    board = Image.open(os.path.join(FR, "01_board.png")).convert("RGB").resize((720, 405))
    im.paste(board, (600, 40)); im.paste(shot, (520, 250))
    d.rectangle([0, 0, 560, H], fill=BG)
    d.rounded_rectangle([48, 56, 120, 128], radius=36, fill=ACCENT)
    d.text((84, 92), "SL", font=ImageFont.truetype(BOLD, 32), fill="white", anchor="mm")
    d.text((48, 160), "Second Look", font=ImageFont.truetype(BOLD, 64), fill=INK)
    d.text((48, 240), "Sponsor-a-Stay", font=ImageFont.truetype(BOLD, 44), fill=ACCENT)
    f = ImageFont.truetype(FONT, 26)
    for i, ln in enumerate(["Predicts how long each pet will wait", "and turns it into a fundable goal.",
                            "Free listing doctor for rescuers.", "Runs in the browser: ~$0 per 1,000 users."]):
        d.text((48, 330 + i * 40), ln, font=f, fill=MUTED)
    d.text((48, 560), "PetFinder.my - AI Fur Good", font=ImageFont.truetype(BOLD, 24), fill=INK)
    im.save(os.path.join(HERE, "..", "media", "cover.png"))


# (frame, seconds) - narration boundaries from silence detection: S1 0-18.9, S2 -37.7, S3 -51.35, S4 -90.8, S5 -100.2, S6 -114.8, S7 -132.3
TITLE, LEAD = 3.0, 3.0  # title card; narration starts at 3.0 s
PLAN = [("title.png", TITLE),
        ("01_board.png", 18.9),
        ("03_board_cards.png", 8.0), ("02_board_least_funded.png", 5.0), ("01_board.png", 37.7 - 18.9 - 13.0),
        ("04_checkout.png", 5.0), ("05_checkout_thanks.png", 5.0), ("06_board_after_gift.png", 51.35 - 37.7 - 10.0),
        ("07_doctor_new_cat.png", 10.0), ("08_doctor_fixes.png", 10.0), ("09_doctor_photo_fix.png", 7.0),
        ("10_doctor_apply_all.png", 6.0), ("11_doctor_published.png", 90.8 - 51.35 - 33.0),
        ("12_batch.png", 100.2 - 90.8),
        ("13_bot_burst.png", 8.0), ("14_ledger.png", 114.8 - 100.2 - 8.0),
        ("15_about.png", 8.0), ("16_costs.png", 132.3 - 114.8 - 8.0 + 1.0),
        ("end.png", 6.0)]


def main():
    card(os.path.join(FR, "title.png"), "Second Look", ["Sponsor-a-Stay", "Fundraising for the pets that wait longest",
                                                       "Runs entirely in your browser  -  PetFinder.my AI Fur Good"])
    card(os.path.join(FR, "end.png"), "Thank you", ["Try it: " + URL + "/demo/",
                                                     "Code + notebook: github.com/agebreakco-prog/second-look-sponsor-a-stay",
                                                     "Payments in the demo are simulated. Pet profiles are synthetic."])
    cover()
    lst = os.path.join(OUT, "list.txt")
    with open(lst, "w") as f:
        for name, dur in PLAN:
            f.write(f"file '{win(os.path.join(FR, name))}'\nduration {dur:.2f}\n")
        f.write(f"file '{win(os.path.join(FR, PLAN[-1][0]))}'\n")
    total = sum(d for _, d in PLAN)
    out = os.path.join(HERE, "second-look-demo.mp4")
    subprocess.run([FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", win(lst),
                    "-i", win(os.path.join(HERE, "narration.wav")),
                    "-filter_complex", f"[0:v]scale=1920:1080,format=yuv420p,fps=30[v];[1:a]adelay={int(LEAD*1000)}|{int(LEAD*1000)},apad[a]",
                    "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-tune", "stillimage",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", win(out)], check=True)
    print("video", out, "seconds", round(total, 1))


if __name__ == "__main__":
    main()
