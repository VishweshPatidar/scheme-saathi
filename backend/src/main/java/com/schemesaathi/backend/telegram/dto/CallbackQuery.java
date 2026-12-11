package com.schemesaathi.backend.telegram.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

/**
 * Sent when a user taps a button under one of the bot's messages.
 *
 * @param from    who tapped
 * @param message the message the button belongs to; Telegram may leave it out for old messages
 * @param data    the value we attached to the button, e.g. "consent:hi"
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record CallbackQuery(String id, User from, Message message, String data) {
}
