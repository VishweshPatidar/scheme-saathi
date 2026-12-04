package com.schemesaathi.backend.telegram.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/** Envelope every Bot API method returns: {"ok":true,"result":...} or {"ok":false,"error_code":..,"description":..}. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record TelegramResponse<T>(
		boolean ok,
		T result,
		@JsonProperty("error_code") Integer errorCode,
		String description) {
}
