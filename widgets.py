"""Visual components shared by the board and transport."""

import math
import tkinter as tk
from tkinter import font as tkfont


PAPER, PANEL, INK, MUTED = "#f6f5ef", "#ffffff", "#242720", "#666b60"
LINE, DARK, LIME = "#dcded3", "#222620", "#d6ec8d"
PALETTE = (
    ("#dfedac", "#57662e"), ("#e4d9f6", "#705887"), ("#f8d9bc", "#926441"),
    ("#cfe7dd", "#497462"), ("#d5e1f2", "#506985"), ("#f3e7b9", "#82713c"),
)
FONT, LATIN, MONO = "Leelawadee UI", "Segoe UI", "Consolas"


def face(size=14, bold=False, family=FONT):
    return (family, -size, "bold" if bold else "normal")


def label(parent, text, size=14, fg=INK, bg=PAPER, bold=False, **kw):
    return tk.Label(parent, text=text, font=face(size, bold), fg=fg, bg=bg, bd=0, **kw)


def ellipsis(text, width, font):
    measure = tkfont.Font(font=font).measure
    if measure(text) <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if measure(text[:mid] + "…") <= width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + "…"


def rounded(c, x, y, r, b, radius, color, outline="", width=1):
    points = (x+radius,y,r-radius,y,r,y,r,y+radius,r,b-radius,r,b,
              r-radius,b,x+radius,b,x,b,x,b-radius,x,y+radius,x,y)
    return c.create_polygon(points, smooth=True, splinesteps=16, fill=color,
                            outline=outline, width=width)


def icon(c, name, x, y, color, size=16, fill=False):
    s = size / 20
    def points(coords):
        return [v for a,b in coords for v in (x+a*s, y+b*s)]
    def line(*coords, width=1.7):
        c.create_line(*points(coords), fill=color, width=width*s, capstyle="round", joinstyle="round")
    def rect(a,b,d,e,filled=False):
        c.create_rectangle(*points(((a,b),(d,e))), fill=color if filled else "", outline=color, width=max(1,1.6*s))
    if name == "wave":
        for i,h in enumerate((4,7,10,6,3)):
            line((-8+i*4,-h),(-8+i*4,h),width=2.8)
    elif name == "grid":
        for a in (-8,2):
            for b in (-8,2):
                rect(a,b,a+6,b+6)
    elif name == "star":
        vertices = [(math.sin(i*math.pi/5)*r, -math.cos(i*math.pi/5)*r)
                    for i,r in enumerate([9,4.2]*5)]
        c.create_polygon(*points(vertices), fill=color if fill else "", outline=color, width=1.5*s)
    elif name == "play":
        c.create_polygon(*points(((-4.5,-7),(7,0),(-4.5,7))), fill=color)
    elif name == "pause":
        rect(-5,-6,-2,6,True)
        rect(2,-6,5,6,True)
    elif name == "stop":
        rect(-5,-5,5,5,True)
    elif name == "search":
        c.create_oval(*points(((-8,-8),(4,4))),outline=color,width=1.7*s)
        line((3,3),(8,8))
    elif name == "plus":
        line((-7,0),(7,0))
        line((0,-7),(0,7))
    elif name == "more":
        for a in (-5,0,5):
            c.create_oval(*points(((a-1.2,-1.2),(a+1.2,1.2))),fill=color,outline="")
    elif name == "settings":
        for a,k in [(-5,3),(0,-3),(5,1)]:
            line((-8,a),(8,a))
            c.create_oval(*points(((k-2,a-2),(k+2,a+2))),fill=color,outline=color)
    elif name == "volume":
        c.create_polygon(*points(((-8,-3),(-4,-3),(1,-7),(1,7),(-4,3),(-8,3))),fill=color)
        line((4,-4),(6,-2),(6,2),(4,4))
    elif name == "down":
        line((-4,-2),(0,2),(4,-2))
    elif name == "keys":
        rect(-9,-6,9,6)
        for a in (-5,0,5):
            line((a,-2),(a+.6,-2))
        line((-3,2),(3,2))


class Action(tk.Canvas):
    def __init__(self, parent, command, title="", glyph=None, bg=PAPER, color=INK,
                 fill=PANEL, edge=LINE, width=100, height=38, anchor="center", bold=False):
        super().__init__(parent, bg=bg, width=width, height=height, bd=0,
                         highlightthickness=0, takefocus=1, cursor="hand2")
        self.command, self.title, self.glyph = command, title, glyph
        self.color, self.fill, self.edge, self.anchor, self.bold = color, fill, edge, anchor, bold
        self.hover = False
        self.bind("<Configure>", self.draw)
        self.bind("<FocusIn>", self.draw)
        self.bind("<FocusOut>", self.draw)
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<Button-1>", lambda e: self.invoke())
        self.bind("<Return>", lambda e: self.invoke())
        self.bind("<space>", lambda e: self.invoke())

    def invoke(self):
        self.command()
        return "break"

    def _hover(self, state):
        self.hover = state
        self.draw()

    def draw(self, event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        outline = "#80914e" if self.hover or self.focus_get() == self else self.edge
        rounded(self, 1,1,w-1,h-1,9,self.fill,outline)
        font = face(15,self.bold)
        textw = tkfont.Font(font=font).measure(self.title) if self.title else 0
        left = 14 if self.anchor=="w" else (w - textw - (25 if self.glyph and self.title else 0))/2
        if self.glyph:
            icon(self,self.glyph,left+8 if self.title else w/2,h/2,self.color,17)
        if self.title:
            self.create_text(left+(25 if self.glyph else 0),h/2,text=self.title,
                             font=font,fill=self.color,anchor="w")


class Card(tk.Canvas):
    HEIGHT = 174

    def __init__(self, parent, sound, app):
        super().__init__(parent, width=100, height=self.HEIGHT, bg=PAPER, highlightthickness=0,
                         takefocus=1, bd=0, cursor="hand2")
        self.sound, self.app = sound, app
        self.hover = False
        self.bind("<Configure>", self.draw)
        self.bind("<FocusIn>", self.draw)
        self.bind("<FocusOut>", self.draw)
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<Button-1>", self.click)
        self.bind("<Button-3>", lambda e: app.menu(sound,e.x_root,e.y_root))
        self.bind("<Shift-F10>", lambda e: app.menu(sound,self.winfo_rootx()+20,self.winfo_rooty()+20))
        for sequence in ("<Return>", "<space>"):
            self.bind(sequence, lambda e: self.activate())
        self.bind("<Key-f>", lambda e: app.favorite(sound))

    def _hover(self, state):
        self.hover = state
        self.draw()

    def activate(self):
        self.app.play(self.sound)
        return "break"

    def click(self, event):
        self.focus_set()
        w = self.winfo_width()
        if event.x > w-41 and event.y < 45:
            self.app.favorite(self.sound)
        elif event.x > w-42 and event.y > 109:
            self.app.menu(self.sound, event.x_root, event.y_root)
        else:
            self.activate()
        return "break"

    def draw(self, event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.HEIGHT
        if w < 20:
            return
        sound = self.sound
        tint, tone = PALETTE[sound["color"] % len(PALETTE)]
        playing = self.app.playback and self.app.selected == sound["id"]
        border = INK if playing or self.focus_get()==self else ("#929782" if self.hover else LINE)
        rounded(self,1,1,w-2,h-2,14,PANEL,border,2 if playing else 1)
        rounded(self,3,3,w-4,109,12,tint)
        self.create_rectangle(3,94,w-4,109,fill=tint,outline="")
        self.create_oval(14,13,43,42,fill=INK,outline="")
        icon(self,"pause" if playing and not self.app.playback.paused else "play",28.5,27.5,PANEL,14)
        if sound["key"] and self.app.lib.settings["hotkeys"]:
            keytext = "Ctrl+Alt+" + sound["key"]
            if sound["key"] in self.app.busy_keys:
                keytext += " !"
            self.create_text(51,28,text=keytext,fill=INK,anchor="w",font=face(12,False,MONO))
        icon(self,"star",w-22,27,INK,17,sound["favorite"])
        x0, x1, cy = 17,w-18,76
        self.create_line(x0,cy,x1,cy,fill=tone,stipple="gray25")
        for j,p in enumerate(sound["peaks"]):
            x = x0+j*(x1-x0)/63
            amp = 1.2+20*p**.7
            self.create_line(x,cy-amp,x,cy+amp,fill=tone,width=max(1.4,(x1-x0)/99),capstyle="round")
        self.create_text(15,130,text=ellipsis(sound["title"],w-64,face(19,True)),
                         fill=INK,anchor="w",font=face(19,True))
        icon(self,"more",w-23,131,MUTED,19)
        self.create_text(16,153,text=sound["category"],anchor="w",fill=MUTED,font=face(13))
        self.create_text(w-16,153,text=f'{sound["duration"]:.1f} s',anchor="e",
                         fill=MUTED,font=face(12,False,MONO))
