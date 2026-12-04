package com.schemesaathi.backend.telegram.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/** The sender. languageCode is the Telegram app language, a hint for picking hi/en later. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record User(
		long id,
		@JsonProperty("is_bot") boolean isBot,
		@JsonProperty("language_code") String languageCode) {
}
