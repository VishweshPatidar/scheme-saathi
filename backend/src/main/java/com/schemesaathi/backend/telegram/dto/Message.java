package com.schemesaathi.backend.telegram.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * A Telegram message. Deliberately maps only what the bot needs: no names, usernames,
 * phone numbers or media, so personal data never enters the app by accident.
 *
 * @param text null for non-text messages (photos, stickers, voice...)
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record Message(
		@JsonProperty("message_id") long messageId,
		Chat chat,
		User from,
		String text) {
}
