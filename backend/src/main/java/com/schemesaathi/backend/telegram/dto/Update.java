package com.schemesaathi.backend.telegram.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/** One incoming Telegram update: either a message or a button tap, never both. The other field is null. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record Update(
		@JsonProperty("update_id") long updateId,
		Message message,
		@JsonProperty("callback_query") CallbackQuery callbackQuery) {

	/** An update that carries a message. */
	public static Update ofMessage(long updateId, Message message) {
		return new Update(updateId, message, null);
	}
}
