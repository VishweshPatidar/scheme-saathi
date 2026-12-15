package com.schemesaathi.backend.bot;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Optional;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.NullSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.ArgumentCaptor;
import org.mockito.InOrder;
import org.springframework.transaction.CannotCreateTransactionException;

import com.schemesaathi.backend.log.LogProperties;
import com.schemesaathi.backend.telegram.InlineButton;
import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.user.UserDataService;
import com.schemesaathi.backend.user.UserRepository;

class CommandHandlerTest {

	private static final long USER = 555;

	private final TelegramClient telegram = mock(TelegramClient.class);
	private final UserRepository users = mock(UserRepository.class);
	private final ProfileWizard profileWizard = mock(ProfileWizard.class);
	private final UserDataService userData = mock(UserDataService.class);
	private final ConversationMemory memory = new ConversationMemory(Duration.ofMinutes(30));
	private final CommandHandler commands = new CommandHandler(telegram, users, profileWizard, userData, memory,
			new LogProperties("", 90));

	@Test
	void consentQuestionHasOneButtonPerLanguageAndStoresNothing() {
		commands.askConsent(USER);

		assertThat(sentButtons(Messages.consent(90))).containsExactly(
				new InlineButton(Messages.AGREE_HI, "consent:hi"),
				new InlineButton(Messages.AGREE_EN, "consent:en"));
		verifyNoInteractions(users);
	}

	@Test
	void consentTextSaysWhatIsStoredAndThatGoogleSeesQuestions() {
		// The promise made to users. If this fails, someone changed the text: check it is still true.
		assertThat(Messages.consent(90)).contains("Telegram ID", "Google", "its people may read them", "Aadhaar",
				"not a government bot", "after 90 days", "90 दिन बाद", "/delete", "उसके लोग इन्हें पढ़ सकते हैं", "सरकारी बॉट नहीं");
		assertThat(Messages.consent(90).length()).isLessThan(AnswerFormatter.TELEGRAM_MAX_CHARS);
	}

	@ParameterizedTest
	@ValueSource(strings = { "hi", "en" })
	void tappingAgreeSavesConsentFirstAndThenWelcomes(String lang) {
		commands.handleButton(USER, USER, "consent:" + lang);

		InOrder order = inOrder(users, telegram); // never say "welcome" before the consent is really saved
		order.verify(users).saveConsent(USER, lang);
		order.verify(telegram).sendMessage(USER, Messages.welcome(lang));
	}

	@ParameterizedTest
	@NullSource
	@ValueSource(strings = { "", "consent", "consent:", "consent:fr", "other:hi" })
	void unknownButtonValuesDoNothing(String data) {
		commands.handleButton(USER, USER, data);

		verifyNoInteractions(users, telegram);
	}

	@ParameterizedTest
	@CsvSource({ "/lang en, en", "/lang EN, en", "/lang english, en", "/lang hi, hi", "/lang  हिंदी, hi",
			"/lang@SchemeSaathiBot en, en" })
	void langCommandSwitchesLanguage(String text, String expected) {
		when(users.setLang(USER, expected)).thenReturn(true);

		commands.handleCommand(USER, USER, "hi", text);

		verify(users).setLang(USER, expected);
		verify(telegram).sendMessage(USER, Messages.langChanged(expected));
	}

	@ParameterizedTest
	@ValueSource(strings = { "/lang", "/lang tamil" })
	void langWithoutAKnownLanguageShowsButtons(String text) {
		commands.handleCommand(USER, USER, "hi", text);

		assertThat(sentButtons(Messages.CHOOSE_LANG)).extracting(InlineButton::data)
				.containsExactly("lang:hi", "lang:en");
		verify(users, never()).setLang(anyLong(), anyString());
	}

	@Test
	void langButtonSwitchesLanguage() {
		when(users.setLang(USER, "en")).thenReturn(true);

		commands.handleButton(USER, USER, "lang:en");

		verify(telegram).sendMessage(USER, Messages.langChanged("en"));
	}

	@Test
	void langButtonWithoutConsentAsksForConsent() {
		when(users.setLang(USER, "en")).thenReturn(false);

		commands.handleButton(USER, USER, "lang:en");

		verify(telegram).sendButtons(eq(USER), eq(Messages.consent(90)), any());
		verify(telegram, never()).sendMessage(anyLong(), anyString());
	}

	@Test
	void profileCommandOpensTheWizard() {
		commands.handleCommand(USER, USER, "en", "/profile");

		verify(profileWizard).open(USER, USER, "en");
	}

	@Test
	void profileButtonGoesToTheWizardInTheSavedLanguage() {
		when(users.touchConsentedUser(USER)).thenReturn(Optional.of("en"));

		commands.handleButton(USER, USER, "profile:age:41-50");

		verify(profileWizard).handleButton(USER, USER, "en", "profile:age:41-50");
	}

	@Test
	void profileButtonWithoutConsentAsksForConsentAndSavesNothing() {
		when(users.touchConsentedUser(USER)).thenReturn(Optional.empty());

		commands.handleButton(USER, USER, "profile:age:41-50");

		verifyNoInteractions(profileWizard);
		verify(telegram).sendButtons(eq(USER), eq(Messages.consent(90)), any());
	}

	@Test
	void deleteAsksFirstAndDeletesNothingYet() {
		commands.handleCommand(USER, USER, "en", "/delete");

		assertThat(sentButtons(Messages.deleteConfirm("en"))).containsExactly(
				new InlineButton("Yes, delete everything", "delete:yes"),
				new InlineButton("No, keep it", "delete:no"));
		verifyNoInteractions(userData);
	}

	@Test
	void yesDeletesDatabaseRowsAndMemoryAndThenConfirms() {
		when(users.touchConsentedUser(USER)).thenReturn(Optional.of("en"));
		memory.remember(USER, "PM Kisan kya hai?", "...");

		commands.handleButton(USER, USER, "delete:yes");

		InOrder order = inOrder(userData, telegram); // never say "deleted" before it is true
		order.verify(userData).deleteEverything(USER);
		order.verify(telegram).sendMessage(USER, Messages.deleted("en"));
		assertThat(memory.history(USER)).isEmpty();
	}

	@Test
	void noKeepsEverything() {
		when(users.touchConsentedUser(USER)).thenReturn(Optional.of("en"));
		memory.remember(USER, "PM Kisan kya hai?", "...");

		commands.handleButton(USER, USER, "delete:no");

		verify(telegram).sendMessage(USER, Messages.deleteCancelled("en"));
		verifyNoInteractions(userData);
		assertThat(memory.history(USER)).isNotEmpty();
	}

	@Test
	void failedDeleteNeverSaysDeleted() {
		when(users.touchConsentedUser(USER)).thenReturn(Optional.of("en"));
		doThrow(new CannotCreateTransactionException("db down")).when(userData).deleteEverything(USER);

		assertThatThrownBy(() -> commands.handleButton(USER, USER, "delete:yes"))
				.isInstanceOf(CannotCreateTransactionException.class); // UpdateRouter turns it into "unavailable"

		verifyNoInteractions(telegram);
	}

	@Test
	void someoneWhoNeverAgreedCanDeleteTooAndIsAnsweredInBothLanguages() {
		when(users.touchConsentedUser(USER)).thenReturn(Optional.empty());

		commands.askDelete(USER, Optional.empty());
		commands.handleButton(USER, USER, "delete:yes");

		assertThat(sentButtons(Messages.deleteConfirm("hi") + "\n\n" + Messages.deleteConfirm("en"))).hasSize(2);
		verify(userData).deleteEverything(USER);
		verify(telegram).sendMessage(USER, Messages.deleted("hi") + "\n\n" + Messages.deleted("en"));
	}

	@Test
	void startWelcomesInTheSavedLanguage() {
		commands.handleCommand(USER, USER, "en", "/start");

		verify(telegram).sendMessage(USER, Messages.welcome("en"));
	}

	@ParameterizedTest
	@ValueSource(strings = { "/help", "/something" })
	void helpAndUnknownCommandsShowHelp(String text) {
		commands.handleCommand(USER, USER, "hi", text);

		verify(telegram).sendMessage(USER, Messages.help("hi"));
	}

	@SuppressWarnings("unchecked")
	private List<InlineButton> sentButtons(String text) {
		ArgumentCaptor<List<InlineButton>> buttons = ArgumentCaptor.forClass(List.class);
		verify(telegram).sendButtons(eq(USER), eq(text), buttons.capture());
		assertThat(buttons.getValue()).allSatisfy(b -> // Telegram rejects longer values
				assertThat(b.data().getBytes(StandardCharsets.UTF_8).length).isLessThanOrEqualTo(64));
		return buttons.getValue();
	}
}
