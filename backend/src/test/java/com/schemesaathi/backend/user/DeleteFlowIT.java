package com.schemesaathi.backend.user;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.simple.JdbcClient;

import com.schemesaathi.backend.TestcontainersConfiguration;
import com.schemesaathi.backend.log.QueryLogEntry;
import com.schemesaathi.backend.log.QueryLogRepository;
import com.schemesaathi.backend.log.UserRef;

/** The promise "delete everything", checked against every table that holds user data. */
@SpringBootTest(properties = "saathi.telegram.bot-token=")
@Import(TestcontainersConfiguration.class)
class DeleteFlowIT {

	private static final long ME = 42;
	private static final long OTHER = 43;

	@Autowired
	UserDataService service;

	@Autowired
	UserRepository users;

	@Autowired
	ProfileRepository profiles;

	@Autowired
	QueryLogRepository queryLog;

	@Autowired
	UserRef userRef;

	@Autowired
	JdbcClient jdbc;

	@BeforeEach
	void twoUsersWithDataInEveryTable() {
		jdbc.sql("DELETE FROM app_user").update();
		jdbc.sql("DELETE FROM query_log").update();
		for (long user : new long[] { ME, OTHER }) {
			users.saveConsent(user, "hi");
			profiles.saveAgeBand(user, "41-50");
			jdbc.sql("INSERT INTO chat_session (user_id, expires_at) VALUES (:id, now())").param("id", user).update();
			queryLog.save(new QueryLogEntry(UUID.randomUUID(), userRef.of(user), "hi", "q", null, "answered", "a", null,
					null, null, null, null, null, null));
		}
	}

	@Test
	void removesTheUserFromEveryTableAndLeavesOthersAlone() {
		// If this line fails, a new table holds user data: fill it in the setup above and delete it in UserDataService.
		assertThat(rowsPerTable(ME)).hasSizeGreaterThanOrEqualTo(4).allSatisfy((table, rows) ->
				assertThat(rows).as("test rows in %s", table).isPositive());
		Map<String, Integer> othersBefore = rowsPerTable(OTHER);

		service.deleteEverything(ME);

		assertThat(rowsPerTable(ME)).allSatisfy((table, rows) -> assertThat(rows).as(table).isZero());
		assertThat(rowsPerTable(OTHER)).isEqualTo(othersBefore);
		assertThat(users.touchConsentedUser(ME)).isEmpty(); // the next message gets the consent question
	}

	@Test
	void ifOneDeleteFailsNothingIsDeleted() {
		Map<String, Integer> before = rowsPerTable(ME);
		jdbc.sql("CREATE FUNCTION refuse() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RAISE EXCEPTION ''no''; END'").update();
		jdbc.sql("CREATE TRIGGER refuse BEFORE DELETE ON app_user FOR EACH ROW EXECUTE FUNCTION refuse()").update();
		try {
			assertThatThrownBy(() -> service.deleteEverything(ME)).isInstanceOf(DataAccessException.class);

			assertThat(rowsPerTable(ME)).isEqualTo(before); // the questions, deleted first, are back
		}
		finally {
			jdbc.sql("DROP TRIGGER refuse ON app_user").update();
			jdbc.sql("DROP FUNCTION refuse()").update();
		}
	}

	@Test
	void deletingAUserWithoutDataIsFine() {
		assertThatCode(() -> service.deleteEverything(999)).doesNotThrowAnyException();
	}

	/** Finds the tables by their columns instead of a fixed list, so a table added later is checked too. */
	private Map<String, Integer> rowsPerTable(long userId) {
		Map<String, Integer> rows = new LinkedHashMap<>();
		jdbc.sql("""
				SELECT table_name, column_name FROM information_schema.columns
				WHERE table_schema = 'public' AND column_name IN ('user_id', 'user_ref') ORDER BY table_name
				""").query().listOfRows().forEach(c -> {
			String column = (String) c.get("column_name");
			Object value = column.equals("user_id") ? (Object) userId : userRef.of(userId);
			rows.put((String) c.get("table_name"),
					jdbc.sql("SELECT count(*) FROM %s WHERE %s = :v".formatted(c.get("table_name"), column))
							.param("v", value).query(Integer.class).single());
		});
		return rows;
	}
}
