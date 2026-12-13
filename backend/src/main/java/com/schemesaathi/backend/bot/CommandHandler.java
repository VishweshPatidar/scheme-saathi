package com.schemesaathi.backend.bot;

import java.util.List;
import java.util.Locale;
import java.util.Optional;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import com.schemesaathi.backend.telegram.InlineButton;
import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.user.UserRepository;

/**
 * The consent question, /start, /lang, /help and their button taps. /profile goes to {@link ProfileWizard}.
 * Button values look like "consent:hi" or "lang:en": what was asked, then the language picked.
 */
@Component
public class CommandHandler {

	private static final Logger log = LoggerFactory.getLogger(CommandHandler.class);

	private static final String CONSENT = "consent";
	private static final String LANG = "lang";

	private final TelegramClient telegram;
	private final UserRepository users;
	private final ProfileWizard profileWizard;

	public CommandHandler(TelegramClient telegram, UserRepository users, ProfileWizard profileWizard) {
		this.telegram = telegram;
		this.users = users;
		this.profileWizard = profileWizard;
	}

	/** Explains what is stored and asks the user to agree. Stores nothing itself. */
	public void askConsent(long chatId) {
		telegram.sendButtons(chatId, Messages.CONSENT, List.of(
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
		String[] parts = text.strip().toLowerCase(Locale.ROOT).split("\\s+", 2);
		String command = parts[0].split("@", 2)[0]; // Telegram may add the bot's name
		switch (command) {
			case "/start" -> telegram.sendMessage(chatId, Messages.welcome(lang));
			case "/lang" -> chooseLang(chatId, userId, parts.length > 1 ? parts[1] : "");
			case "/profile" -> profileWizard.open(chatId, userId, lang);
			default -> telegram.sendMessage(chatId, Messages.help(lang)); // /help, and commands we don't know
		}
	}

	/** @param data the tapped button's value, e.g. "consent:hi" */
	public void handleButton(long chatId, long userId, String data) {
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
