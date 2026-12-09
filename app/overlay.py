"""Flèche géante à l'écran, lancée comme petit programme séparé.

Fenêtre transparente, toujours au premier plan, que les clics traversent :
la personne clique « à travers » la flèche, directement sur le vrai bouton.

Usage : overlay.py gauche haut droite bas "Texte de la bulle" [secondes]
"""
import ctypes
import sys
import tkinter as tk

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # mêmes pixels que l'accessibilité Windows
except Exception:
    ctypes.windll.user32.SetProcessDPIAware()

user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x80000, 0x20
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80, 0x08000000
KEY = "#ff00ff"  # couleur rendue transparente
TITLE = "MonAssistant-Fleche"
COLORS = ["#ff1f1f", "#ffb000"]


def main(args=None):
    args = sys.argv[1:] if args is None else args
    left, top, right, bottom = (int(v) for v in args[0:4])
    label = args[4] if len(args) > 4 else "Cliquez ici"
    timeout = int(args[5]) if len(args) > 5 else 120

    vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    vw, vh = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)

    root = tk.Tk()
    root.title(TITLE)  # l'assistant reconnaît sa flèche à ce titre et l'ignore
    root.overrideredirect(True)
    root.geometry(f"{vw}x{vh}+{vx}+{vy}")
    root.attributes("-topmost", True)
    root.attributes("-transparentcolor", KEY)
    root.configure(bg=KEY)
    cv = tk.Canvas(root, bg=KEY, highlightthickness=0, width=vw, height=vh)
    cv.pack(fill="both", expand=True)

    # coordonnées relatives au bureau virtuel (plusieurs écrans possibles)
    l, t, r, b = left - vx, top - vy, right - vx, bottom - vy
    pad = 10
    box = cv.create_rectangle(l - pad, t - pad, r + pad, b + pad, width=8, outline=COLORS[0])

    cx = (l + r) / 2
    # la flèche arrive par le côté où il y a de la place
    from_below = t < vh * 0.45
    length = 170
    if from_below:
        tip = (cx, b + pad + 6)
        tail = (cx + 60, tip[1] + length)
    else:
        tip = (cx, t - pad - 6)
        tail = (cx + 60, tip[1] - length)
    arrow = cv.create_line(*tail, *tip, width=18, fill=COLORS[0],
                           arrow=tk.LAST, arrowshape=(46, 56, 24), capstyle=tk.ROUND)

    font = ("Segoe UI", 22, "bold")
    tx = max(20, min(tail[0], vw - 380))
    ty = tail[1] + 34 if from_below else tail[1] - 34
    text = cv.create_text(tx, ty, text=label, font=font, fill="black", width=360)
    x1, y1, x2, y2 = cv.bbox(text)
    bubble = cv.create_rectangle(x1 - 16, y1 - 10, x2 + 16, y2 + 10,
                                 fill="#fff4b0", outline="black", width=3)
    cv.tag_raise(text)

    root.update_idletasks()
    hwnd = user32.GetParent(root.winfo_id())
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                          style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)

    state = {"i": 0}

    def pulse():
        state["i"] ^= 1
        c = COLORS[state["i"]]
        cv.itemconfigure(box, outline=c, width=8 if state["i"] == 0 else 11)
        cv.itemconfigure(arrow, fill=c)
        root.attributes("-topmost", True)
        root.after(550, pulse)

    pulse()
    root.after(timeout * 1000, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
