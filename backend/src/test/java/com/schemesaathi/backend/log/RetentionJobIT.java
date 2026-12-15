package com.schemesaathi.backend.log;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.UUID;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.scheduling.config.ScheduledTaskHolder;

import com.schemesaathi.backend.TestcontainersConfiguration;

@SpringBootTest(properties = "saathi.telegram.bot-token=")
@Import(TestcontainersConfiguration.class)
class RetentionJobIT {

	@Autowired
	QueryLogRetention retention;

	@Autowired
	ScheduledTaskHolder scheduler;

	@Autowired
	JdbcClient jdbc;

	@BeforeEach
	void cleanTable() {
		jdbc.sql("DELETE FROM query_log").update();
	}

	@Test
	void rowsOlderThan90DaysGoAndNewerOnesStay() {
		row("too old", 91);
		row("still allowed", 89);
		row("today", 0);

		retention.deleteOldRows();

		assertThat(jdbc.sql("SELECT question FROM query_log").query(String.class).list())
				.containsExactlyInAnyOrder("still allowed", "today");
	}

	@Test
	void theJobIsReallyScheduled() {
		// Without @EnableScheduling, @Scheduled is silently ignored: the test above would still pass.
		assertThat(scheduler.getScheduledTasks()).extracting(Object::toString)
				.anyMatch(task -> task.contains("QueryLogRetention.deleteOldRows"));
	}

	private void row(String question, int daysAgo) {
		jdbc.sql("""
				INSERT INTO query_log (request_id, user_ref, question, status, created_at)
				VALUES (:id, 'hmac:x', :question, 'answered', now() - :days * interval '1 day')
				""")
				.param("id", UUID.randomUUID())
				.param("question", question)
				.param("days", daysAgo)
				.update();
	}
}
