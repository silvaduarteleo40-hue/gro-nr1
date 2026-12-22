"""Janela de captura fotográfica pela webcam/câmera do notebook ou tablet Windows."""

from __future__ import annotations

import os
import tempfile
import customtkinter as ctk
from tkinter import messagebox
from typing import Optional

from PIL import Image

from src.config import (
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_BG_CARD,
    COLOR_BG_MAIN,
    COLOR_DANGER,
    COLOR_PRIMARY,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
)
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL


class CameraCaptureDialog(ctk.CTkToplevel):
    """Pré-visualização ao vivo via OpenCV (cv2) com captura em um clique."""

    def __init__(self, master):
        super().__init__(master)
        self.captured_temp_path: Optional[str] = None
        self._cap = None
        self._last_frame_rgb = None
        self._running = False
        self._preview_img_ref = None

        self.title("Capturar Foto de Evidência — Câmera")
        self.geometry("720x580")
        self.minsize(640, 520)
        self.configure(fg_color=COLOR_BG_MAIN)
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_ui()
        self.after(100, self._start_camera)

    def _build_ui(self) -> None:
        header = ctk.CTkFrame(self, fg_color=COLOR_PRIMARY, corner_radius=0, height=56)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="Câmera — Captura de Evidência NR-1", font=FONT_SECTION, text_color="#FFFFFF").pack(
            side="left", padx=20, pady=14
        )

        card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        card.pack(fill="both", expand=True, padx=16, pady=14)

        self.lbl_preview = ctk.CTkLabel(
            card,
            text="Iniciando câmera...",
            font=FONT_BODY,
            text_color=COLOR_TEXT_MUTED,
            height=400,
        )
        self.lbl_preview.pack(fill="both", expand=True, padx=16, pady=(14, 10))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkButton(
            btn_row,
            text="Cancelar",
            font=FONT_BUTTON,
            fg_color="#718096",
            width=130,
            height=42,
            command=self._on_close,
        ).pack(side="left")

        self.btn_capture = ctk.CTkButton(
            btn_row,
            text="📷 Capturar Foto",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            width=200,
            height=42,
            state="disabled",
            command=self._capture,
        )
        self.btn_capture.pack(side="right")

    def _start_camera(self) -> None:
        try:
            import cv2

            self._cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            if not self._cap or not self._cap.isOpened():
                self._cap = cv2.VideoCapture(0)
            if not self._cap or not self._cap.isOpened():
                self.lbl_preview.configure(text="Nenhuma câmera/webcam disponível neste equipamento.")
                return
            self._running = True
            self.btn_capture.configure(state="normal")
            self._update_frame()
        except Exception as exc:
            self.lbl_preview.configure(text=f"Erro ao iniciar câmera: {exc}")

    def _update_frame(self) -> None:
        if not self._running or not self._cap:
            return
        try:
            import cv2

            ok, frame = self._cap.read()
            if ok and frame is not None:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                self._last_frame_rgb = rgb
                pil_img = Image.fromarray(rgb)
                pil_img.thumbnail((640, 400), Image.Resampling.LANCZOS)
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                self._preview_img_ref = ctk_img
                self.lbl_preview.configure(image=ctk_img, text="")
        except Exception:
            pass
        if self._running:
            self.after(40, self._update_frame)

    def _capture(self) -> None:
        if self._last_frame_rgb is None:
            messagebox.showwarning("Câmera", "Aguarde a imagem aparecer antes de capturar.", parent=self)
            return
        tmp_path = os.path.join(tempfile.gettempdir(), f"fgs_cam_{os.getpid()}.jpg")
        Image.fromarray(self._last_frame_rgb).save(tmp_path, format="JPEG", quality=92)
        self.captured_temp_path = tmp_path
        self._release()
        self.destroy()

    def _release(self) -> None:
        self._running = False
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None

    def _on_close(self) -> None:
        self._release()
        self.captured_temp_path = None
        self.destroy()
