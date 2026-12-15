package com.schemesaathi.backend.limits;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Component;

/**
 * Decides whether a question may go to the AI, by counting {@code query_log} rows. No extra table or library, and
 * the counts survive a restart.
 *
 * <p>"Daily" is the last 24 hours, not the calendar day. Google's free quota resets at midnight Pacific time (early
 * afternoon in India), so counting per Indian day could allow 300 questions in the evening and 300 more the next
 * morning: 600 in one Google day, where only 500 are free. A rolling window never allows more than the limit in any
 * 24 hours.
 *
 * <p>Check first, save the row later is safe here only because {@code TelegramPoller} handles one update at a time.
 * With parallel handling, two questions could both see "19 so far".
 */
@Component
@EnableConfigurationProperties(LimitProperties.class)
public class RateLimiter {

	public enum Decision {
		ALLOWED, GLOBAL_LIMIT, USER_LIMIT, TOO_FAST
	}

	private record Usage(int everyone, int mine, boolean tooFast) {
	}

	private final JdbcClient jdbc;
	private final LimitProperties limits;

	public RateLimiter(JdbcClient jdbc, LimitProperties limits) {
		this.jdbc = jdbc;
		this.limits = limits;
	}

	public Decision check(String userRef) {
		// The row is saved when the answer is ready, so "created_at - total time" is when the question was started.
		// Measured from created_at, a question typed while the bot was still answering would wrongly be "too fast".
		Usage usage = jdbc.sql("""
				SELECT count(*) AS everyone,
				       count(*) FILTER (WHERE user_ref = :userRef) AS mine,
				       coalesce(bool_or(created_at - coalesce((timings_ms ->> 'total')::int, 0) * interval '1 millisecond'
				                        > now() - :minIntervalMs * interval '1 millisecond')
				                FILTER (WHERE user_ref = :userRef), false) AS too_fast
				FROM query_log
				WHERE created_at > now() - interval '24 hours'
				""")
				.param("userRef", userRef)
				.param("minIntervalMs", limits.userMinInterval().toMillis())
				.query(Usage.class)
				.single();
		if (usage.everyone() >= limits.globalDaily()) {
			return Decision.GLOBAL_LIMIT;
		}
		if (usage.mine() >= limits.userDaily()) {
			return Decision.USER_LIMIT;
		}
		return usage.tooFast() ? Decision.TOO_FAST : Decision.ALLOWED;
	}

	/** For the message that tells users their limit. */
	public int userDailyLimit() {
		return limits.userDaily();
	}
}
