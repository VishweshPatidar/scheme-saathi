package com.schemesaathi.backend.log;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import com.schemesaathi.backend.telegram.TelegramProperties;

@Configuration
@EnableConfigurationProperties(LogProperties.class)
class LogConfig {

	static final int MIN_SECRET_LENGTH = 32;

	/**
	 * Fails at startup, with a clear message, if the bot would run without a proper secret. Better than finding
	 * out at the first question, or silently logging with a guessable key.
	 */
	@Bean
	UserRef userRef(LogProperties props, TelegramProperties telegram) {
		String secret = props.hmacSecret();
		if (secret.length() >= MIN_SECRET_LENGTH) {
			return new UserRef(secret);
		}
		if (telegram.hasToken()) {
			throw new IllegalStateException("LOG_HMAC_SECRET must be set (at least " + MIN_SECRET_LENGTH
					+ " characters) when TELEGRAM_BOT_TOKEN is set. See .env.example for how to generate one.");
		}
		// No bot token means no questions arrive (e.g. tests). A throwaway key keeps the context startable.
		return new UserRef(java.util.UUID.randomUUID().toString() + java.util.UUID.randomUUID());
	}
}
