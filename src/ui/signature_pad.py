"""Componente de assinatura desenhada na tela (mouse, caneta ou touch) com exportação PNG nítida."""

from __future__ import annotations

import os
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw

from src.config import COLOR_BORDER, COLOR_PRIMARY, COLOR_TEXT_MUTED
from src.ui.theme import FONT_SMALL


class SignaturePadWidget(ctk.CTkFrame):
    def __init__(self, master, width: int = 380, height: int = 140, existing_path: str = ""):
        super().__init__(master, fg_color="#FFFFFF", corner_radius=8, border_width=1, border_color=COLOR_BORDER)
        self.pad_w = width
        self.pad_h = height
        self._last_x = None
        self._last_y = None
        self.has_ink = False
        self.existing_path = existing_path if (existing_path and os.path.isfile(existing_path)) else ""

        # Imagem espelho em resolução 2x para sair bem nítida no PDF
        self.scale = 2
        self._img = Image.new("RGB", (self.pad_w * self.scale, self.pad_h * self.scale), (255, 255, 255))
        self._draw = ImageDraw.Draw(self._img)

        self.canvas = tk.Canvas(
            self,
            width=self.pad_w,
            height=self.pad_h,
            bg="#FFFFFF",
            highlightthickness=0,
            cursor="pencil",
        )
        self.canvas.pack(padx=6, pady=(6, 2))

        self.canvas.bind("<Button-1>", self._on_down)
        self.canvas.bind("<B1-Motion>", self._on_move)
        self.canvas.bind("<ButtonRelease-1>", self._on_up)

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=8, pady=(0, 6))

        hint = "Assinatura já salva (desenhe para substituir)" if self.existing_path else "Assine no quadro acima (mouse/touch)"
        self.lbl_hint = ctk.CTkLabel(footer, text=hint, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED)
        self.lbl_hint.pack(side="left")

        ctk.CTkButton(
            footer,
            text="Limpar",
            font=FONT_SMALL,
            fg_color="#718096",
            width=70,
            height=26,
            command=self.clear,
        ).pack(side="right")

        # Se já existe assinatura salva, renderiza uma prévia no canvas
        if self.existing_path:
            self._load_existing_preview(self.existing_path)

    def _load_existing_preview(self, path: str) -> None:
        try:
            from PIL import ImageTk

            with Image.open(path) as im:
                im_copy = im.convert("RGB")
                im_copy.thumbnail((self.pad_w, self.pad_h), Image.Resampling.LANCZOS)
                self._tk_preview = ImageTk.PhotoImage(im_copy)
                self.canvas.create_image(self.pad_w // 2, self.pad_h // 2, image=self._tk_preview)
        except Exception:
            pass

    def _on_down(self, event) -> None:
        if self.existing_path and not self.has_ink:
            self.canvas.delete("all")
            self.existing_path = ""
        self._last_x = event.x
        self._last_y = event.y
        self.has_ink = True
        r = 1.5
        self.canvas.create_oval(event.x - r, event.y - r, event.x + r, event.y + r, fill="#1B365D", outline="#1B365D")
        sx, sy = event.x * self.scale, event.y * self.scale
        self._draw.ellipse((sx - 3, sy - 3, sx + 3, sy + 3), fill=(27, 54, 93))

    def _on_move(self, event) -> None:
        if self._last_x is None or self._last_y is None:
            self._on_down(event)
            return
        self.canvas.create_line(
            self._last_x, self._last_y, event.x, event.y,
            fill="#1B365D", width=2.4, capstyle=tk.ROUND, smooth=True
        )
        self._draw.line(
            (self._last_x * self.scale, self._last_y * self.scale, event.x * self.scale, event.y * self.scale),
            fill=(27, 54, 93),
            width=5,
        )
        self._last_x = event.x
        self._last_y = event.y
        self.has_ink = True

    def _on_up(self, _event) -> None:
        self._last_x = None
        self._last_y = None

    def clear(self) -> None:
        self.canvas.delete("all")
        self._img = Image.new("RGB", (self.pad_w * self.scale, self.pad_h * self.scale), (255, 255, 255))
        self._draw = ImageDraw.Draw(self._img)
        self.has_ink = False
        self.existing_path = ""
        self.lbl_hint.configure(text="Assine no quadro acima (mouse/touch)")

    def save_png(self, dest_path: str) -> str:
        """Salva PNG se houve novo traço; caso contrário retorna o existing_path (ou vazio)."""
        if self.has_ink:
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            self._img.save(dest_path, format="PNG")
            self.existing_path = dest_path
            return dest_path
        return self.existing_path
