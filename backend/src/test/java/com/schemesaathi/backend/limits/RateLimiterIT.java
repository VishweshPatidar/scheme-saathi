package com.schemesaathi.backend.limits;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Duration;
import java.util.UUID;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.simple.JdbcClient;

import com.schemesaathi.backend.TestcontainersConfiguration;
import com.schemesaathi.backend.limits.RateLimiter.Decision;

/** Real Postgres: the limits are SQL time arithmetic, which a mock could not check. */
@SpringBootTest(properties = "saathi.telegram.bot-token=")
@Import(TestcontainersConfiguration.class)
class RateLimiterIT {

	private static final String ME = "hmac:me";
	private static final String OTHER = "hmac:other";

	@Autowired
	JdbcClient jdbc;

	@Autowired
	RateLimiter configured;

	@BeforeEach
	void cleanTable() {
		jdbc.sql("DELETE FROM query_log").update();
	}

	@Test
	void firstQuestionIsAllowed() {
		assertThat(configured.check(ME)).isEqualTo(Decision.ALLOWED);
	}

	@Test
	void twentyFirstQuestionIsRefusedWithTheDefaultSettings() {
		questions(ME, 19, Duration.ofHours(1));
		assertThat(configured.check(ME)).isEqualTo(Decision.ALLOWED); // number 20

		questions(ME, 1, Duration.ofHours(1));
		assertThat(configured.check(ME)).isEqualTo(Decision.USER_LIMIT); // number 21
		assertThat(configured.check(OTHER)).isEqualTo(Decision.ALLOWED);
	}

	@Test
	void questionsOlderThan24HoursDoNotCount() {
		questions(ME, 20, Duration.ofHours(25));

		assertThat(configured.check(ME)).isEqualTo(Decision.ALLOWED);
	}

	@Test
	void globalLimitCountsAllUsersAndStopsANewUserToo() {
		RateLimiter limiter = limiter(20, 5, 4);
		questions(ME, 2, Duration.ofHours(1));
		questions(OTHER, 1, Duration.ofHours(1));
		assertThat(limiter.check("hmac:new")).isEqualTo(Decision.ALLOWED);

		questions(OTHER, 1, Duration.ofHours(1));
		assertThat(limiter.check("hmac:new")).isEqualTo(Decision.GLOBAL_LIMIT);
	}

	@Test
	void zeroGlobalLimitStopsEverything() {
		assertThat(limiter(20, 5, 0).check(ME)).isEqualTo(Decision.GLOBAL_LIMIT);
	}

	@Test
	void secondQuestionWithinTheIntervalIsTooFast() {
		RateLimiter limiter = limiter(20, 60, 300); // 60 s, so a slow test machine changes nothing
		question(ME, Duration.ofSeconds(10), 2000);

		assertThat(limiter.check(ME)).isEqualTo(Decision.TOO_FAST);
		assertThat(limiter.check(OTHER)).isEqualTo(Decision.ALLOWED);
	}

	@Test
	void afterTheIntervalTheNextQuestionIsAllowed() {
		question(ME, Duration.ofSeconds(70), 2000);

		assertThat(limiter(20, 60, 300).check(ME)).isEqualTo(Decision.ALLOWED);
	}

	@Test
	void questionTypedDuringASlowAnswerIsNotTooFast() {
		// Saved just now, but it took 90 s to answer: the question itself was started 90 s ago.
		question(ME, Duration.ZERO, 90_000);

		assertThat(limiter(20, 60, 300).check(ME)).isEqualTo(Decision.ALLOWED);
	}

	private RateLimiter limiter(int userDaily, int intervalSeconds, int globalDaily) {
		return new RateLimiter(jdbc, new LimitProperties(userDaily, Duration.ofSeconds(intervalSeconds), globalDaily));
	}

	private void questions(String userRef, int count, Duration ago) {
		for (int i = 0; i < count; i++) {
			question(userRef, ago, 2000);
		}
	}

	private void question(String userRef, Duration savedAgo, int tookMs) {
		jdbc.sql("""
				INSERT INTO query_log (request_id, user_ref, question, status, created_at, timings_ms)
				VALUES (:id, :ref, 'q', 'answered', now() - :ago * interval '1 second',
				        jsonb_build_object('total', :took))
				""")
				.param("id", UUID.randomUUID())
				.param("ref", userRef)
				.param("ago", savedAgo.toSeconds())
				.param("took", tookMs)
				.update();
	}
}
