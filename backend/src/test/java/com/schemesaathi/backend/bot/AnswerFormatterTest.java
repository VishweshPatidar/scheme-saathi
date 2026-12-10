package com.schemesaathi.backend.bot;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import com.schemesaathi.backend.rag.AskResponse;
import com.schemesaathi.backend.rag.AskResponse.Enrolment;
import com.schemesaathi.backend.rag.AskResponse.Source;

class AnswerFormatterTest {

	private static final Source KISAN = new Source(1, "pm-kisan", "PM-KISAN", "https://pmkisan.gov.in/",
			LocalDate.of(2026, 12, 5), null);
	private static final Source VISHWAKARMA = new Source(2, "pm-vishwakarma", "PM Vishwakarma",
			"https://pmvishwakarma.gov.in/", LocalDate.of(2026, 12, 8), new Enrolment("uncertain", "Target achieved"));

	private static AskResponse response(String status, String answer, Source... sources) {
		return new AskResponse(null, status, "hi", answer, List.of(sources), null, null, null, null, Map.of());
	}

	@Test
	void answeredHindiReplyHasAnswerSourcesAndVerifyLine() {
		List<String> parts = AnswerFormatter.format(response("answered", "साल में Rs. 6000/- मिलते हैं [1]।", KISAN), "hi");

		assertThat(parts).containsExactly("""
				साल में Rs. 6000/- मिलते हैं [1]।

				📚 स्रोत:
				[1] PM-KISAN: https://pmkisan.gov.in/ (जाँचा गया: 05-12-2026)

				""" + AnswerFormatter.VERIFY_HI);
	}

	@ParameterizedTest
	@ValueSource(strings = {"answered", "degraded"})
	void verifyLineIsAlwaysLast(String status) {
		for (String lang : List.of("hi", "en")) {
			List<String> parts = AnswerFormatter.format(response(status, "Answer [1].", KISAN), lang);

			assertThat(parts.getLast()).endsWith("hi".equals(lang) ? AnswerFormatter.VERIFY_HI : AnswerFormatter.VERIFY_EN);
		}
	}

	@Test
	void degradedShowsApologyAndLinksButNoAnswer() {
		String reply = AnswerFormatter.format(response("degraded", null, KISAN), "en").getFirst();

		assertThat(reply).startsWith(AnswerFormatter.DEGRADED_EN).contains("https://pmkisan.gov.in/");
	}

	@Test
	void noMatchHasNoLinkAndNoSources() {
		assertThat(AnswerFormatter.format(response("no_match", null), "en"))
				.containsExactly(AnswerFormatter.escape(AnswerFormatter.NO_MATCH_EN));
	}

	@Test
	void enrolmentNoticeOnlyForSchemesThatHaveOne() {
		String reply = AnswerFormatter.format(response("answered", "A [1]. B [2].", KISAN, VISHWAKARMA), "en").getFirst();

		assertThat(reply).contains("ℹ️ PM Vishwakarma: " + AnswerFormatter.ENROLMENT_EN)
				.doesNotContain("ℹ️ PM-KISAN");
	}

	@Test
	void htmlFromTheModelIsEscapedButMarkdownBecomesTelegramFormatting() {
		String reply = AnswerFormatter.format(response("answered",
				"<b>hack</b> & co\n* first **important** point\n- second", KISAN), "en").getFirst();

		assertThat(reply).startsWith("&lt;b&gt;hack&lt;/b&gt; &amp; co\n• first <b>important</b> point\n• second");
	}

	@Test
	void urlWithAmpersandIsEscaped() {
		Source ssy = new Source(1, "ssy", "SSY", "https://x.gov.in/page.aspx?a=1&b=2", LocalDate.of(2026, 12, 1), null);

		assertThat(AnswerFormatter.format(response("answered", "x [1]", ssy), "en").getFirst())
				.contains("https://x.gov.in/page.aspx?a=1&amp;b=2");
	}

	@Test
	void longTextIsSplitAtLineBreaksWithinTheLimit() {
		String text = "aaaa\nbbbb\n\ncccc\ndddd";

		assertThat(AnswerFormatter.split(text, 10)).containsExactly("aaaa\nbbbb", "cccc\ndddd");
		assertThat(AnswerFormatter.split("short", 10)).containsExactly("short");
	}

	@Test
	void hardSplitNeverCutsAnEscape() {
		// One line longer than the limit, with "&amp;" across the cut point.
		assertThat(AnswerFormatter.split("abcdefg&amp;xyz", 10)).containsExactly("abcdefg", "&amp;xyz");
	}

	@Test
	void realSizedAnswerSplitsIntoTelegramSizedParts() {
		String longAnswer = "पंक्ति [1]।\n".repeat(600); // about 7,000 characters
		List<String> parts = AnswerFormatter.format(response("answered", longAnswer, KISAN), "hi");

		assertThat(parts).hasSizeGreaterThan(1)
				.allSatisfy(p -> assertThat(p.length()).isLessThanOrEqualTo(AnswerFormatter.TELEGRAM_MAX_CHARS));
		assertThat(parts.getLast()).endsWith(AnswerFormatter.VERIFY_HI);
	}
}
