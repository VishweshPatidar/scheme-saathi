package com.schemesaathi.backend.user;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/**
 * Stores the minimum per-user data (Telegram id, language, consent time) in {@code app_user}.
 * Plain SQL through {@link JdbcClient}: no JPA, so every query is visible here.
 */
@Repository
public class UserRepository {

	private final JdbcClient jdbc;

	public UserRepository(JdbcClient jdbc) {
		this.jdbc = jdbc;
	}

	/**
	 * Records that the user was seen now: inserts a new row, or only updates {@code last_seen_at}.
	 * One statement (INSERT ... ON CONFLICT), so two messages arriving at once cannot create a duplicate.
	 */
	public void upsertSeen(long userId) {
		jdbc.sql("""
				INSERT INTO app_user (user_id, last_seen_at) VALUES (:userId, now())
				ON CONFLICT (user_id) DO UPDATE SET last_seen_at = now()
				""")
				.param("userId", userId)
				.update();
	}
}
