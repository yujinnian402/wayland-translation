#!/usr/bin/env python3
import argparse
import base64
import os
import sys

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk


def _decode_b64(value: str) -> str:
    try:
        return base64.b64decode(value.encode('utf-8')).decode('utf-8', errors='replace')
    except Exception:
        return ''


class TranslateWindow(Gtk.Window):
    def __init__(self, source_text: str, translated_text: str, source_image_file: str = '', translated_image_file: str = ''):
        super().__init__(title='Quick Translate')
        has_images = bool(source_image_file and translated_image_file)
        self.set_default_size(1200 if has_images else 560, 760 if has_images else 360)
        self.set_keep_above(True)
        self.set_position(Gtk.WindowPosition.CENTER)

        header = Gtk.HeaderBar()
        header.set_title('Quick Translate')
        header.set_subtitle('Drag this window by the title bar')
        header.set_show_close_button(True)
        self.set_titlebar(header)

        self._pin_btn = Gtk.ToggleButton(label='置顶')
        self._pin_btn.set_active(True)
        self._pin_btn.connect('toggled', self._on_toggle_pin)
        header.pack_end(self._pin_btn)

        copy_btn = Gtk.Button(label='复制译文')
        copy_btn.connect('clicked', self._on_copy_clicked, translated_text)
        header.pack_start(copy_btn)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_border_width(10)

        if has_images:
            paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
            paned.add1(self._image_section('原图', source_image_file))
            paned.add2(self._image_section('译图（覆盖翻译）', translated_image_file))
            root.pack_start(paned, True, True, 0)

            expander = Gtk.Expander(label='文本详情（可选）')
            detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            detail.pack_start(self._section('原文', source_text), True, True, 0)
            detail.pack_start(self._section('译文', translated_text), True, True, 0)
            expander.add(detail)
            root.pack_start(expander, False, True, 0)
        else:
            root.pack_start(self._section('原文', source_text), True, True, 0)
            root.pack_start(self._section('译文', translated_text), True, True, 0)

        self.add(root)

    def _section(self, title: str, text: str) -> Gtk.Widget:
        frame = Gtk.Frame(label=title)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)

        tv = Gtk.TextView()
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv.set_editable(False)
        tv.set_cursor_visible(False)
        tv.get_buffer().set_text(text)

        sw.add(tv)
        frame.add(sw)
        return frame

    def _image_section(self, title: str, image_path: str) -> Gtk.Widget:
        frame = Gtk.Frame(label=title)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)

        if image_path and os.path.exists(image_path):
            image = Gtk.Image.new_from_file(image_path)
            sw.add(image)
        else:
            sw.add(Gtk.Label(label='Image not found'))

        frame.add(sw)
        return frame

    def _on_toggle_pin(self, button: Gtk.ToggleButton):
        keep = button.get_active()
        self.set_keep_above(keep)
        button.set_label('置顶' if keep else '取消置顶')

    def _on_copy_clicked(self, _button: Gtk.Button, translated_text: str):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(translated_text, -1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-b64', default='')
    parser.add_argument('--translated-b64', default='')
    parser.add_argument('--source-image-file', default='')
    parser.add_argument('--translated-image-file', default='')
    args = parser.parse_args()

    source_text = _decode_b64(args.source_b64)
    translated_text = _decode_b64(args.translated_b64)

    has_images = bool(args.source_image_file and args.translated_image_file)
    if not translated_text and not has_images:
        return 1

    win = TranslateWindow(source_text, translated_text, args.source_image_file, args.translated_image_file)
    win.connect('destroy', Gtk.main_quit)
    win.show_all()
    Gtk.main()
    return 0


if __name__ == '__main__':
    sys.exit(main())
