package com.schemesaathi.backend.db;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.List;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.simple.JdbcClient;

import com.schemesaathi.backend.TestcontainersConfiguration;

/** Flyway runs V1 at startup; this checks the result in a real pgvector Postgres. */
@SpringBootTest(properties = "saathi.telegram.bot-token=")
@Import(TestcontainersConfiguration.class)
class MigrationIT {

	@Autowired
	JdbcClient jdbc;

	@Test
	void createsAllTables() {
		List<String> tables = jdbc.sql("""
				SELECT table_name FROM information_schema.tables
				WHERE table_schema = 'public' AND table_name <> 'flyway_schema_history'
				ORDER BY table_name
				""").query(String.class).list();

		assertThat(tables).containsExactly(
				"app_user", "chat_session", "query_log", "scheme", "scheme_chunk", "user_profile");
	}

	@Test
	void enablesPgvectorWith768Dimensions() {
		assertThat(jdbc.sql("SELECT count(*) FROM pg_extension WHERE extname = 'vector'")
				.query(Integer.class).single()).isEqualTo(1);
		// format_type shows the declared column type, including the dimension.
		String type = jdbc.sql("""
				SELECT format_type(atttypid, atttypmod) FROM pg_attribute
				WHERE attrelid = 'scheme_chunk'::regclass AND attname = 'embedding'
				""").query(String.class).single();
		assertThat(type).isEqualTo("vector(768)");
	}

	@Test
	void deletingAUserCascadesToProfileAndSession() {
		jdbc.sql("INSERT INTO app_user (user_id) VALUES (1)").update();
		jdbc.sql("INSERT INTO user_profile (user_id, age_band) VALUES (1, '26-35')").update();
		jdbc.sql("INSERT INTO chat_session (user_id, expires_at) VALUES (1, now())").update();

		jdbc.sql("DELETE FROM app_user WHERE user_id = 1").update();

		assertThat(jdbc.sql("SELECT count(*) FROM user_profile").query(Integer.class).single()).isZero();
		assertThat(jdbc.sql("SELECT count(*) FROM chat_session").query(Integer.class).single()).isZero();
	}
}
