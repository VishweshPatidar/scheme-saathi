package com.schemesaathi.backend.user;

import java.util.Optional;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/**
 * Stores the minimum per-user data (Telegram id, language, consent time) in {@code app_user}.
 * Only {@link #saveConsent} creates a row, so nothing is stored about a user who has not agreed.
 * Plain SQL through {@link JdbcClient}: no JPA, so every query is visible here.
 */
@Repository
public class UserRepository {

	private final JdbcClient jdbc;

	public UserRepository(JdbcClient jdbc) {
		this.jdbc = jdbc;
	}

	/**
	 * The saved language ("hi" or "en") if the user has agreed, otherwise empty. Also moves {@code last_seen_at}
	 * forward: one UPDATE ... RETURNING does both, so every message costs one query instead of two.
	 */
	public Optional<String> touchConsentedUser(long userId) {
		return jdbc.sql("""
				UPDATE app_user SET last_seen_at = now()
				WHERE user_id = :userId AND consent_at IS NOT NULL
				RETURNING lang
				""")
				.param("userId", userId)
				.query(String.class)
				.optional();
	}

	/**
	 * Records that the user agreed, and the language of the button they tapped. Tapping again keeps the first
	 * consent time (COALESCE returns its first non-null value) and only changes the language.
	 */
	public void saveConsent(long userId, String lang) {
		jdbc.sql("""
				INSERT INTO app_user (user_id, lang, consent_at, last_seen_at) VALUES (:userId, :lang, now(), now())
				ON CONFLICT (user_id) DO UPDATE SET
				  lang = excluded.lang,
				  consent_at = COALESCE(app_user.consent_at, excluded.consent_at),
				  last_seen_at = now()
				""")
				.param("userId", userId)
				.param("lang", lang)
				.update();
	}

	/** Removes the user. Their profile and session go too (ON DELETE CASCADE in the schema). */
	public void delete(long userId) {
		jdbc.sql("DELETE FROM app_user WHERE user_id = :userId").param("userId", userId).update();
	}

	/** Changes the language of a user who has agreed. Returns false, and stores nothing, if they have not. */
	public boolean setLang(long userId, String lang) {
		return jdbc.sql("UPDATE app_user SET lang = :lang WHERE user_id = :userId AND consent_at IS NOT NULL")
				.param("userId", userId)
				.param("lang", lang)
				.update() > 0;
	}
}
