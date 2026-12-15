package com.schemesaathi.backend.limits;

import java.time.Duration;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * How many questions are allowed, from {@code saathi.limits.*} (env USER_DAILY_LIMIT, USER_MIN_INTERVAL_S,
 * GLOBAL_DAILY_LIMIT). "Daily" means the last 24 hours, see {@link RateLimiter}.
 *
 * @param globalDaily for all users together; 0 stops all questions
 */
@ConfigurationProperties("saathi.limits")
public record LimitProperties(
		@DefaultValue("20") int userDaily,
		@DefaultValue("5s") Duration userMinInterval,
		@DefaultValue("300") int globalDaily) {
}
