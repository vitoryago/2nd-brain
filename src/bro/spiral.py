import math

def draw(draw, cx, cy, r, phase, openness):
    openness = max(0.0, min(1.0, openness))
    bg = (23, 22, 30)
    c0 = (166, 105, 255)
    c1 = (194, 166, 255)
    c2 = (158, 232, 255)
    n = 38
    hole = r * (0.22 + 0.035 * openness)
    span = 2.0 * math.pi / 7.0
    for k in range(7):
        pts_l, pts_r = [], []
        for i in range(n + 1):
            t = i / n
            rr = hole + (r - hole) * t
            a = phase + k * span + (1.15 + 0.75 * openness) * t - 0.32 * math.sin(math.pi * t)
            w = span * (0.43 * (1.0 - t) ** 0.72 + 0.012) * (0.72 + 0.38 * openness)
            for aa, dst in ((a - w, pts_l), (a + w, pts_r)):
                dst.append((cx + rr * math.cos(aa), cy + rr * math.sin(aa)))
        for i in range(n):
            t = (i + 0.5) / n
            if t < 0.48:
                u = t / 0.48
                col = tuple(int(c0[j] * (1 - u) + c1[j] * u) for j in range(3))
            else:
                u = (t - 0.48) / 0.52
                col = tuple(int(c1[j] * (1 - u) + c2[j] * u) for j in range(3))
            f = 0.90 + 0.10 * math.cos(k * 1.7 + phase)
            col = tuple(min(255, int(v * f)) for v in col)
            draw.polygon([pts_l[i], pts_l[i + 1], pts_r[i + 1], pts_r[i]], fill=col)
        draw.line(pts_l, fill=(218, 202, 255), width=max(1, int(r * 0.009)))
    draw.ellipse((cx - hole * 0.96, cy - hole * 0.96, cx + hole * 0.96, cy + hole * 0.96), fill=bg)


def header(parent, tk, font, clear, minimize, close):
    bg, fg, hover = "#17161e", "#dcd6f7", "#2b2938"
    bar = tk.Frame(parent, bg=bg, height=48)
    bar.pack_propagate(False)
    mark = tk.Label(bar, text="Bro", bg=bg, fg=fg,
                    font=(font, 12, "bold"), padx=14)
    mark.pack(side="left")
    def make(text, cmd, tip):
        b = tk.Button(bar, text=text, command=cmd, font=(font, 9),
                      bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
                      bd=0, relief="flat", padx=10, pady=3, cursor="hand2",
                      takefocus=True, highlightthickness=1,
                      highlightbackground=bg, highlightcolor=fg)
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.bind("<FocusIn>", lambda e: b.configure(highlightbackground=fg))
        b.bind("<FocusOut>", lambda e: b.configure(highlightbackground=bg))
        b.pack(side="right", padx=2, pady=3)
        return b
    make("×", close, "Fechar").config(font=(font, 13))
    make("–", minimize, "Minimizar").config(font=(font, 13))
    make("Nova ordem", clear, "Limpar e iniciar nova ordem")
    return bar
class Vortex:
    def __init__(self, root, label):
        from PIL import Image, ImageDraw, ImageTk
        import time
        self.root, self.label = root, label
        self.clock = time.monotonic
        self.phase = 0
        self.last = self.clock()
        self.until = self.last + .45
        self.amount = .02
        self.tick = None
        self.closing = None
        self.image = None
        self.Image, self.ImageDraw, self.ImageTk = Image, ImageDraw, ImageTk
        self.motion = True
        try:
            import ctypes
            enabled = ctypes.c_int()
            if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0):
                self.motion = bool(enabled.value)
        except AttributeError:
            pass
        self.animate()

    def pulse(self, event=None):
        if self.closing or not self.motion:
            return
        self.until = self.clock() + .13
        if self.tick is None:
            self.animate()

    def collapse(self, callback):
        if not self.motion:
            callback()
            return
        self.closing = callback
        if self.tick is None:
            self.animate()

    def animate(self):
        now = self.clock()
        self.tick = None
        dt = min(.04, now-self.last)
        self.last = now
        target = 0 if self.closing else (1 if now < self.until and self.motion else .49)
        self.amount += (target-self.amount)*(1-math.exp(-dt*(24 if self.closing else 11)))
        if abs(self.amount-target)<.018 or not self.motion:
            self.amount=target
        self.phase += dt*(2.6 if target==1 else -1.4)
        im=self.Image.new("RGB",(336,336),"#17161e")
        draw(self.ImageDraw.Draw(im),168,168, 6+146*self.amount**.45,self.phase,self.amount)
        self.image=self.ImageTk.PhotoImage(im.resize((112,112),self.Image.Resampling.LANCZOS),master=self.root)
        self.label.configure(image=self.image)
        if self.closing and self.amount==0:
            cb,self.closing=self.closing,None
            cb()
        elif self.amount!=target or target==1:
            self.tick=self.root.after(16,self.animate)
