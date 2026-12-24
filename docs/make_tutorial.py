# -*- coding: utf-8 -*-
"""
Creates docs/tutorial.mp4 and docs/tutorial.gif from the program's own window, drawn
in memory with example data. Nothing is captured from the computer's screen.

The video has a Cantonese narration, spoken offline by the Windows voice "Microsoft
Tracy" (add the "Chinese (Traditional, Hong Kong SAR)" speech pack in Windows settings).

    python docs/make_tutorial.py            (needs ffmpeg)
    python docs/make_tutorial.py --stills DIR   one picture per scene, for checking
"""

import base64
import os
import subprocess
import sys
import tempfile
import wave
from datetime import datetime
from pathlib import Path

DOCS = Path(__file__).resolve().parent
sys.path.insert(0, str(DOCS.parent / 'src'))

from PyQt5.QtCore import QPointF, QRectF, QSettings, Qt  # noqa: E402
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from sd_backup_tool.core import device_detector as dd  # noqa: E402
from sd_backup_tool.core.backup_worker import BackupProgress, BackupResult  # noqa: E402
from sd_backup_tool.core.media import MediaFile  # noqa: E402
from sd_backup_tool.ui import main_window as mw, theme  # noqa: E402

W, H, FPS = 1280, 720, 20
APP_W, APP_H = 1000, 640
CAPTION_H = 128
STAGE = QRectF(0, CAPTION_H, W, H - CAPTION_H)
GB = 1024 ** 3
VOICE, VOICE_RATE = 'Microsoft Tracy Desktop', -1
LEAD, TAIL = 0.4, 0.7  # Silence before and after the narration of a scene, in seconds
NARRATION = [  # One text per scene; English numbers are spelled out so they are spoken clearly
    '教你點樣備份相機入面嘅相片同影片。只需要三步，好簡單。',
    '首先，喺電腦桌面，用滑鼠撳兩下「相片影片備份工具」，打開程式。',
    '第一步，開咗部相機先，再用 USB 線，將相機連接到電腦。',
    '如果你用 Action Five Pro，相機螢幕會出現選項，請撳「檔案傳輸」。',
    '如果你用 Osmo Pocket，就撳「同意」。Pocket Three 或者更新嘅型號，就撳「檔案傳輸」。',
    '之後等一等，程式會自動搵到你部相機，同埋入面嘅相片同影片。',
    '第二步，揀返你想備份去邊個硬碟。程式會記住你上次嘅選擇。',
    '第三步，撳右下角藍色嘅「開始備份」。',
    '跟住等佢完成就得。備份嘅時候，請唔好拔線，亦都唔好熄相機。',
    '見到綠色嘅「備份完成」，就可以拔走相機。',
    '放心，程式只會複製檔案，唔會刪除相機入面嘅嘢。不過，清空相機之前，記住睇吓啲影片播唔播到先。',
]


def narrate(folder):
    """Speak each text into a WAV file and return the files."""
    files = [os.path.join(folder, f'{index}.wav') for index in range(len(NARRATION))]
    lines = ["$ErrorActionPreference = 'Stop'", 'Add-Type -AssemblyName System.Speech',
             '$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer',
             f"$voice.SelectVoice('{VOICE}')", f'$voice.Rate = {VOICE_RATE}']
    for file, words in zip(files, NARRATION):
        lines += [f"$voice.SetOutputToWaveFile('{file}')", f"$voice.Speak('{words}')"]
    lines.append('$voice.Dispose()')
    command = base64.b64encode('\n'.join(lines).encode('utf-16-le')).decode()
    subprocess.run(['powershell', '-NoProfile', '-EncodedCommand', command],
                   check=True, stderr=subprocess.DEVNULL)
    return files


def length(file):
    with wave.open(file) as sound:
        return sound.getnframes() / sound.getframerate()


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t


class AppScreens:
    """Pictures of the real window in each state, with example data."""

    def __init__(self):
        ini = os.path.join(tempfile.mkdtemp(), 'tutorial.ini')
        mw.QSettings = lambda *args: QSettings(ini, QSettings.IniFormat)
        self.window = w = mw.MainWindow('zh_TW')
        w._scan = lambda: w._set_state(mw.State.SCANNING)
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.resize(APP_W, APP_H)
        w.show()
        w._on_destinations_changed([
            dd.Destination('D:\\', '家庭相片', 2000 * GB, 1250 * GB),
            dd.Destination('E:\\', '備用硬碟', 1000 * GB, 400 * GB)])
        self.empty = self.grab()
        w._on_source_connected(dd.Source(
            'osmo', '', dd.ACTION_CAMERA, roots=('F:\\', 'G:\\'), brand='DJI', usb_id='osmo'))
        self.scanning = []
        for count in range(0, 129, 8):
            w._on_scan_progress(count, 0)
            self.scanning.append(self.grab())
        day = datetime(2025, 1, 1)
        w._on_scan_completed([MediaFile('a.jpg', '', 6_000_000, 'photo', day)] * 86
                             + [MediaFile('a.mp4', '', 420_000_000, 'video', day)] * 42, 0)
        self.ready = self.grab()
        self.start = self.center(w.start_button)
        self.tile = self.center(w.drives._tiles[0])
        total = w._total_size()
        w._set_state(mw.State.BACKING_UP)
        self.progress = []
        for step in range(41):
            w._on_backup_progress(BackupProgress(
                f'DJI_20250101_{min(127, step * 128 // 40) + 1:04}.MP4', min(127, step * 128 // 40), 128,
                total * step // 40, total, 95e6))
            self.progress.append(self.grab())
        w.result = BackupResult(copied=128, total=128)
        w._set_state(mw.State.FINISHED)
        self.done = self.grab()

    def grab(self):
        for _ in range(3):
            QApplication.processEvents()
        picture = QPixmap(APP_W * 2, APP_H * 2)
        picture.setDevicePixelRatio(2)
        self.window.render(picture)
        return picture

    def center(self, widget):
        point = widget.mapTo(self.window, widget.rect().center())
        return QPointF(point)


def text(p, rect, value, size, color=theme.INK, bold=False, align=Qt.AlignLeft | Qt.AlignVCenter):
    font = QFont('Microsoft JhengHei UI')
    font.setPixelSize(size)
    font.setBold(bold)
    p.setFont(font)
    p.setPen(QColor(color))
    p.drawText(rect, int(align) | Qt.TextWordWrap, value)


def box(p, rect, radius, fill, line=None, width=2):
    p.setPen(QPen(QColor(line), width) if line else Qt.NoPen)
    p.setBrush(QColor(fill))
    p.drawRoundedRect(rect, radius, radius)


def caption(p, number, chinese, english):
    p.fillRect(QRectF(0, 0, W, CAPTION_H), QColor(theme.INK))
    left = 48
    if number:
        box(p, QRectF(48, 30, 68, 68), 34, '#FFFFFF')
        text(p, QRectF(48, 30, 68, 68), str(number), 40, theme.INK, True, Qt.AlignCenter)
        left = 142
    text(p, QRectF(left, 14, W - left - 30, 62), chinese, 40, '#FFFFFF', True)
    text(p, QRectF(left, 74, W - left - 30, 40), english, 23, '#C9D6E2')


def app_view(p, picture, focus=(APP_W / 2, APP_H / 2), zoom=0.9):
    """Draw the window with `focus` (window coordinates) as near the centre as possible."""
    width, height = APP_W * zoom, APP_H * zoom

    def offset(size, stage, at):
        if size <= stage:
            return (stage - size) / 2
        return min(0, max(stage - size, stage / 2 - at * zoom))
    x = STAGE.x() + offset(width, STAGE.width(), focus[0])
    y = STAGE.y() + offset(height, STAGE.height(), focus[1])
    p.save()
    p.setClipRect(STAGE)
    target = QRectF(x, y, width, height)
    p.drawPixmap(target, picture, QRectF(picture.rect()))
    p.setPen(QPen(QColor('#9AA8B5'), 2))
    p.setBrush(Qt.NoBrush)
    p.drawRect(target)
    p.restore()
    return lambda point: QPointF(x + point.x() * zoom, y + point.y() * zoom)


def highlight(p, a, b, strength):
    p.setPen(QPen(QColor(230, 120, 0, round(255 * strength)), 6))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(a, b), 16, 16)


def pointer(p, at, pressed):
    if pressed > 0:
        p.setPen(QPen(QColor(230, 120, 0, round(255 * (1 - pressed))), 6))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(at, 14 + 40 * pressed, 14 + 40 * pressed)
    shape = [(0, 0), (0, 40), (9, 32), (16, 47), (23, 44), (16, 29), (28, 29)]
    p.setPen(QPen(QColor('#FFFFFF'), 3))
    p.setBrush(QColor('#000000'))
    p.drawPolygon(QPolygonF([at + QPointF(*q) for q in shape]))


def finger(p, at, t):
    """A tap: the spot grows as it is pressed."""
    p.setPen(QPen(QColor(230, 120, 0, 255), 5))
    p.setBrush(QColor(230, 120, 0, 90))
    size = 15 + 4 * ease(t)
    p.drawEllipse(at, size, size)
    if t > 0.5:
        ring = min(1.0, (t - 0.5) * 2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(230, 120, 0, round(255 * (1 - ring))), 5))
        p.drawEllipse(at, 19 + 40 * ring, 19 + 40 * ring)


def simplified_note(p):
    text(p, QRectF(700, 640, 540, 50), '相機畫面為示意圖，實際畫面可能略有不同\nSimplified picture; the real camera screen may look different',
         17, theme.MUTED, align=Qt.AlignRight | Qt.AlignVCenter)


def laptop(p, picture):
    box(p, QRectF(770, 230, 440, 292), 14, theme.INK)
    screen = QRectF(784, 244, 412, 264)
    p.drawPixmap(screen, picture, QRectF(picture.rect()))
    box(p, QRectF(730, 522, 520, 26), 13, '#7C8A97')


def cable(p, start, plugged):
    end = QPointF(mix(640, 734, plugged), 535)
    path = QPainterPath(start)
    path.cubicTo(QPointF(start.x(), 690), QPointF(560, 690), QPointF(end.x() - 46, end.y()))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor('#3D4B58'), 9, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(path)
    box(p, QRectF(end.x() - 48, end.y() - 11, 40, 22), 5, '#3D4B58')
    box(p, QRectF(end.x() - 10, end.y() - 7, 16, 14), 2, '#B5C0CA')


def button(p, rect, label, active, size):
    box(p, rect, 12, theme.ACCENT if active else '#33424F')
    text(p, rect, label, size, '#FFFFFF', True, Qt.AlignCenter)


class Tutorial:
    def __init__(self):
        self.app = AppScreens()
        self.icon = QPixmap(str(DOCS.parent / 'assets' / 'icon.png')).scaled(
            180, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.scenes = [  # Seconds, drawing function
            (3.5, self.title), (4.0, self.open_program), (4.0, self.plug_in), (6.0, self.action_camera),
            (6.0, self.pocket), (5.5, self.detect), (4.5, self.choose_disk),
            (3.5, self.start), (6.0, self.copying), (5.0, self.finished), (5.0, self.ending)]

    def title(self, p, t, s):
        text(p, QRectF(0, 210, W, 90), '備份相機裡的相片和影片', 62, theme.INK, True, Qt.AlignCenter)
        text(p, QRectF(0, 305, W, 50), 'How to back up your photos and videos', 30, theme.MUTED,
             align=Qt.AlignCenter)
        for index, label in enumerate(('連接相機', '選擇硬碟', '開始備份')):
            shown = ease(s * 1.6 - 0.5 - index * 0.5)
            p.setOpacity(shown)
            x = 190 + index * 320
            box(p, QRectF(x, 430, 60, 60), 30, theme.ACCENT)
            text(p, QRectF(x, 430, 60, 60), str(index + 1), 34, '#FFFFFF', True, Qt.AlignCenter)
            text(p, QRectF(x + 76, 430, 220, 60), label, 36, theme.INK, True)
        p.setOpacity(1)

    def open_program(self, p, t, s):
        caption(p, None, '在電腦上打開「相片影片備份工具」', 'Open "Photo Video Backup Tool" on the computer')
        s -= max(0.0, self.scenes[1][0] - 4.0) * 0.45  # Double-click when the narration says so
        box(p, QRectF(290, 165, 700, 450), 18, theme.INK)
        screen = QRectF(310, 185, 660, 410)
        box(p, QRectF(220, 615, 840, 34), 17, '#7C8A97')
        if s < 2.7:
            p.fillRect(screen, QColor('#2F6690'))
            if s > 1.5:
                box(p, QRectF(345, 215, 190, 180), 10, '#4F83AA')
            p.drawPixmap(QRectF(395, 230, 90, 90), self.icon, QRectF(self.icon.rect()))
            text(p, QRectF(345, 325, 190, 62), '相片影片\n備份工具', 22, '#FFFFFF', True, Qt.AlignCenter)
            moved = ease((s - 0.4) / 1.1)
            click = (s - 1.7) / 0.3 if s < 2.0 else (s - 2.1) / 0.3  # Double-click
            pointer(p, QPointF(mix(820, 455, moved), mix(520, 285, moved)),
                    click if s > 1.7 and 0 < click < 1 else 0)
        else:
            grow = ease((s - 2.7) / 0.4)
            p.fillRect(screen, QColor('#2F6690'))
            p.setOpacity(grow)
            p.drawPixmap(screen, self.app.empty, QRectF(self.app.empty.rect()))
            p.setOpacity(1)

    def camera(self, p, prompt, plugged=1.0, lit=1.0):
        """A simplified action camera seen from behind."""
        cable(p, QPointF(330, 540), plugged)
        box(p, QRectF(90, 240, 480, 310), 40, '#2A343D')
        box(p, QRectF(118, 266, 424, 258), 18, '#0B1116')
        box(p, QRectF(440, 222, 76, 20), 8, '#B3261E')
        if not prompt and lit > 0:  # The live picture after switching on
            p.setOpacity(lit)
            p.setClipRect(QRectF(124, 272, 412, 246))
            p.fillRect(QRectF(124, 272, 412, 246), QColor('#8EC5E8'))
            box(p, QRectF(420, 295, 56, 56), 28, '#FFE08A')
            p.setBrush(QColor('#4B8B5A'))
            p.drawEllipse(QRectF(40, 420, 380, 240))
            p.setBrush(QColor('#3A7449'))
            p.drawEllipse(QRectF(300, 440, 380, 240))
            p.setClipping(False)
            p.setOpacity(1)
        if prompt:
            text(p, QRectF(118, 276, 424, 60), '連接電腦 / USB', 26, '#FFFFFF', True, Qt.AlignCenter)
            button(p, QRectF(150, 346, 360, 78), '檔案傳輸 File Transfer', True, 27)
            button(p, QRectF(150, 440, 360, 62), '只充電 Charge only', False, 23)

    def plug_in(self, p, t, s):
        caption(p, 1, '開啟相機，用 USB 線連接電腦', 'Turn the camera on and connect it with a USB cable')
        self.camera(p, False, plugged=ease((s - 1.8) / 1.2), lit=ease((s - 0.6) / 0.5))
        laptop(p, self.app.empty)

    def action_camera(self, p, t, s):
        caption(p, 1, 'Action 5 Pro：按「檔案傳輸」', 'Osmo Action 5 Pro: tap "File Transfer" on the camera')
        self.camera(p, True)
        laptop(p, self.app.empty)
        simplified_note(p)
        if s > 1.6:
            finger(p, QPointF(491, 398), ((s - 1.6) % 2.0) / 1.4)

    def pocket(self, p, t, s):
        caption(p, 1, 'Osmo Pocket：按「同意」', 'Osmo Pocket: tap "Accept" (Pocket 3 and later: "File Transfer")')
        cable(p, QPointF(330, 668), 1)
        box(p, QRectF(288, 150, 84, 70), 22, '#2A343D')
        box(p, QRectF(306, 215, 48, 30), 6, '#4A5864')
        box(p, QRectF(220, 240, 220, 430), 34, '#2A343D')
        box(p, QRectF(238, 262, 184, 226), 14, '#0B1116')
        text(p, QRectF(244, 270, 172, 78), '連接電腦？\nConnect to computer?', 17, '#FFFFFF', True, Qt.AlignCenter)
        button(p, QRectF(254, 354, 152, 62), '同意 Accept', True, 21)
        button(p, QRectF(254, 426, 152, 46), '取消', False, 19)
        box(p, QRectF(302, 530, 56, 56), 28, '#B3261E')
        laptop(p, self.app.empty)
        simplified_note(p)
        if s > 1.6:
            finger(p, QPointF(400, 392), ((s - 1.6) % 2.0) / 1.4)

    def detect(self, p, t, s):
        caption(p, 1, '程式會自動找到相機和檔案', 'The program finds the camera and its files by itself')
        if s < 0.8:
            picture = self.app.empty
        elif s < 3.0:
            picture = self.app.scanning[min(16, int((s - 0.8) / 2.2 * 17))]
        else:
            picture = self.app.ready
        place = app_view(p, picture, (500, 170), mix(0.9, 1.25, ease(s / 1.0)))
        if s > 3.2:
            highlight(p, place(QPointF(30, 86)), place(QPointF(955, 302)), ease((s - 3.2) * 2))

    def choose_disk(self, p, t, s):
        caption(p, 2, '選擇要備份到哪個硬碟', 'Choose the disk to back up to. Your last choice is remembered')
        place = app_view(p, self.app.ready, (500, mix(170, 420, ease(s / 1.0))), 1.25)
        target = place(self.app.tile)
        moved = ease((s - 1.0) / 1.0)
        pointer(p, QPointF(mix(1100, target.x() + 60, moved), mix(650, target.y(), moved)),
                (s - 2.2) / 0.7 if 2.2 < s < 2.9 else 0)

    def start(self, p, t, s):
        caption(p, 3, '按「開始備份」', 'Press "Start backup"')
        place = app_view(p, self.app.ready, (mix(500, 760, ease(s)), 600), 1.25)
        target, moved = place(self.app.start), ease((s - 0.6) / 1.1)
        if s > 1.6:
            highlight(p, target - QPointF(192, 48), target + QPointF(192, 48), ease((s - 1.6) * 3))
        pointer(p, QPointF(mix(500, target.x() + 40, moved), mix(380, target.y() + 8, moved)),
                (s - 2.4) / 0.7 if 2.4 < s < 3.1 else 0)

    def copying(self, p, t, s):
        caption(p, 3, '等待備份完成，請不要拔線', 'Wait until it finishes. Keep the cable connected')
        app_view(p, self.app.progress[min(40, int(t / 0.9 * 41))], (500, 600), 1.25)

    def finished(self, p, t, s):
        caption(p, '✓', '看到「備份完成」就可以拔除相機', 'When it says "Backup complete", you can unplug the camera')
        place = app_view(p, self.app.done, (500, 600), 1.25)
        if s > 0.6:
            highlight(p, place(QPointF(12, 530)), place(QPointF(988, 632)), ease((s - 0.6) * 2))

    def ending(self, p, t, s):
        text(p, QRectF(0, 190, W, 80), '備份只會複製，不會刪除相機裡的檔案', 48, theme.INK, True, Qt.AlignCenter)
        text(p, QRectF(0, 268, W, 50), 'Files are only copied. Nothing is deleted from the camera', 27,
             theme.MUTED, align=Qt.AlignCenter)
        p.setOpacity(ease(s * 1.5 - 1))
        box(p, QRectF(140, 380, 1000, 150), 20, '#FFFFFF', theme.LINE)
        text(p, QRectF(160, 392, 960, 70), '先確認影片可以播放，才清空相機', 40, theme.WARNING, True, Qt.AlignCenter)
        text(p, QRectF(160, 460, 960, 50), 'Check that the videos play before you clear the camera', 25,
             theme.MUTED, align=Qt.AlignCenter)
        p.setOpacity(1)

    def frame(self, scene, seconds):
        duration, draw = self.scenes[scene]
        image = QImage(W, H, QImage.Format_RGB32)
        image.fill(QColor(theme.PAGE))
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        draw(p, seconds / duration, seconds)
        p.end()
        return image

    def frames(self):
        for index, (duration, _) in enumerate(self.scenes):
            for number in range(round(duration * FPS)):
                yield self.frame(index, number / FPS)


def encode(tutorial, path):
    encoder = subprocess.Popen([
        'ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgra',
        '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-crf', '20',
        '-pix_fmt', 'yuv420p', path], stdin=subprocess.PIPE)
    for image in tutorial.frames():
        encoder.stdin.write(image.constBits().asstring(image.byteCount()))
    encoder.stdin.close()
    if encoder.wait():
        sys.exit('ffmpeg could not create the video')


def main():
    app = QApplication(sys.argv)
    theme.apply(app)
    tutorial = Tutorial()
    if '--stills' in sys.argv:
        folder = sys.argv[sys.argv.index('--stills') + 1]
        for index, (duration, _) in enumerate(tutorial.scenes):
            tutorial.frame(index, duration * 0.72).save(os.path.join(folder, f'{index}.png'))
        return
    video, gif = DOCS / 'tutorial.mp4', DOCS / 'tutorial.gif'
    with tempfile.TemporaryDirectory() as folder:
        silent = os.path.join(folder, 'silent.mp4')
        encode(tutorial, silent)  # The GIF keeps the shorter, silent timing
        subprocess.run([
            'ffmpeg', '-y', '-loglevel', 'error', '-i', silent, '-vf',
            'fps=8,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];'
            '[b][p]paletteuse=dither=none:diff_mode=rectangle', str(gif)], check=True)

        voices = narrate(folder)
        starts, position = [], 0.0
        for index, (file, (duration, draw)) in enumerate(zip(voices, tutorial.scenes)):
            frames = max(round(duration * FPS), round((LEAD + length(file) + TAIL) * FPS))
            tutorial.scenes[index] = (frames / FPS, draw)
            starts.append(round((position + LEAD) * 1000))
            position += frames / FPS
            print(f'{starts[-1] / 1000:6.1f} s  {length(file):4.1f} s  {NARRATION[index]}')
        encode(tutorial, silent)
        inputs = [part for file in voices for part in ('-i', file)]
        delayed = ''.join(f'[{i + 1}:a]aresample=48000,adelay={ms}:all=1[a{i}];' for i, ms in enumerate(starts))
        names = ''.join(f'[a{i}]' for i in range(len(starts)))
        subprocess.run([
            'ffmpeg', '-y', '-loglevel', 'error', '-i', silent, *inputs, '-filter_complex',
            f'{delayed}{names}amix=inputs={len(starts)}:normalize=0,loudnorm=I=-16:TP=-1.5,'
            f'aresample=48000,apad=whole_dur={position}[voice]',
            '-map', '0:v', '-map', '[voice]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '128k',
            '-t', str(position), '-movflags', '+faststart', str(video)], check=True)
    for path in (video, gif):
        print(f'{path}: {path.stat().st_size / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
