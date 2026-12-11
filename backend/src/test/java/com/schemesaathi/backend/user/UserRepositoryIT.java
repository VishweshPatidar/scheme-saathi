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
	void unknownUserHasNoConsentAndIsNotStored() {
		assertThat(users.touchConsentedUser(42L)).isEmpty();
		assertThat(users.setLang(42L, "en")).isFalse();

		assertThat(jdbc.sql("SELECT count(*) FROM app_user").query(Integer.class).single()).isZero();
	}

	@Test
	void consentStoresLanguageAndTime() {
		users.saveConsent(42L, "en");

		assertThat(users.touchConsentedUser(42L)).contains("en");
		assertThat(jdbc.sql("SELECT consent_at FROM app_user WHERE user_id = 42").query(OffsetDateTime.class).single())
				.isNotNull();
	}

	@Test
	void agreeingTwiceKeepsTheFirstConsentTimeAndTakesTheNewLanguage() {
		users.saveConsent(42L, "hi");
		jdbc.sql("UPDATE app_user SET consent_at = now() - interval '1 day' WHERE user_id = 42").update();

		users.saveConsent(42L, "en");

		assertThat(users.touchConsentedUser(42L)).contains("en");
		assertThat(jdbc.sql("SELECT consent_at < now() - interval '23 hours' FROM app_user WHERE user_id = 42")
				.query(Boolean.class).single()).isTrue();
	}

	@Test
	void rowWithoutConsentTimeCountsAsNotAgreed() {
		jdbc.sql("INSERT INTO app_user (user_id) VALUES (42)").update();

		assertThat(users.touchConsentedUser(42L)).isEmpty();
		assertThat(users.setLang(42L, "en")).isFalse();
	}

	@Test
	void setLangChangesTheSavedLanguage() {
		users.saveConsent(42L, "hi");

		assertThat(users.setLang(42L, "en")).isTrue();

		assertThat(users.touchConsentedUser(42L)).contains("en");
	}

	@Test
	void everyMessageMovesLastSeenForward() {
		users.saveConsent(42L, "hi");
		jdbc.sql("UPDATE app_user SET last_seen_at = now() - interval '1 day' WHERE user_id = 42").update();

		users.touchConsentedUser(42L);

		assertThat(jdbc.sql("SELECT last_seen_at > now() - interval '1 minute' FROM app_user WHERE user_id = 42")
				.query(Boolean.class).single()).isTrue();
	}
}
