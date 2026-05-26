"""
Практическая работа №5. Редактор HSL, вариант 1.

Требования:
- загрузка PNG/JPEG/BMP;
- ручное преобразование RGB -> HSL и HSL -> RGB;
- три ползунка Hue, Saturation, Lightness;
- отображение результата в реальном времени;
- сохранение результата;
- вариант 1: при расчете светлоты L используется только красный канал R.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageTk
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


SUPPORTED_OPEN_TYPES = [
    ("Изображения", "*.png *.jpg *.jpeg *.bmp"),
    ("PNG", "*.png"),
    ("JPEG", "*.jpg *.jpeg"),
    ("BMP", "*.bmp"),
    ("Все файлы", "*.*"),
]

SUPPORTED_SAVE_TYPES = [
    ("PNG", "*.png"),
    ("JPEG", "*.jpg"),
    ("BMP", "*.bmp"),
]

# ---------------------------------------------------------------------------
# ФОРМУЛЫ RGB <-> HSL
# ---------------------------------------------------------------------------
def rgb_to_hsl(rgb):
    """Конвертация RGB в HSL (L = красный канал)"""

    # Нормализуем в [0, 1]
    img = rgb / 255.0
    r, g, b = img[..., 0], img[..., 1], img[..., 2]

    # Находим максимум, минимум и разницу
    c_max = np.maximum(np.maximum(r, g), b)
    c_min = np.minimum(np.minimum(r, g), b)
    delta = c_max - c_min

    # Вычисляем Hue
    h = np.zeros_like(r)

    # Где есть цвет (не серый)
    has_color = delta > 0

    # Случай: красный максимальный
    mask = has_color & (c_max == r)
    h[mask] = 60 * ((g[mask] - b[mask]) / delta[mask] % 6)

    # Случай: зеленый максимальный
    mask = has_color & (c_max == g)
    h[mask] = 60 * ((b[mask] - r[mask]) / delta[mask] + 2)

    # Случай: синий максимальный
    mask = has_color & (c_max == b)
    h[mask] = 60 * ((r[mask] - g[mask]) / delta[mask] + 4)

    # Lightness = красный канал
    l = r.copy()

    # Вычисляем Saturation
    s = np.zeros_like(r)

    # Для тёмных (L <= 0.5)
    dark = has_color & (l <= 0.5) & (l > 0)
    s[dark] = delta[dark] / (2 * l[dark])

    # Для светлых (L > 0.5)
    light = has_color & (l > 0.5) & (l < 1)
    s[light] = delta[light] / (2 - 2 * l[light])

    # Полностью яркие
    s[has_color & (l >= 1)] = 1

    return h % 360, np.clip(s, 0, 1), l


def _hue_channel_to_rgb(p: np.ndarray, q: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Вспомогательная функция для HSL -> RGB по формуле Hue2RGB."""
    t = t.copy()
    t[t < 0.0] += 1.0
    t[t > 1.0] -= 1.0

    result = np.empty_like(t, dtype=np.float32)

    mask_1 = t < (1.0 / 6.0)
    mask_2 = (t >= (1.0 / 6.0)) & (t < 0.5)
    mask_3 = (t >= 0.5) & (t < (2.0 / 3.0))
    mask_4 = ~(mask_1 | mask_2 | mask_3)

    result[mask_1] = p[mask_1] + (q[mask_1] - p[mask_1]) * 6.0 * t[mask_1]
    result[mask_2] = q[mask_2]
    result[mask_3] = p[mask_3] + (q[mask_3] - p[mask_3]) * ((2.0 / 3.0) - t[mask_3]) * 6.0
    result[mask_4] = p[mask_4]

    return result


def hsl_to_rgb(h, s, l):
    """Преобразование HSL в RGB."""

    h = h % 360
    s = np.clip(s, 0, 1)
    l = np.clip(l, 0, 1)

    q = np.where(l < 0.5, l * (1 + s), l + s - l * s)
    p = 2 * l - q

    hk = h / 360

    r = _hue_channel_to_rgb(p, q, hk + 1 / 3)
    g = _hue_channel_to_rgb(p, q, hk)
    b = _hue_channel_to_rgb(p, q, hk - 1 / 3)

    rgb = np.stack([r, g, b], axis=-1)
    rgb = np.clip(np.round(rgb * 255), 0, 255).astype(np.uint8)

    return rgb


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------

class HslEditorApp:
    def __init__(self, root: tk.Tk, initial_image: Optional[str] = None) -> None:
        self.root = root
        self.root.title("Практическая работа №5 - HSL редактор, вариант 1")
        self.root.geometry("1100x760")
        self.root.minsize(980, 680)

        self.original_image: Optional[Image.Image] = None
        self.original_rgb: Optional[np.ndarray] = None
        self.result_rgb: Optional[np.ndarray] = None
        self.h: Optional[np.ndarray] = None
        self.s: Optional[np.ndarray] = None
        self.l: Optional[np.ndarray] = None

        self.original_photo: Optional[ImageTk.PhotoImage] = None
        self.result_photo: Optional[ImageTk.PhotoImage] = None

        self.hue_var = tk.DoubleVar(value=0.0)
        self.saturation_var = tk.DoubleVar(value=100.0)
        self.lightness_var = tk.DoubleVar(value=0.0)

        self._build_interface()

        if initial_image:
            self.load_image_from_path(initial_image)

    def _build_interface(self) -> None:
        top = ttk.Frame(self.root, padding=10)
        top.pack(side=tk.TOP, fill=tk.X)

        ttk.Button(top, text="Загрузить изображение", command=self.open_image_dialog).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(top, text="Сохранить результат", command=self.save_image_dialog).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(top, text="Сбросить ползунки", command=self.reset_sliders).pack(side=tk.LEFT)

        self.status_label = ttk.Label(top, text="Загрузите PNG, JPEG или BMP.")
        self.status_label.pack(side=tk.LEFT, padx=20)

        image_frame = ttk.Frame(self.root, padding=10)
        image_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        left_frame = ttk.LabelFrame(image_frame, text="Исходное изображение", padding=8)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        self.original_label = ttk.Label(left_frame, anchor=tk.CENTER)
        self.original_label.pack(fill=tk.BOTH, expand=True)

        right_frame = ttk.LabelFrame(image_frame, text="Результат HSL-коррекции", padding=8)
        right_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 0))
        self.result_label = ttk.Label(right_frame, anchor=tk.CENTER)
        self.result_label.pack(fill=tk.BOTH, expand=True)

        sliders = ttk.LabelFrame(self.root, text="Параметры преобразования", padding=10)
        sliders.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=10)

        self._add_slider(
            sliders,
            label="Hue: сдвиг оттенка, градусы",
            variable=self.hue_var,
            from_=-180,
            to=180,
            row=0,
        )
        self._add_slider(
            sliders,
            label="Saturation: множитель насыщенности, %",
            variable=self.saturation_var,
            from_=0,
            to=200,
            row=1,
        )
        self._add_slider(
            sliders,
            label="Lightness: добавка к светлоте, %",
            variable=self.lightness_var,
            from_=-100,
            to=100,
            row=2,
        )

    def _add_slider(self, parent: ttk.Frame, label: str, variable: tk.DoubleVar, from_: int, to: int, row: int) -> None:
        ttk.Label(parent, text=label, width=38).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=5)
        scale = ttk.Scale(parent, from_=from_, to=to, variable=variable, command=lambda _value: self.update_preview())
        scale.grid(row=row, column=1, sticky="ew", padx=(0, 8), pady=5)
        value_label = ttk.Label(parent, width=8)
        value_label.grid(row=row, column=2, sticky="e", pady=5)

        def refresh_label(*_args: object) -> None:
            value_label.configure(text=f"{variable.get():.0f}")

        variable.trace_add("write", refresh_label)
        refresh_label()
        parent.columnconfigure(1, weight=1)

    def open_image_dialog(self) -> None:
        path = filedialog.askopenfilename(title="Выберите изображение", filetypes=SUPPORTED_OPEN_TYPES)
        if path:
            self.load_image_from_path(path)

    def load_image_from_path(self, path: str) -> None:
        try:
            image = Image.open(path).convert("RGB")
        except Exception as exc:
            messagebox.showerror("Ошибка загрузки", f"Не удалось открыть изображение:\n{exc}")
            return

        self.original_image = image
        self.original_rgb = np.array(image, dtype=np.uint8)
        self.h, self.s, self.l = rgb_to_hsl_variant1(self.original_rgb)
        self.status_label.configure(text=f"Загружено: {Path(path).name} | {image.width}x{image.height}")
        self.reset_sliders(update=False)
        self.update_preview()

    def reset_sliders(self, update: bool = True) -> None:
        self.hue_var.set(0.0)
        self.saturation_var.set(100.0)
        self.lightness_var.set(0.0)
        if update:
            self.update_preview()

    def update_preview(self) -> None:
        if self.original_image is None or self.h is None or self.s is None or self.l is None:
            return

        h_shift = self.hue_var.get()
        s_multiplier = self.saturation_var.get() / 100.0
        l_shift = self.lightness_var.get() / 100.0

        new_h = (self.h + h_shift) % 360.0
        new_s = np.clip(self.s * s_multiplier, 0.0, 1.0)
        new_l = np.clip(self.l + l_shift, 0.0, 1.0)

        self.result_rgb = hsl_to_rgb(new_h, new_s, new_l)

        original_preview = self._make_preview_image(self.original_image)
        result_preview = self._make_preview_image(Image.fromarray(self.result_rgb, mode="RGB"))

        self.original_photo = ImageTk.PhotoImage(original_preview)
        self.result_photo = ImageTk.PhotoImage(result_preview)
        self.original_label.configure(image=self.original_photo)
        self.result_label.configure(image=self.result_photo)

    def _make_preview_image(self, image: Image.Image, max_size: Tuple[int, int] = (500, 500)) -> Image.Image:
        preview = image.copy()
        preview.thumbnail(max_size, Image.Resampling.LANCZOS)
        return preview

    def save_image_dialog(self) -> None:
        if self.result_rgb is None:
            messagebox.showwarning("Нет изображения", "Сначала загрузите изображение.")
            return

        path = filedialog.asksaveasfilename(
            title="Сохранить результат",
            defaultextension=".png",
            filetypes=SUPPORTED_SAVE_TYPES,
        )
        if not path:
            return

        try:
            Image.fromarray(self.result_rgb, mode="RGB").save(path)
            messagebox.showinfo("Сохранено", f"Файл сохранен:\n{path}")
        except Exception as exc:
            messagebox.showerror("Ошибка сохранения", f"Не удалось сохранить файл:\n{exc}")


def main() -> None:
    initial_image = sys.argv[1] if len(sys.argv) > 1 else None
    root = tk.Tk()
    app = HslEditorApp(root, initial_image=initial_image)
    root.mainloop()


if __name__ == "__main__":
    main()
