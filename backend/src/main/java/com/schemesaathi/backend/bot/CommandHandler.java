package com.schemesaathi.backend.bot;

import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.function.UnaryOperator;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import com.schemesaathi.backend.log.LogProperties;
import com.schemesaathi.backend.telegram.InlineButton;
import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.user.UserDataService;
import com.schemesaathi.backend.user.UserRepository;

/**
 * The consent question, /start, /lang, /delete, /help and their button taps. /profile goes to {@link ProfileWizard}.
 * Button values look like "consent:hi" or "lang:en": what was asked, then the language picked.
 */
@Component
public class CommandHandler {

	private static final Logger log = LoggerFactory.getLogger(CommandHandler.class);

	private static final String DELETE_COMMAND = "/delete";
	private static final String CONSENT = "consent";
	private static final String LANG = "lang";
	private static final String DELETE_YES = "delete:yes";
	private static final String DELETE_NO = "delete:no";

	private final TelegramClient telegram;
	private final UserRepository users;
	private final ProfileWizard profileWizard;
	private final UserDataService userData;
	private final ConversationMemory memory;
	private final int retentionDays;

	public CommandHandler(TelegramClient telegram, UserRepository users, ProfileWizard profileWizard,
			UserDataService userData, ConversationMemory memory, LogProperties logProps) {
		this.telegram = telegram;
		this.users = users;
		this.profileWizard = profileWizard;
		this.userData = userData;
		this.memory = memory;
		this.retentionDays = logProps.retentionDays();
	}

	/** Explains what is stored and asks the user to agree. Stores nothing itself. */
	public void askConsent(long chatId) {
		telegram.sendButtons(chatId, Messages.consent(retentionDays), List.of(
				new InlineButton(Messages.AGREE_HI, CONSENT + ":hi"),
				new InlineButton(Messages.AGREE_EN, CONSENT + ":en")));
	}

	/**
	 * Handles a "/command" from a user who has agreed.
	 *
	 * @param lang the user's saved language
	 * @param text the whole message, e.g. "/lang en" or "/help@SchemeSaathiBot"
	 */
	public void handleCommand(long chatId, long userId, String lang, String text) {
		String[] parts = text.strip().split("\\s+", 2);
		switch (commandName(text)) {
			case "/start" -> telegram.sendMessage(chatId, Messages.welcome(lang));
			case "/lang" -> chooseLang(chatId, userId, parts.length > 1 ? parts[1].toLowerCase(Locale.ROOT) : "");
			case "/profile" -> profileWizard.open(chatId, userId, lang);
			case DELETE_COMMAND -> askDelete(chatId, Optional.of(lang));
			default -> telegram.sendMessage(chatId, Messages.help(lang)); // /help, and commands we don't know
		}
	}

	static boolean isDelete(String text) {
		return DELETE_COMMAND.equals(commandName(text));
	}

	/** "/Lang@SchemeSaathiBot en" -> "/lang". Telegram may add the bot's name. */
	private static String commandName(String text) {
		return text.strip().toLowerCase(Locale.ROOT).split("\\s+", 2)[0].split("@", 2)[0];
	}

	/**
	 * Asks "are you sure?"; nothing is deleted yet.
	 *
	 * @param lang the saved language, or empty for someone who has not agreed: they may delete too, in both languages
	 */
	public void askDelete(long chatId, Optional<String> lang) {
		telegram.sendButtons(chatId, inLang(lang, "\n\n", Messages::deleteConfirm), List.of(
				new InlineButton(inLang(lang, " / ", Messages::deleteYes), DELETE_YES),
				new InlineButton(inLang(lang, " / ", Messages::deleteNo), DELETE_NO)));
	}

	private void handleDelete(long chatId, long userId, String data) {
		Optional<String> lang = users.touchConsentedUser(userId); // read it now: afterwards it is gone
		if (DELETE_YES.equals(data)) {
			userData.deleteEverything(userId);
			memory.forget(userId);
			log.info("user.deleted"); // no user id or code in logs
			telegram.sendMessage(chatId, inLang(lang, "\n\n", Messages::deleted));
		}
		else {
			telegram.sendMessage(chatId, inLang(lang, "\n\n", Messages::deleteCancelled));
		}
	}

	private static String inLang(Optional<String> lang, String separator, UnaryOperator<String> text) {
		return lang.map(text).orElseGet(() -> text.apply("hi") + separator + text.apply("en"));
	}

	/** @param data the tapped button's value, e.g. "consent:hi" */
	public void handleButton(long chatId, long userId, String data) {
		if (DELETE_YES.equals(data) || DELETE_NO.equals(data)) {
			handleDelete(chatId, userId, data);
			return;
		}
		if (data != null && data.startsWith(ProfileWizard.PREFIX)) {
			// Buttons stay in the chat for ever, so check consent here too, not only when they were sent.
			users.touchConsentedUser(userId).ifPresentOrElse(
					lang -> profileWizard.handleButton(chatId, userId, lang, data),
					() -> askConsent(chatId));
			return;
		}
		String[] parts = data == null ? new String[0] : data.split(":", 2);
		Optional<String> lang = parts.length == 2 ? parseLang(parts[1]) : Optional.empty();
		if (lang.isEmpty()) {
			log.debug("Ignoring a button with an unknown value");
			return;
		}
		switch (parts[0]) {
			case CONSENT -> {
				users.saveConsent(userId, lang.get());
				log.info("consent.given lang={}", lang.get()); // no user id in logs
				telegram.sendMessage(chatId, Messages.welcome(lang.get()));
			}
			case LANG -> saveLang(chatId, userId, lang.get());
			default -> log.debug("Ignoring a button with an unknown value");
		}
	}

	private void chooseLang(long chatId, long userId, String wanted) {
		Optional<String> lang = parseLang(wanted);
		if (lang.isPresent()) {
			saveLang(chatId, userId, lang.get());
			return;
		}
		telegram.sendButtons(chatId, Messages.CHOOSE_LANG, List.of(
				new InlineButton(Messages.LANG_HI, LANG + ":hi"),
				new InlineButton(Messages.LANG_EN, LANG + ":en")));
	}

	private void saveLang(long chatId, long userId, String lang) {
		if (users.setLang(userId, lang)) {
			telegram.sendMessage(chatId, Messages.langChanged(lang));
		}
		else {
			askConsent(chatId); // an old /lang button, tapped by someone who has no consent saved
		}
	}

	private static Optional<String> parseLang(String text) {
		return switch (text.strip()) {
			case "hi", "hindi", "हिंदी", "हिन्दी" -> Optional.of("hi");
			case "en", "english" -> Optional.of("en");
			default -> Optional.empty();
		};
	}
}
