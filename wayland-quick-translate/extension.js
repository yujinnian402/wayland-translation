import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import Soup from 'gi://Soup?version=3.0';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const KEY_SHORTCUT = 'translate-shortcut';

function _clipboardGetText(type) {
    return new Promise(resolve => {
        St.Clipboard.get_default().get_text(type, (_clipboard, text) => {
            resolve(typeof text === 'string' ? text : '');
        });
    });
}

function _soupRead(session, message, timeoutSeconds) {
    return new Promise((resolve, reject) => {
        session.timeout = timeoutSeconds;

        session.send_and_read_async(
            message,
            GLib.PRIORITY_DEFAULT,
            null,
            (self, result) => {
                try {
                    const bytes = session.send_and_read_finish(result);
                    const responseBody = new TextDecoder().decode(bytes.get_data());
                    resolve(responseBody);
                } catch (error) {
                    reject(error);
                }
            }
        );
    });
}

export default class QuickTranslateExtension extends Extension {
    enable() {
        this._settings = this.getSettings();
        this._httpSession = new Soup.Session();

        const shortcut = this._settings.get_strv(KEY_SHORTCUT)?.[0] ?? 'unknown';
        const actionMode = Shell.ActionMode.NORMAL ?? Shell.ActionMode.ALL;

        try {
            Main.wm.addKeybinding(
                KEY_SHORTCUT,
                this._settings,
                Meta.KeyBindingFlags.NONE,
                actionMode,
                () => {
                    console.log('[quicktranslate] hotkey callback fired');
                    this._onTrigger().catch(error => {
                        logError(error, '[quicktranslate] translation failed');
                        Main.notify('Quick Translate', `Translation failed: ${error.message}`);
                    });
                }
            );
            console.log(`[quicktranslate] keybinding registered: ${shortcut}`);
        } catch (error) {
            logError(error, '[quicktranslate] addKeybinding failed');
            Main.notify('Quick Translate', `Hotkey registration failed: ${error.message}`);
        }

        Main.notify('Quick Translate', `Enabled (${shortcut}). Select text then press shortcut.`);
    }

    disable() {
        if (this._settings) {
            Main.wm.removeKeybinding(KEY_SHORTCUT);
        }

        this._settings = null;
        this._httpSession = null;
    }

    async _onTrigger() {
        console.log('[quicktranslate] trigger start');
        // Wayland security model forbids direct app text scraping.
        // PRIMARY is the safest system-wide selection channel when available.
        let selectedText = (await _clipboardGetText(St.ClipboardType.PRIMARY)).trim();

        if (!selectedText) {
            selectedText = (await _clipboardGetText(St.ClipboardType.CLIPBOARD)).trim();
        }

        if (!selectedText) {
            console.log('[quicktranslate] no selected text');
            Main.notify('Quick Translate', 'No selected text detected.');
            return;
        }

        const source = this._settings.get_string('source-lang');
        const target = this._settings.get_string('target-lang');
        const apiUrl = this._settings.get_string('api-url');
        const timeoutSeconds = this._settings.get_int('request-timeout-seconds');

        const uri = GLib.Uri.parse(
            `${apiUrl}?q=${encodeURIComponent(selectedText)}&langpair=${encodeURIComponent(`${source}|${target}`)}`,
            GLib.UriFlags.NONE
        );

        const message = Soup.Message.new('GET', uri.to_string());
        const body = await _soupRead(this._httpSession, message, timeoutSeconds);

        let translated = '';
        try {
            const payload = JSON.parse(body);
            translated = payload?.responseData?.translatedText ?? '';
        } catch (error) {
            throw new Error('Invalid API response format');
        }

        if (!translated) {
            console.log('[quicktranslate] empty translation result');
            Main.notify('Quick Translate', 'Empty translation result.');
            return;
        }

        console.log('[quicktranslate] translation success');
        Main.notify('Quick Translate', `${selectedText}\n→\n${translated}`);
    }
}
