#!/usr/bin/env python3
import os
import sys
import traceback


def _max_chars() -> int:
    raw = os.environ.get('MANUAL_INPUT_MAX_CHARS', '4000').strip()
    try:
        value = int(raw)
    except Exception:
        value = 4000
    return max(1, value)


def _append_log(message: str):
    path = os.environ.get('QT_MANUAL_LOG_FILE', '/tmp/quicktranslate-manual.log')
    try:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(message.rstrip('\n') + '\n')
    except Exception:
        pass


def run_gtk(max_chars: int) -> int:
    import gi
    gi.require_version('Gdk', '3.0')
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gdk, GLib, Gtk

    class ManualInputDialog(Gtk.Dialog):
        def __init__(self):
            super().__init__(title='Quick Translate - 手动输入')
            self.max_chars = max_chars
            self.set_default_size(640, 320)
            self.set_border_width(10)
            self.set_keep_above(True)
            self.set_modal(True)
            self.set_skip_taskbar_hint(False)
            self.set_skip_pager_hint(True)

            self.add_button('取消', Gtk.ResponseType.CANCEL)
            ok_btn = self.add_button('翻译', Gtk.ResponseType.OK)
            ok_btn.get_style_context().add_class('suggested-action')

            box = self.get_content_area()
            box.set_spacing(8)

            hint = Gtk.Label(label='Enter 翻译，Shift+Enter 换行')
            hint.set_xalign(0.0)
            box.add(hint)

            frame = Gtk.Frame()
            frame.set_shadow_type(Gtk.ShadowType.IN)
            box.add(frame)

            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            frame.add(sw)

            self.text_view = Gtk.TextView()
            self.text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            self.text_view.set_accepts_tab(False)
            self.text_view.connect('key-press-event', self._on_key_press)
            sw.add(self.text_view)

            self.buffer = self.text_view.get_buffer()
            self.buffer.connect('changed', self._on_buffer_changed)

            self.counter = Gtk.Label()
            self.counter.set_xalign(1.0)
            box.add(self.counter)
            self._update_counter()

            self.set_default_response(Gtk.ResponseType.OK)
            self.show_all()
            self.present()
            self.present_with_time(Gtk.get_current_event_time())
            self.text_view.grab_focus()
            self._schedule_focus_boost()

        def get_text(self) -> str:
            start = self.buffer.get_start_iter()
            end = self.buffer.get_end_iter()
            return self.buffer.get_text(start, end, False).strip()

        def _on_key_press(self, _widget, event):
            if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                state = event.state
                has_shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
                if has_shift:
                    return False
                self.response(Gtk.ResponseType.OK)
                return True
            return False

        def _on_buffer_changed(self, _buffer):
            self._update_counter()

        def _update_counter(self):
            text = self.get_text()
            count = len(text)
            self.counter.set_text(f'{count}/{self.max_chars}')
            if count > self.max_chars:
                self.counter.set_markup(f'<span foreground="#c01c28">{count}/{self.max_chars}（超出）</span>')

        def _schedule_focus_boost(self):
            attempts = {'n': 0}

            def boost():
                if not self.get_visible():
                    return False
                self.present()
                self.present_with_time(Gtk.get_current_event_time())
                self.text_view.grab_focus()
                attempts['n'] += 1
                return attempts['n'] < 8

            GLib.timeout_add(120, boost)

    dialog = ManualInputDialog()
    response = dialog.run()
    text = dialog.get_text()
    dialog.destroy()

    if response != Gtk.ResponseType.OK:
        return 1
    if not text:
        return 2
    if len(text) > max_chars:
        return 3

    print(text)
    return 0


def main() -> int:
    max_chars = _max_chars()
    _append_log('manual-input: start')

    try:
        _append_log('manual-input: try gtk')
        return run_gtk(max_chars)
    except Exception:
        _append_log('manual-input: gtk failed')
        _append_log(traceback.format_exc())
        return 10


if __name__ == '__main__':
    sys.exit(main())
