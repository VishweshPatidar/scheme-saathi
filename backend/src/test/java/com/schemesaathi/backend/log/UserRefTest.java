package com.schemesaathi.backend.log;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;

import com.schemesaathi.backend.telegram.TelegramProperties;

class UserRefTest {

	private static final String SECRET = "test-secret-that-is-long-enough-123456";

	@Test
	void sameIdGivesSameRefAndNeverContainsTheId() {
		UserRef refs = new UserRef(SECRET);

		String ref = refs.of(987654321L);

		assertThat(ref).isEqualTo(refs.of(987654321L))
				.startsWith("hmac:").hasSize(5 + 64)
				.doesNotContain("987654321");
		assertThat(refs.of(987654322L)).isNotEqualTo(ref);
	}

	@Test
	void differentSecretGivesDifferentRef() {
		assertThat(new UserRef(SECRET).of(1L)).isNotEqualTo(new UserRef(SECRET + "x").of(1L));
	}

	@Test
	void knownValueMatchesStandardHmacSha256() {
		// Expected value computed independently with Python: hmac.new(b"key", b"42", hashlib.sha256).hexdigest()
		assertThat(new UserRef("key").of(42L)).isEqualTo("hmac:f2991b7ce981d0b5adc5e6a0f31acaeb407bfc21354bbcc31a0c43eaffa83d65");
	}

	@Test
	void startupFailsWhenBotRunsWithoutASecret() {
		TelegramProperties withToken = new TelegramProperties("123:abc", "https://api.telegram.org", null);

		assertThatThrownBy(() -> new LogConfig().userRef(new LogProperties("short", 90), withToken))
				.isInstanceOf(IllegalStateException.class)
				.hasMessageContaining("LOG_HMAC_SECRET");
	}

	@Test
	void withoutBotTokenAThrowawaySecretIsUsed() {
		TelegramProperties noToken = new TelegramProperties("", "https://api.telegram.org", null);

		assertThat(new LogConfig().userRef(new LogProperties("", 90), noToken).of(1L)).startsWith("hmac:");
	}

	@Test
	void toStringHidesTheSecret() {
		assertThat(new UserRef(SECRET).toString()).doesNotContain(SECRET);
		assertThat(new LogProperties(SECRET, 90).toString()).doesNotContain(SECRET);
	}

	@Test
	void retentionOfZeroDaysIsRefusedBecauseItWouldDeleteEverything() {
		assertThatThrownBy(() -> new LogProperties(SECRET, 0)).hasMessageContaining("QUERY_LOG_RETENTION_DAYS");
	}
}
