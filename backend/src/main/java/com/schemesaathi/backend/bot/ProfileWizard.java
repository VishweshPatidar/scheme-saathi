package com.schemesaathi.backend.bot;

import java.util.ArrayList;
import java.util.List;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import com.schemesaathi.backend.log.QueryLogRepository;
import com.schemesaathi.backend.log.UserRef;
import com.schemesaathi.backend.telegram.InlineButton;
import com.schemesaathi.backend.telegram.TelegramClient;
import com.schemesaathi.backend.user.Profile;
import com.schemesaathi.backend.user.ProfileRepository;

/**
 * The optional /profile questions: notice -> age group -> occupation -> summary.
 *
 * <p>Every button carries its own step, e.g. "profile:age:41-50", so the server does not have to remember where
 * each user is. Someone can stop halfway, or ask a normal question in between, and nothing is left hanging.
 */
@Component
public class ProfileWizard {

	private static final Logger log = LoggerFactory.getLogger(ProfileWizard.class);

	static final String PREFIX = "profile:";
	private static final String SKIP = "skip";

	/** One choice. {@code value} is stored, and sent to the AI; the labels are only for the buttons. */
	record Option(String value, String hi, String en) {

		String label(String lang) {
			return "hi".equals(lang) ? hi : en;
		}
	}

	/** The limits in the scheme data are mostly 40, 50 and 70 years, so a group never straddles one of those. */
	static final List<Option> AGES = List.of(
			new Option("18-40", "18–40", "18–40"),
			new Option("41-50", "41–50", "41–50"),
			new Option("51-70", "51–70", "51–70"),
			new Option("over 70", "70 से ज़्यादा", "Over 70"));

	static final List<Option> OCCUPATIONS = List.of(
			new Option("farmer", "किसान", "Farmer"),
			new Option("street vendor", "रेहड़ी-पटरी / ठेला", "Street vendor"),
			new Option("artisan", "कारीगर", "Artisan / craftsperson"),
			new Option("labourer or domestic worker", "मज़दूर / घरेलू कामगार", "Labourer / domestic worker"),
			new Option("own business", "अपना व्यवसाय", "Own business"),
			new Option("private job", "प्राइवेट नौकरी", "Private job"),
			new Option("government job", "सरकारी नौकरी", "Government job"));

	private final TelegramClient telegram;
	private final ProfileRepository profiles;
	private final QueryLogRepository queryLog;
	private final UserRef userRef;

	public ProfileWizard(TelegramClient telegram, ProfileRepository profiles, QueryLogRepository queryLog,
			UserRef userRef) {
		this.telegram = telegram;
		this.profiles = profiles;
		this.queryLog = queryLog;
		this.userRef = userRef;
	}

	/** Handles /profile: shows what is saved, or first explains what would be saved and sent. */
	public void open(long chatId, long userId, String lang) {
		Profile profile = profiles.find(userId);
		if (profile.hasAnswers()) {
			telegram.sendButtons(chatId, summary(profile, lang), List.of(
					new InlineButton(Messages.profileChange(lang), PREFIX + "start"),
					new InlineButton(Messages.profileDelete(lang), PREFIX + "delete")));
		}
		else {
			telegram.sendButtons(chatId, Messages.profileNotice(lang), List.of(
					new InlineButton(Messages.profileContinue(lang), PREFIX + "start"),
					new InlineButton(Messages.profileNoThanks(lang), PREFIX + "no")));
		}
	}

	/** @param data the tapped button's value, starting with {@link #PREFIX} */
	public void handleButton(long chatId, long userId, String lang, String data) {
		String[] parts = data.substring(PREFIX.length()).split(":", 2);
		String value = parts.length == 2 ? parts[1] : "";
		switch (parts[0]) {
			case "start" -> ask(chatId, Messages.profileAskAge(lang), "age", AGES, lang);
			case "no" -> telegram.sendMessage(chatId, Messages.profileDeclined(lang));
			case "delete" -> delete(chatId, userId, lang);
			case "age" -> {
				if (isKnown(AGES, value)) {
					profiles.saveAgeBand(userId, orNull(value));
					ask(chatId, Messages.profileAskOccupation(lang), "job", OCCUPATIONS, lang);
				}
			}
			case "job" -> {
				if (isKnown(OCCUPATIONS, value)) {
					profiles.saveOccupation(userId, orNull(value));
					finish(chatId, userId, lang);
				}
			}
			default -> log.debug("Ignoring a profile button with an unknown value");
		}
	}

	private void ask(long chatId, String question, String step, List<Option> options, String lang) {
		List<InlineButton> buttons = new ArrayList<>();
		for (Option o : options) {
			buttons.add(new InlineButton(o.label(lang), PREFIX + step + ":" + o.value()));
		}
		buttons.add(new InlineButton(Messages.profileSkip(lang), PREFIX + step + ":" + SKIP));
		telegram.sendButtons(chatId, question, buttons);
	}

	private void finish(long chatId, long userId, String lang) {
		Profile profile = profiles.find(userId);
		if (!profile.hasAnswers()) {
			profiles.delete(userId); // both skipped: don't keep an empty row
			telegram.sendMessage(chatId, Messages.profileNothingSaved(lang));
			return;
		}
		telegram.sendMessage(chatId, Messages.profileSaved(lang, summary(profile, lang)));
	}

	/** Logged questions first: if that fails, the profile is still there and the user can tap Delete again. */
	private void delete(long chatId, long userId, String lang) {
		queryLog.forgetProfile(userRef.of(userId));
		profiles.delete(userId);
		telegram.sendMessage(chatId, Messages.profileDeleted(lang));
	}

	private static String summary(Profile profile, String lang) {
		return Messages.profileSummary(lang, label(AGES, profile.ageBand(), lang),
				label(OCCUPATIONS, profile.occupation(), lang));
	}

	/** The label for a stored value, or null if the user skipped that question. */
	private static String label(List<Option> options, String value, String lang) {
		return options.stream().filter(o -> o.value().equals(value)).findFirst().map(o -> o.label(lang)).orElse(value);
	}

	/** Button values come from outside, so only accept the ones we offer. */
	private static boolean isKnown(List<Option> options, String value) {
		return SKIP.equals(value) || options.stream().anyMatch(o -> o.value().equals(value));
	}

	private static String orNull(String value) {
		return SKIP.equals(value) ? null : value;
	}
}
