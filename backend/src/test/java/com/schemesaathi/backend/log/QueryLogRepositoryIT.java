package com.schemesaathi.backend.log;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.simple.JdbcClient;

import com.schemesaathi.backend.TestcontainersConfiguration;
import com.schemesaathi.backend.rag.AskResponse.RetrievedChunk;
import com.schemesaathi.backend.rag.AskResponse.Source;
import com.schemesaathi.backend.user.Profile;

/** Real Postgres in Docker (Testcontainers), so the jsonb casts are checked for real. */
@SpringBootTest(properties = "saathi.telegram.bot-token=")
@Import(TestcontainersConfiguration.class)
class QueryLogRepositoryIT {

	@Autowired
	QueryLogRepository repository;

	@Autowired
	JdbcClient jdbc;

	@BeforeEach
	void cleanTable() {
		jdbc.sql("DELETE FROM query_log").update();
	}

	@Test
	void savesAnsweredRowWithJsonColumns() {
		UUID id = UUID.randomUUID();
		Source source = new Source(1, "pm-kisan", "PM-KISAN", "https://pmkisan.gov.in/", LocalDate.of(2026, 12, 5), null);

		repository.save(new QueryLogEntry(id, "hmac:abc", "hi", "PM Kisan kya hai?", new Profile("41-50", "farmer"), "answered", "Answer [1]",
				List.of(new RetrievedChunk(12, "pm-kisan", "benefits", 0.81, "sha256:x")), List.of(source),
				List.of(), Map.of("prompt_version", "v1"), Map.of("prompt_tokens", 500),
				Map.of("rag_total", 3000, "total", 3100), null));

		Map<String, Object> row = jdbc.sql("""
				SELECT user_ref, status, sources->0->>'url' AS url, sources->0->>'last_verified' AS verified,
				       retrieved->0->>'chunk_id' AS chunk, profile::text AS profile, timings_ms->>'total' AS total,
				       jsonb_array_length(grounding_warnings) AS warnings, created_at IS NOT NULL AS has_time
				FROM query_log WHERE request_id = :id
				""").param("id", id).query().singleRow();
		assertThat(row).containsEntry("user_ref", "hmac:abc").containsEntry("status", "answered")
				.containsEntry("url", "https://pmkisan.gov.in/").containsEntry("verified", "2026-12-05")
				.containsEntry("chunk", "12")
				.containsEntry("profile", "{\"age_band\": \"41-50\", \"occupation\": \"farmer\"}").containsEntry("total", "3100")
				.containsEntry("warnings", 0).containsEntry("has_time", true);
	}

	@Test
	void forgetProfileClearsOnlyThatUsersProfileAndKeepsTheQuestions() {
		for (String ref : List.of("hmac:abc", "hmac:abc", "hmac:other")) {
			repository.save(new QueryLogEntry(UUID.randomUUID(), ref, "en", "q", new Profile("41-50", null), "no_match",
					null, null, null, null, null, null, null, null));
		}

		repository.forgetProfile("hmac:abc");

		assertThat(jdbc.sql("SELECT user_ref FROM query_log WHERE profile IS NOT NULL").query(String.class).list())
				.containsExactly("hmac:other");
		assertThat(jdbc.sql("SELECT count(*) FROM query_log").query(Integer.class).single()).isEqualTo(3);
	}

	@Test
	void savesErrorRowWithNullJsonColumns() {
		UUID id = UUID.randomUUID();

		repository.save(new QueryLogEntry(id, "hmac:abc", "en", "q", null, "error", null, null, null, null, null, null,
				Map.of("total", 40000), "rag_timeout"));

		assertThat(jdbc.sql("SELECT error FROM query_log WHERE request_id = :id AND sources IS NULL")
				.param("id", id).query(String.class).single()).isEqualTo("rag_timeout");
	}
}
