package com.schemesaathi.backend.log;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

import tools.jackson.databind.json.JsonMapper;

/** Writes {@code query_log} rows with plain SQL. Lists and maps are turned into JSON text and cast to jsonb. */
@Repository
public class QueryLogRepository {

	private final JdbcClient jdbc;
	private final JsonMapper json;

	public QueryLogRepository(JdbcClient jdbc, JsonMapper json) {
		this.jdbc = jdbc;
		this.json = json;
	}

	public void save(QueryLogEntry e) {
		jdbc.sql("""
				INSERT INTO query_log (request_id, user_ref, lang, question, profile, status, answer, retrieved, sources,
				                       grounding_warnings, model, usage, timings_ms, error)
				VALUES (:requestId, :userRef, :lang, :question, CAST(:profile AS jsonb), :status, :answer,
				        CAST(:retrieved AS jsonb), CAST(:sources AS jsonb), CAST(:warnings AS jsonb), CAST(:model AS jsonb),
				        CAST(:usage AS jsonb), CAST(:timings AS jsonb), :error)
				""")
				.param("requestId", e.requestId())
				.param("userRef", e.userRef())
				.param("lang", e.lang())
				.param("question", e.question())
				.param("profile", toJson(e.profile()))
				.param("status", e.status())
				.param("answer", e.answer())
				.param("retrieved", toJson(e.retrieved()))
				.param("sources", toJson(e.sources()))
				.param("warnings", toJson(e.groundingWarnings()))
				.param("model", toJson(e.model()))
				.param("usage", toJson(e.usage()))
				.param("timings", toJson(e.timingsMs()))
				.param("error", e.error())
				.update();
	}

	/** Removes the profile from all of this user's old rows; the questions stay. */
	public void forgetProfile(String userRef) {
		jdbc.sql("UPDATE query_log SET profile = NULL WHERE user_ref = :userRef AND profile IS NOT NULL")
				.param("userRef", userRef)
				.update();
	}

	/** Removes all rows of this user: questions, answers and everything else. */
	public void deleteAllOf(String userRef) {
		jdbc.sql("DELETE FROM query_log WHERE user_ref = :userRef").param("userRef", userRef).update();
	}

	/** Returns how many rows were removed. */
	public int deleteOlderThanDays(int days) {
		return jdbc.sql("DELETE FROM query_log WHERE created_at < now() - :days * interval '1 day'")
				.param("days", days)
				.update();
	}

	private String toJson(Object value) {
		return value == null ? null : json.writeValueAsString(value);
	}
}
