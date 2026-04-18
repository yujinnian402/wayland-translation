#!/usr/bin/env python3
import sys

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk


class ManualInputDialog(Gtk.Dialog):
    def __init__(self):
        super().__init__(title='Quick Translate - 手动输入')
        self.set_default_size(560, 120)
        self.set_border_width(10)
        self.set_keep_above(True)
        self.set_modal(True)

        self.add_button('取消', Gtk.ResponseType.CANCEL)
        ok_btn = self.add_button('翻译', Gtk.ResponseType.OK)
        ok_btn.get_style_context().add_class('suggested-action')

        box = self.get_content_area()
        box.set_spacing(8)

        hint = Gtk.Label(label='输入英文后按 Enter 翻译')
        hint.set_xalign(0.0)
        box.add(hint)

        self.entry = Gtk.Entry()
        self.entry.set_activates_default(True)
        self.entry.set_hexpand(True)
        box.add(self.entry)

        self.set_default_response(Gtk.ResponseType.OK)
        self.show_all()
        self.entry.grab_focus()

    def get_text(self) -> str:
        return self.entry.get_text().strip()


def main() -> int:
    dialog = ManualInputDialog()
    response = dialog.run()
    text = dialog.get_text()
    dialog.destroy()

    if response != Gtk.ResponseType.OK:
        return 1
    if not text:
        return 2

    print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
