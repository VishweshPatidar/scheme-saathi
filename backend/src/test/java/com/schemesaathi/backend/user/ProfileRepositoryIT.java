package com.schemesaathi.backend.user;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.simple.JdbcClient;

import com.schemesaathi.backend.TestcontainersConfiguration;

@SpringBootTest(properties = "saathi.telegram.bot-token=")
@Import(TestcontainersConfiguration.class)
class ProfileRepositoryIT {

	@Autowired
	ProfileRepository profiles;

	@Autowired
	UserRepository users;

	@Autowired
	JdbcClient jdbc;

	@BeforeEach
	void oneUserWhoAgreed() {
		jdbc.sql("DELETE FROM app_user").update(); // also removes profiles (ON DELETE CASCADE)
		users.saveConsent(42L, "hi");
	}

	@Test
	void noProfileIsEmptyNotNull() {
		assertThat(profiles.find(42L)).isEqualTo(Profile.EMPTY);
	}

	@Test
	void eachAnswerIsSavedWithoutTouchingTheOther() {
		profiles.saveAgeBand(42L, "41-50");
		profiles.saveOccupation(42L, "farmer");
		assertThat(profiles.find(42L)).isEqualTo(new Profile("41-50", "farmer"));

		profiles.saveAgeBand(42L, "51-70");
		assertThat(profiles.find(42L)).isEqualTo(new Profile("51-70", "farmer"));

		profiles.saveOccupation(42L, null); // skipped
		assertThat(profiles.find(42L)).isEqualTo(new Profile("51-70", null));
	}

	@Test
	void deleteRemovesTheRowButNotTheUser() {
		profiles.saveAgeBand(42L, "41-50");

		profiles.delete(42L);

		assertThat(jdbc.sql("SELECT count(*) FROM user_profile").query(Integer.class).single()).isZero();
		assertThat(users.touchConsentedUser(42L)).contains("hi");
	}
}
