package com.schemesaathi.backend.bot;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;

import org.junit.jupiter.api.Test;

import com.schemesaathi.backend.rag.Turn;

class ConversationMemoryTest {

	/** A clock the test can move forward by hand. */
	private static final class FakeClock extends Clock {

		private Instant now = Instant.parse("2026-12-13T10:00:00Z");

		void advance(Duration d) {
			now = now.plus(d);
		}

		@Override
		public Instant instant() {
			return now;
		}

		@Override
		public java.time.ZoneId getZone() {
			return ZoneOffset.UTC;
		}

		@Override
		public Clock withZone(java.time.ZoneId zone) {
			return this;
		}
	}

	private final FakeClock clock = new FakeClock();
	private final ConversationMemory memory = new ConversationMemory(Duration.ofMinutes(30), clock);

	@Test
	void newUserHasNoHistory() {
		assertThat(memory.history(1)).isEmpty();
	}

	@Test
	void remembersQuestionAndAnswerInOrder() {
		memory.remember(1, "PM Kisan kya hai?", "पीएम-किसान ... [1]");

		assertThat(memory.history(1)).containsExactly(Turn.user("PM Kisan kya hai?"), Turn.assistant("पीएम-किसान ... [1]"));
	}

	@Test
	void keepsOnlyTheLastThreeTurns() {
		for (int i = 1; i <= 4; i++) {
			memory.remember(1, "q" + i, "a" + i);
		}

		assertThat(memory.history(1)).extracting(Turn::text).containsExactly("q2", "a2", "q3", "a3", "q4", "a4");
	}

	@Test
	void forgetsAfterThirtyQuietMinutes() {
		memory.remember(1, "q1", "a1");

		clock.advance(Duration.ofMinutes(29));
		assertThat(memory.history(1)).hasSize(2);

		clock.advance(Duration.ofMinutes(1));
		assertThat(memory.history(1)).isEmpty();
	}

	@Test
	void eachNewAnswerRestartsTheThirtyMinutes() {
		memory.remember(1, "q1", "a1");
		clock.advance(Duration.ofMinutes(20));
		memory.remember(1, "q2", "a2");
		clock.advance(Duration.ofMinutes(20));

		assertThat(memory.history(1)).extracting(Turn::text).containsExactly("q1", "a1", "q2", "a2");
	}

	@Test
	void usersDoNotSeeEachOthersHistory() {
		memory.remember(1, "mine", "a");

		assertThat(memory.history(2)).isEmpty();
	}

	@Test
	void expiredUsersAreRemovedFromMemory() {
		memory.remember(1, "q", "a");
		clock.advance(Duration.ofHours(1));

		memory.remember(2, "q", "a");

		assertThat(memory.size()).isEqualTo(1);
	}

	@Test
	void forgetRemovesEverything() {
		memory.remember(1, "q", "a");

		memory.forget(1);

		assertThat(memory.history(1)).isEmpty();
	}

	@Test
	void veryLongAnswersAreCutToWhatRagServiceAccepts() {
		memory.remember(1, "q", "x".repeat(3000));

		assertThat(memory.history(1).get(1).text()).hasSize(2000);
	}
}
