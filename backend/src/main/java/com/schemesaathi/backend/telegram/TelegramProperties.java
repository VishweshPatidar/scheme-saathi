package com.schemesaathi.backend.telegram;

import java.time.Duration;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Telegram settings, bound from {@code saathi.telegram.*} in application.yaml (which reads env vars).
 *
 * @param botToken    secret token from BotFather; blank disables polling
 * @param baseUrl     Telegram Bot API base URL (overridable for tests)
 * @param pollTimeout how long Telegram may hold a getUpdates call open (long polling)
 */
@ConfigurationProperties("saathi.telegram")
public record TelegramProperties(
		@DefaultValue("") String botToken,
		@DefaultValue("https://api.telegram.org") String baseUrl,
		@DefaultValue("30s") Duration pollTimeout) {

	public boolean hasToken() {
		return botToken != null && !botToken.isBlank();
	}

	/** Never print the token, even by accident (records include all fields in toString). */
	@Override
	public String toString() {
		return "TelegramProperties[botToken=***, baseUrl=" + baseUrl + ", pollTimeout=" + pollTimeout + "]";
	}
}
