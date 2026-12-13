package com.schemesaathi.backend.bot;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.verifyNoMoreInteractions;
import static org.mockito.Mockito.when;

import java.nio.charset.StandardCharsets;
import java.util.List;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.ArgumentCaptor;
import org.mockito.InOrder;

import com.schemesaathi.backend.log.QueryLogRepository;
import com.schemesaathi.backend.log.UserRef;
import com.schemesaathi.backend.telegram.InlineButton;
import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.user.Profile;
import com.schemesaathi.backend.user.ProfileRepository;

class ProfileWizardTest {

	private static final long USER = 555;

	private final TelegramClient telegram = mock(TelegramClient.class);
	private final ProfileRepository profiles = mock(ProfileRepository.class);
	private final QueryLogRepository queryLog = mock(QueryLogRepository.class);
	private final UserRef userRef = new UserRef("test-secret-that-is-long-enough-123456");
	private final ProfileWizard wizard = new ProfileWizard(telegram, profiles, queryLog, userRef);

	@Test
	void firstTimeShowsTheNoticeBeforeAnythingIsSaved() {
		when(profiles.find(USER)).thenReturn(Profile.EMPTY);

		wizard.open(USER, USER, "hi");

		assertThat(buttonValues(Messages.profileNotice("hi"))).containsExactly("profile:start", "profile:no");
		verify(profiles).find(USER);
		verifyNoMoreInteractions(profiles);
	}

	@Test
	void noticeSaysTheProfileGoesToGoogle() {
		assertThat(Messages.profileNotice("en")).contains("save them", "Google's AI", "Telegram ID is not sent");
		assertThat(Messages.profileNotice("hi")).contains("सेव करता हूँ", "Google के AI", "Telegram ID Google को नहीं");
	}

	@Test
	void savedProfileIsShownWithChangeAndDelete() {
		when(profiles.find(USER)).thenReturn(new Profile("41-50", null));

		wizard.open(USER, USER, "en");

		assertThat(buttonValues("Your details:\n• Age: 41–50\n• Work: not given"))
				.containsExactly("profile:start", "profile:delete");
	}

	@Test
	void noThanksSavesNothing() {
		tap("no");

		verify(telegram).sendMessage(USER, Messages.profileDeclined("en"));
		verifyNoInteractions(profiles, queryLog);
	}

	@Test
	void stepsGoFromAgeToOccupationToSummary() {
		tap("start");
		assertThat(buttonValues(Messages.profileAskAge("en"))).containsExactly("profile:age:18-40",
				"profile:age:41-50", "profile:age:51-70", "profile:age:over 70", "profile:age:skip");

		tap("age:41-50");
		verify(profiles).saveAgeBand(USER, "41-50");
		assertThat(buttonValues(Messages.profileAskOccupation("en"))).hasSize(8)
				.contains("profile:job:farmer", "profile:job:skip");

		when(profiles.find(USER)).thenReturn(new Profile("41-50", "farmer"));
		tap("job:farmer");
		verify(profiles).saveOccupation(USER, "farmer");
		verify(telegram).sendMessage(eq(USER), contains("• Age: 41–50\n• Work: Farmer\n\nNow ask"));
	}

	@Test
	void skipClearsThatAnswerAndMovesOn() {
		tap("age:skip");

		verify(profiles).saveAgeBand(USER, null);
		verify(telegram).sendButtons(eq(USER), eq(Messages.profileAskOccupation("en")), any());
	}

	@Test
	void skippingBothLeavesNoRowBehind() {
		when(profiles.find(USER)).thenReturn(Profile.EMPTY);

		tap("job:skip");

		verify(profiles).delete(USER);
		verify(telegram).sendMessage(USER, Messages.profileNothingSaved("en"));
	}

	@Test
	void deleteAlsoRemovesTheProfileFromLoggedQuestions() {
		tap("delete");

		InOrder order = inOrder(queryLog, profiles, telegram);
		order.verify(queryLog).forgetProfile(userRef.of(USER));
		order.verify(profiles).delete(USER);
		order.verify(telegram).sendMessage(USER, Messages.profileDeleted("en"));
	}

	@ParameterizedTest
	@ValueSource(strings = { "", "age", "age:", "age:17", "job:astronaut", "age:farmer", "other:x" })
	void unknownValuesAreNeverSaved(String step) {
		tap(step);

		verifyNoInteractions(profiles, queryLog, telegram);
	}

	@Test
	void everyLabelExistsInBothLanguages() {
		for (String lang : List.of("hi", "en")) {
			assertThat(ProfileWizard.AGES).allSatisfy(o -> assertThat(o.label(lang)).isNotBlank());
			assertThat(ProfileWizard.OCCUPATIONS).allSatisfy(o -> assertThat(o.label(lang)).isNotBlank());
		}
		// rag-service accepts at most 40 characters per field
		assertThat(ProfileWizard.OCCUPATIONS).allSatisfy(o -> assertThat(o.value().length()).isLessThanOrEqualTo(40));
		verify(telegram, never()).sendMessage(anyLong(), anyString());
	}

	private void tap(String step) {
		wizard.handleButton(USER, USER, "en", "profile:" + step);
	}

	@SuppressWarnings("unchecked")
	private List<String> buttonValues(String text) {
		ArgumentCaptor<List<InlineButton>> buttons = ArgumentCaptor.forClass(List.class);
		verify(telegram).sendButtons(eq(USER), eq(text), buttons.capture());
		List<String> values = buttons.getValue().stream().map(InlineButton::data).toList();
		assertThat(values).allSatisfy(v -> // Telegram rejects longer values
				assertThat(v.getBytes(StandardCharsets.UTF_8).length).isLessThanOrEqualTo(64));
		return values;
	}
}
