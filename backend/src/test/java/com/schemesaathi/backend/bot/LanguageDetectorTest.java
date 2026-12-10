package com.schemesaathi.backend.bot;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

class LanguageDetectorTest {

	@ParameterizedTest(name = "{0} -> {1}")
	@CsvSource(delimiter = '|', value = {
			"पीएम किसान में कितना पैसा मिलता है?   | hi",   // Devanagari
			"PM Kisan योजना क्या है?               | hi",   // mixed, mostly Devanagari
			"PM Kisan kya hai?                    | hi",   // Hinglish
			"ayushman card ke liye kaise apply kare | hi", // Hinglish
			"What is PM Kisan?                    | en",
			"Tell me about Atal Pension Yojana    | en",   // 'Yojana' is part of many scheme names
			"PMJJBY age limit                     | en",
			"12345                                | en",   // no letters
	})
	void detects(String text, String expected) {
		assertThat(LanguageDetector.detect(text)).isEqualTo(expected);
	}
}
