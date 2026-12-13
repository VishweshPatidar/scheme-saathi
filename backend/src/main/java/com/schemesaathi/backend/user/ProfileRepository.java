package com.schemesaathi.backend.user;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/**
 * Reads and writes {@code user_profile}. The table also has state, gender and income columns. We don't ask for
 * those, because they would change few or no answers with today's schemes.
 */
@Repository
public class ProfileRepository {

	private final JdbcClient jdbc;

	public ProfileRepository(JdbcClient jdbc) {
		this.jdbc = jdbc;
	}

	/** The saved profile, or {@link Profile#EMPTY} if there is none. Never null. */
	public Profile find(long userId) {
		return jdbc.sql("SELECT age_band, occupation FROM user_profile WHERE user_id = :userId")
				.param("userId", userId)
				.query((rs, row) -> new Profile(rs.getString("age_band"), rs.getString("occupation")))
				.optional()
				.orElse(Profile.EMPTY);
	}

	/** @param ageBand null clears it */
	public void saveAgeBand(long userId, String ageBand) {
		jdbc.sql("""
				INSERT INTO user_profile (user_id, age_band) VALUES (:userId, :value)
				ON CONFLICT (user_id) DO UPDATE SET age_band = excluded.age_band, updated_at = now()
				""")
				.param("userId", userId)
				.param("value", ageBand)
				.update();
	}

	/** @param occupation null clears it */
	public void saveOccupation(long userId, String occupation) {
		jdbc.sql("""
				INSERT INTO user_profile (user_id, occupation) VALUES (:userId, :value)
				ON CONFLICT (user_id) DO UPDATE SET occupation = excluded.occupation, updated_at = now()
				""")
				.param("userId", userId)
				.param("value", occupation)
				.update();
	}

	public void delete(long userId) {
		jdbc.sql("DELETE FROM user_profile WHERE user_id = :userId").param("userId", userId).update();
	}
}
