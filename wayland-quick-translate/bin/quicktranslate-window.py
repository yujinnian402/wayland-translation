#!/usr/bin/env python3
import argparse
import base64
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
    def __init__(self, source_text: str, translated_text: str):
        super().__init__(title='Quick Translate')
        self.set_default_size(560, 360)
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

    def _on_toggle_pin(self, button: Gtk.ToggleButton):
        keep = button.get_active()
        self.set_keep_above(keep)
        button.set_label('置顶' if keep else '取消置顶')

    def _on_copy_clicked(self, _button: Gtk.Button, translated_text: str):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(translated_text, -1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--source-b64', required=True)
    parser.add_argument('--translated-b64', required=True)
    args = parser.parse_args()

    source_text = _decode_b64(args.source_b64)
    translated_text = _decode_b64(args.translated_b64)

    if not translated_text:
        return 1

    win = TranslateWindow(source_text, translated_text)
    win.connect('destroy', Gtk.main_quit)
    win.show_all()
    Gtk.main()
    return 0


if __name__ == '__main__':
    sys.exit(main())
