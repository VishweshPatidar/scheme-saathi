package com.schemesaathi.backend.telegram;

/**
 * A button shown under a message.
 *
 * @param text what the user sees
 * @param data what Telegram sends back when it is tapped (at most 64 bytes)
 */
public record InlineButton(String text, String data) {
}
