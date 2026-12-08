package com.schemesaathi.backend.user;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.OffsetDateTime;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.simple.JdbcClient;

import com.schemesaathi.backend.TestcontainersConfiguration;

@SpringBootTest(properties = "saathi.telegram.bot-token=")
@Import(TestcontainersConfiguration.class)
class UserRepositoryIT {

	@Autowired
	UserRepository users;

	@Autowired
	JdbcClient jdbc;

	@BeforeEach
	void cleanTable() {
		jdbc.sql("DELETE FROM app_user").update();
	}

	@Test
	void firstSightingInsertsUserWithDefaults() {
		users.upsertSeen(42L);

		assertThat(jdbc.sql("SELECT lang FROM app_user WHERE user_id = 42").query(String.class).single())
				.isEqualTo("hi");
		assertThat(jdbc.sql("SELECT consent_at IS NULL FROM app_user WHERE user_id = 42").query(Boolean.class).single())
				.isTrue();
		assertThat(jdbc.sql("SELECT last_seen_at FROM app_user WHERE user_id = 42").query(OffsetDateTime.class).single())
				.isNotNull();
	}

	@Test
	void repeatSightingKeepsOneRowAndMovesLastSeenForward() {
		users.upsertSeen(42L);
		jdbc.sql("UPDATE app_user SET last_seen_at = now() - interval '1 day', lang = 'en' WHERE user_id = 42").update();

		users.upsertSeen(42L);

		assertThat(jdbc.sql("SELECT count(*) FROM app_user").query(Integer.class).single()).isEqualTo(1);
		assertThat(jdbc.sql("SELECT last_seen_at > now() - interval '1 minute' FROM app_user WHERE user_id = 42")
				.query(Boolean.class).single()).isTrue();
		// Only last_seen_at changes: the user's saved language must survive.
		assertThat(jdbc.sql("SELECT lang FROM app_user WHERE user_id = 42").query(String.class).single())
				.isEqualTo("en");
	}
}
